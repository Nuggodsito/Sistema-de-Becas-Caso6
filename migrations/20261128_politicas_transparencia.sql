-- Sprint 10 (cierre): políticas versionadas, validación de pagos, duplicados,
-- trazabilidad de solicitudes y notificaciones. Ejecutar una sola vez en la base
-- existente (producción). En una base nueva ya está en db/esquema_completo.sql.
BEGIN;

ALTER TABLE solicitudes_beca ADD COLUMN IF NOT EXISTS politica_version INTEGER;
ALTER TABLE pagos ADD COLUMN IF NOT EXISTS politica_version INTEGER;

CREATE TABLE IF NOT EXISTS politicas (
    id SERIAL PRIMARY KEY,
    version INTEGER NOT NULL UNIQUE,
    valores JSONB NOT NULL,
    cambios JSONB,
    motivo VARCHAR(500),
    creado_por_id INTEGER REFERENCES administradores(id) ON DELETE SET NULL,
    creado_en TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS eventos_solicitud (
    id BIGSERIAL PRIMARY KEY,
    solicitud_id BIGINT NOT NULL REFERENCES solicitudes_beca(id) ON DELETE CASCADE,
    tipo VARCHAR(30) NOT NULL,
    estado VARCHAR(30),
    actor_rol VARCHAR(20),
    actor_id INTEGER,
    actor_nombre VARCHAR(150),
    motivo VARCHAR(2000),
    politica_version INTEGER,
    fecha TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_eventos_solicitud_solicitud_fecha ON eventos_solicitud (solicitud_id, fecha);

CREATE TABLE IF NOT EXISTS notificaciones (
    id BIGSERIAL PRIMARY KEY,
    destinatario_tipo VARCHAR(15) NOT NULL,
    destinatario_id INTEGER NOT NULL,
    titulo VARCHAR(150) NOT NULL,
    mensaje VARCHAR(500) NOT NULL,
    enlace VARCHAR(100),
    leida BOOLEAN NOT NULL DEFAULT FALSE,
    creada_en TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_notificaciones_destino ON notificaciones (destinatario_tipo, destinatario_id, leida);

CREATE TABLE IF NOT EXISTS pagos_rechazados (
    id BIGSERIAL PRIMARY KEY,
    beca_id INTEGER REFERENCES becas(id) ON DELETE SET NULL,
    estudiante_id INTEGER REFERENCES estudiantes(id) ON DELETE SET NULL,
    monto NUMERIC(10, 2),
    periodo VARCHAR(40),
    fecha_pago DATE,
    motivos JSONB NOT NULL,
    politica_version INTEGER,
    creado_por_id INTEGER REFERENCES administradores(id) ON DELETE SET NULL,
    creado_en TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS alertas_duplicado (
    id SERIAL PRIMARY KEY,
    tipo VARCHAR(20) NOT NULL,
    clave VARCHAR(300) NOT NULL,
    estudiantes JSONB NOT NULL,
    estado VARCHAR(15) NOT NULL DEFAULT 'pendiente',
    nota VARCHAR(500),
    detectada_en TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
    actualizada_en TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
    revisado_por_id INTEGER REFERENCES administradores(id) ON DELETE SET NULL,
    revisado_en TIMESTAMP WITHOUT TIME ZONE,
    CONSTRAINT uq_alertas_duplicado_tipo_clave UNIQUE (tipo, clave),
    CONSTRAINT ck_alertas_duplicado_estado CHECK (estado IN ('pendiente', 'revisada', 'descartada')),
    CONSTRAINT ck_alertas_duplicado_tipo CHECK (tipo IN ('cuenta_bancaria', 'telefono', 'nombre_fecha'))
);

ALTER TABLE politicas ENABLE ROW LEVEL SECURITY;
ALTER TABLE eventos_solicitud ENABLE ROW LEVEL SECURITY;
ALTER TABLE notificaciones ENABLE ROW LEVEL SECURITY;
ALTER TABLE pagos_rechazados ENABLE ROW LEVEL SECURITY;
ALTER TABLE alertas_duplicado ENABLE ROW LEVEL SECURITY;

COMMIT;
