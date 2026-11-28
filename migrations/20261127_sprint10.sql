-- Sprint 10. Ejecutar una sola vez en la base existente (producción).
-- En una base nueva no hace falta: ya está en db/esquema_completo.sql.
BEGIN;

-- HU-45: revisión de la certificación migratoria (y de cualquier documento).
ALTER TABLE documentos
    ADD COLUMN IF NOT EXISTS observacion VARCHAR(500),
    ADD COLUMN IF NOT EXISTS revisado_por_id INTEGER REFERENCES administradores(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS fecha_revision TIMESTAMP WITHOUT TIME ZONE;
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_documentos_estado') THEN
        ALTER TABLE documentos ADD CONSTRAINT ck_documentos_estado
            CHECK (estado IN ('pendiente', 'verificado', 'rechazado'));
    END IF;
END $$;

-- HU-48: intentos fallidos de inicio de sesión por cuenta.
CREATE TABLE IF NOT EXISTS intentos_login (
    identificador VARCHAR(200) PRIMARY KEY,
    intentos_fallidos INTEGER NOT NULL DEFAULT 0,
    bloqueado_hasta TIMESTAMP WITHOUT TIME ZONE,
    ultimo_intento TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now()
);
ALTER TABLE intentos_login ENABLE ROW LEVEL SECURITY;

COMMIT;
