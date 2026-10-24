-- Sistema de Becas: disponibilidad de revisores y reasignacion automatica.
-- Ejecutar una sola vez en Supabase despues de 20261020_senior_assignment.sql
-- y antes de desplegar el backend que implemente este flujo.
--
-- Las vacaciones conservan el acceso a la cuenta, pero excluyen al revisor de
-- asignaciones durante el periodo. administradores.activo = FALSE representa
-- una cuenta inactiva y debe impedir el inicio de sesion.

BEGIN;

-- Una cuenta inactiva no puede autenticarse ni recibir trabajo. Los registros
-- existentes se conservan activos para no cambiar su comportamiento actual.
ALTER TABLE administradores
    ADD COLUMN IF NOT EXISTS activo BOOLEAN NOT NULL DEFAULT TRUE;

-- Periodos programados de vacaciones. El backend valida que no se solapen para
-- un mismo revisor y procesa el inicio/fin de cada periodo.
CREATE TABLE IF NOT EXISTS ausencias_administrador (
    id SERIAL PRIMARY KEY,
    administrador_id INTEGER NOT NULL
        REFERENCES administradores(id) ON DELETE RESTRICT,
    fecha_inicio DATE NOT NULL,
    fecha_fin DATE NOT NULL,
    estado VARCHAR(20) NOT NULL DEFAULT 'programada',
    motivo VARCHAR(500),
    creado_por_id INTEGER
        REFERENCES administradores(id) ON DELETE RESTRICT,
    fecha_creacion TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_cancelacion TIMESTAMP WITHOUT TIME ZONE,
    cancelado_por_id INTEGER
        REFERENCES administradores(id) ON DELETE RESTRICT,
    CONSTRAINT ck_ausencias_administrador_fechas
        CHECK (fecha_fin >= fecha_inicio),
    CONSTRAINT ck_ausencias_administrador_estado
        CHECK (estado IN ('programada', 'cancelada')),
    CONSTRAINT ck_ausencias_administrador_cancelacion
        CHECK (
            (estado = 'programada' AND fecha_cancelacion IS NULL)
            OR
            (estado = 'cancelada' AND fecha_cancelacion IS NOT NULL)
        )
);

CREATE INDEX IF NOT EXISTS ix_ausencias_administrador_periodo
    ON ausencias_administrador (administrador_id, fecha_inicio, fecha_fin)
    WHERE estado = 'programada';

-- Las solicitudes en_revision se asignan a un Junior, igual que las solicitudes
-- pendiente_aprobacion ya se asignan a un Senior.
ALTER TABLE solicitudes_beca
    ADD COLUMN IF NOT EXISTS junior_asignado_id INTEGER;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'fk_solicitudes_beca_junior_asignado'
          AND conrelid = 'public.solicitudes_beca'::regclass
    ) THEN
        ALTER TABLE solicitudes_beca
            ADD CONSTRAINT fk_solicitudes_beca_junior_asignado
            FOREIGN KEY (junior_asignado_id)
            REFERENCES administradores(id) ON DELETE RESTRICT;
    END IF;
END;
$$;

CREATE INDEX IF NOT EXISTS ix_solicitudes_beca_junior_revision
    ON solicitudes_beca (junior_asignado_id, estado)
    WHERE estado = 'en_revision';

-- Historial permanente de asignaciones iniciales y reasignaciones. El actor es
-- NULL para asignaciones automaticas del sistema.
CREATE TABLE IF NOT EXISTS historial_asignaciones_solicitud (
    id BIGSERIAL PRIMARY KEY,
    solicitud_id BIGINT NOT NULL
        REFERENCES solicitudes_beca(id) ON DELETE RESTRICT,
    rol_revisor VARCHAR(20) NOT NULL,
    accion VARCHAR(20) NOT NULL,
    revisor_anterior_id INTEGER
        REFERENCES administradores(id) ON DELETE RESTRICT,
    revisor_nuevo_id INTEGER NOT NULL
        REFERENCES administradores(id) ON DELETE RESTRICT,
    realizado_por_id INTEGER
        REFERENCES administradores(id) ON DELETE RESTRICT,
    motivo VARCHAR(500),
    fecha_evento TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_historial_asignacion_rol
        CHECK (rol_revisor IN ('junior', 'senior')),
    CONSTRAINT ck_historial_asignacion_accion
        CHECK (accion IN ('asignacion', 'reasignacion')),
    CONSTRAINT ck_historial_asignacion_cambio
        CHECK (
            (accion = 'asignacion' AND revisor_anterior_id IS NULL)
            OR
            (accion = 'reasignacion'
             AND revisor_anterior_id IS NOT NULL
             AND revisor_anterior_id <> revisor_nuevo_id)
        )
);

CREATE INDEX IF NOT EXISTS ix_historial_asignaciones_solicitud_fecha
    ON historial_asignaciones_solicitud (solicitud_id, fecha_evento DESC);
CREATE INDEX IF NOT EXISTS ix_historial_asignaciones_revisor_fecha
    ON historial_asignaciones_solicitud (revisor_nuevo_id, fecha_evento DESC);

-- Reparte las solicitudes en_revision ya existentes entre Juniors elegibles,
-- priorizando la menor carga y desempate por ID. Respeta centro/provincia,
-- cuentas activas y vacaciones vigentes al ejecutar esta migracion.
DO $$
DECLARE
    solicitud RECORD;
    junior_elegido_id INTEGER;
BEGIN
    FOR solicitud IN
        SELECT s.id AS solicitud_id,
               estudiante.centro_atencion_id AS estudiante_centro_id,
               centro_estudiante.provincia AS estudiante_provincia
        FROM solicitudes_beca AS s
        JOIN estudiantes AS estudiante ON estudiante.id = s.estudiante_id
        LEFT JOIN centros_atencion AS centro_estudiante
               ON centro_estudiante.id = estudiante.centro_atencion_id
        WHERE s.estado = 'en_revision'
          AND s.junior_asignado_id IS NULL
        ORDER BY s.fecha_solicitud, s.id
    LOOP
        junior_elegido_id := NULL;

        SELECT admin.id
        INTO junior_elegido_id
        FROM administradores AS admin
        JOIN centros_atencion AS centro_admin
          ON centro_admin.id = admin.centro_atencion_id
        WHERE admin.rol = 'junior'
          AND admin.activo = TRUE
          AND centro_admin.activo = TRUE
          AND (
              (admin.alcance = 'centro'
               AND admin.centro_atencion_id = solicitud.estudiante_centro_id)
              OR
              (admin.alcance = 'provincia'
               AND centro_admin.provincia = solicitud.estudiante_provincia)
          )
          AND NOT EXISTS (
              SELECT 1
              FROM ausencias_administrador AS ausencia
              WHERE ausencia.administrador_id = admin.id
                AND ausencia.estado = 'programada'
                AND CURRENT_DATE BETWEEN ausencia.fecha_inicio AND ausencia.fecha_fin
          )
        ORDER BY (
            SELECT COUNT(*)
            FROM solicitudes_beca AS en_cola
            WHERE en_cola.junior_asignado_id = admin.id
              AND en_cola.estado = 'en_revision'
        ), admin.id
        LIMIT 1;

        IF junior_elegido_id IS NOT NULL THEN
            UPDATE solicitudes_beca
            SET junior_asignado_id = junior_elegido_id
            WHERE id = solicitud.solicitud_id;
        END IF;
    END LOOP;
END;
$$;

-- Registra el estado de asignacion preexistente para que el historial comience
-- con un evento a partir de la aplicacion de esta migracion.
INSERT INTO historial_asignaciones_solicitud (
    solicitud_id, rol_revisor, accion, revisor_anterior_id,
    revisor_nuevo_id, realizado_por_id, motivo
)
SELECT s.id, 'junior', 'asignacion', NULL,
       s.junior_asignado_id, NULL, 'Asignacion inicial de migracion'
FROM solicitudes_beca AS s
WHERE s.junior_asignado_id IS NOT NULL
  AND NOT EXISTS (
      SELECT 1
      FROM historial_asignaciones_solicitud AS h
      WHERE h.solicitud_id = s.id
        AND h.rol_revisor = 'junior'
        AND h.accion = 'asignacion'
        AND h.revisor_anterior_id IS NULL
        AND h.revisor_nuevo_id = s.junior_asignado_id
        AND h.motivo = 'Asignacion inicial de migracion'
  );

INSERT INTO historial_asignaciones_solicitud (
    solicitud_id, rol_revisor, accion, revisor_anterior_id,
    revisor_nuevo_id, realizado_por_id, motivo
)
SELECT s.id, 'senior', 'asignacion', NULL,
       s.senior_asignado_id, NULL, 'Asignacion inicial de migracion'
FROM solicitudes_beca AS s
WHERE s.senior_asignado_id IS NOT NULL
  AND NOT EXISTS (
      SELECT 1
      FROM historial_asignaciones_solicitud AS h
      WHERE h.solicitud_id = s.id
        AND h.rol_revisor = 'senior'
        AND h.accion = 'asignacion'
        AND h.revisor_anterior_id IS NULL
        AND h.revisor_nuevo_id = s.senior_asignado_id
        AND h.motivo = 'Asignacion inicial de migracion'
  );

COMMIT;

-- Comprobaciones sugeridas despues de ejecutar:
-- SELECT id, usuario, rol, activo FROM administradores ORDER BY rol, usuario;
-- SELECT estado, COUNT(*) FROM solicitudes_beca
-- GROUP BY estado ORDER BY estado;
-- SELECT id, estado, junior_asignado_id, senior_asignado_id
-- FROM solicitudes_beca
-- WHERE estado IN ('en_revision', 'pendiente_aprobacion')
-- ORDER BY id;
