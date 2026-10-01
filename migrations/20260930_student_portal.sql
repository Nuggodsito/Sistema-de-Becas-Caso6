-- Ejecutar una sola vez en PostgreSQL/Supabase después de la migración
-- 20260927_student_application.sql.

CREATE TABLE IF NOT EXISTS cuentas_estudiante (
    estudiante_id INTEGER PRIMARY KEY REFERENCES estudiantes(id) ON DELETE CASCADE,
    correo VARCHAR(150) NOT NULL UNIQUE,
    contrasena_hash VARCHAR(255) NOT NULL,
    fecha_creacion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS solicitudes_beca (
    id BIGSERIAL PRIMARY KEY,
    estudiante_id INTEGER NOT NULL REFERENCES estudiantes(id) ON DELETE CASCADE,
    programa_solicitado VARCHAR(40) NOT NULL,
    convocatoria VARCHAR(80) NOT NULL,
    estado VARCHAR(20) NOT NULL DEFAULT 'en_revision'
        CHECK (estado IN ('borrador', 'en_revision', 'aprobada', 'rechazada', 'requiere_cambios')),
    datos JSONB NOT NULL DEFAULT '{}'::jsonb,
    observaciones_admin TEXT,
    fecha_solicitud TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_actualizacion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_solicitudes_beca_estudiante
    ON solicitudes_beca(estudiante_id, fecha_solicitud DESC);

ALTER TABLE documentos
    ADD COLUMN IF NOT EXISTS solicitud_id BIGINT
    REFERENCES solicitudes_beca(id) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS ix_documentos_solicitud
    ON documentos(solicitud_id);
