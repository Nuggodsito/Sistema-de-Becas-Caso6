-- Ejecutar una sola vez en PostgreSQL/Supabase después de
-- 20261019_admin_roles_centros.sql y antes de desplegar el backend actualizado.

ALTER TABLE solicitudes_beca
    ADD COLUMN IF NOT EXISTS senior_asignado_id INTEGER
        REFERENCES administradores(id) ON DELETE RESTRICT;

CREATE INDEX IF NOT EXISTS ix_solicitudes_beca_senior_pendientes
    ON solicitudes_beca (senior_asignado_id, estado)
    WHERE estado = 'pendiente_aprobacion';

-- Reparte también las solicitudes que ya estaban pendientes antes de agregar
-- la asignación, siguiendo el mismo criterio de menor carga y desempate por ID.
DO $$
DECLARE
    app RECORD;
    chosen_senior_id INTEGER;
BEGIN
    FOR app IN
        SELECT s.id AS solicitud_id,
               estudiante.centro_atencion_id AS estudiante_centro_id,
               centro_estudiante.provincia AS estudiante_provincia
        FROM solicitudes_beca AS s
        JOIN estudiantes AS estudiante ON estudiante.id = s.estudiante_id
        LEFT JOIN centros_atencion AS centro_estudiante
               ON centro_estudiante.id = estudiante.centro_atencion_id
        WHERE s.estado = 'pendiente_aprobacion'
          AND s.senior_asignado_id IS NULL
        ORDER BY s.fecha_solicitud, s.id
    LOOP
        chosen_senior_id := NULL;

        SELECT admin.id
        INTO chosen_senior_id
        FROM administradores AS admin
        JOIN centros_atencion AS centro_admin
          ON centro_admin.id = admin.centro_atencion_id
        WHERE admin.rol = 'senior'
          AND centro_admin.activo = TRUE
          AND (
              (admin.alcance = 'centro'
               AND admin.centro_atencion_id = app.estudiante_centro_id)
              OR
              (admin.alcance = 'provincia'
               AND centro_admin.provincia = app.estudiante_provincia)
          )
        ORDER BY (
            SELECT COUNT(*)
            FROM solicitudes_beca AS pendiente
            WHERE pendiente.senior_asignado_id = admin.id
              AND pendiente.estado = 'pendiente_aprobacion'
        ), admin.id
        LIMIT 1;

        IF chosen_senior_id IS NOT NULL THEN
            UPDATE solicitudes_beca
            SET senior_asignado_id = chosen_senior_id
            WHERE id = app.solicitud_id;
        END IF;
    END LOOP;
END;
$$;
