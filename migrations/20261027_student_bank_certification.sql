-- Certificación original de titularidad única de cuentas bancarias estudiantiles.
-- Ejecutar en Supabase antes de desplegar la versión que exige revisión del Senior.
BEGIN;

ALTER TABLE cuentas_bancarias_estudiante
    ADD COLUMN IF NOT EXISTS titular_unico_confirmado BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS certificacion_ruta VARCHAR(255),
    ADD COLUMN IF NOT EXISTS certificacion_nombre_archivo VARCHAR(255),
    ADD COLUMN IF NOT EXISTS certificacion_estado VARCHAR(30) NOT NULL DEFAULT 'faltante',
    ADD COLUMN IF NOT EXISTS certificacion_fecha_revision TIMESTAMP WITHOUT TIME ZONE,
    ADD COLUMN IF NOT EXISTS certificacion_revisada_por_id INTEGER
        REFERENCES administradores(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS certificacion_observacion VARCHAR(1000);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'ck_cuentas_bancarias_certificacion_estado' AND conrelid = 'cuentas_bancarias_estudiante'::regclass
    ) THEN
        ALTER TABLE cuentas_bancarias_estudiante
            ADD CONSTRAINT ck_cuentas_bancarias_certificacion_estado
            CHECK (certificacion_estado IN ('faltante', 'pendiente_revision', 'verificada', 'rechazada'));
    END IF;
END $$;

COMMIT;
