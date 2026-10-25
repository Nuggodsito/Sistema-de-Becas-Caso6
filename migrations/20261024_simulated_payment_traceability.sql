-- Cuentas bancarias de estudiantes y trazabilidad de pagos simulados.
-- Ejecutar en Supabase antes de desplegar el backend actualizado.
BEGIN;

CREATE TABLE IF NOT EXISTS cuentas_bancarias_estudiante (
    id BIGSERIAL PRIMARY KEY,
    estudiante_id INTEGER NOT NULL REFERENCES estudiantes(id) ON DELETE RESTRICT,
    banco VARCHAR(100) NOT NULL,
    tipo_cuenta VARCHAR(30) NOT NULL,
    numero_cuenta VARCHAR(50) NOT NULL,
    titular VARCHAR(150) NOT NULL,
    estado VARCHAR(20) NOT NULL DEFAULT 'activa'
        CHECK (estado IN ('activa', 'inactiva')),
    fecha_creacion TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_actualizacion TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_cuenta_bancaria_estudiante_activa
    ON cuentas_bancarias_estudiante(estudiante_id) WHERE estado = 'activa';
CREATE INDEX IF NOT EXISTS ix_cuenta_bancaria_estudiante
    ON cuentas_bancarias_estudiante(estudiante_id, fecha_creacion DESC);

-- Migrar los datos bancarios antiguos, sin borrar las columnas heredadas.
INSERT INTO cuentas_bancarias_estudiante
    (estudiante_id, banco, tipo_cuenta, numero_cuenta, titular)
SELECT e.id, e.banco, e.tipo_cuenta_bancaria, e.numero_cuenta, e.titular_cuenta
FROM estudiantes e
WHERE NULLIF(BTRIM(e.banco), '') IS NOT NULL
  AND NULLIF(BTRIM(e.tipo_cuenta_bancaria), '') IS NOT NULL
  AND NULLIF(BTRIM(e.numero_cuenta), '') IS NOT NULL
  AND NULLIF(BTRIM(e.titular_cuenta), '') IS NOT NULL
  AND NOT EXISTS (
      SELECT 1 FROM cuentas_bancarias_estudiante c
      WHERE c.estudiante_id = e.id AND c.estado = 'activa'
  );

ALTER TABLE pagos ADD COLUMN IF NOT EXISTS cuenta_bancaria_id BIGINT;
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_pagos_cuenta_bancaria') THEN
        ALTER TABLE pagos ADD CONSTRAINT fk_pagos_cuenta_bancaria
            FOREIGN KEY (cuenta_bancaria_id) REFERENCES cuentas_bancarias_estudiante(id) ON DELETE RESTRICT;
    END IF;
END $$;
ALTER TABLE pagos ADD COLUMN IF NOT EXISTS periodo VARCHAR(40);
ALTER TABLE pagos ADD COLUMN IF NOT EXISTS referencia_simulacion VARCHAR(40);
ALTER TABLE pagos ADD COLUMN IF NOT EXISTS fecha_ejecucion_simulada TIMESTAMP WITHOUT TIME ZONE;
ALTER TABLE pagos ADD COLUMN IF NOT EXISTS creado_por_id INTEGER REFERENCES administradores(id) ON DELETE RESTRICT;
ALTER TABLE pagos ADD COLUMN IF NOT EXISTS simulado_por_id INTEGER REFERENCES administradores(id) ON DELETE RESTRICT;
ALTER TABLE pagos ALTER COLUMN estado TYPE VARCHAR(24);
CREATE UNIQUE INDEX IF NOT EXISTS ux_pagos_referencia_simulacion
    ON pagos(referencia_simulacion) WHERE referencia_simulacion IS NOT NULL;

CREATE TABLE IF NOT EXISTS historial_pagos (
    id BIGSERIAL PRIMARY KEY,
    pago_id INTEGER NOT NULL REFERENCES pagos(id) ON DELETE RESTRICT,
    estado_anterior VARCHAR(24),
    estado_nuevo VARCHAR(24) NOT NULL,
    realizado_por_id INTEGER REFERENCES administradores(id) ON DELETE RESTRICT,
    nota VARCHAR(500),
    fecha_evento TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_historial_pagos_fecha
    ON historial_pagos(pago_id, fecha_evento DESC);

-- Registrar el punto de partida de pagos existentes sin modificar su estado.
INSERT INTO historial_pagos (pago_id, estado_anterior, estado_nuevo, nota)
SELECT p.id, NULL, p.estado, 'Estado preexistente al habilitar la trazabilidad'
FROM pagos p
WHERE NOT EXISTS (SELECT 1 FROM historial_pagos h WHERE h.pago_id = p.id);

COMMIT;
