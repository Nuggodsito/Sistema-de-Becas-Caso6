-- Esquema completo del Sistema de Becas para una base PostgreSQL/Supabase VACÍA.
--
-- Equivale a la base original con todas las migraciones de migrations/ ya
-- aplicadas (hasta 20261128_politicas_transparencia.sql). No ejecutes las migraciones
-- después de este archivo: ya están incluidas.
--
-- Fuentes: models/, migrations/, "esquema base de datos.csv" y
-- "relaciones base de datos.csv". Lo ejecuta scripts/crear_base_nueva.py dentro
-- de una sola transacción: si algo falla, no queda nada a medias.

-- Catálogos -----------------------------------------------------------------

CREATE TABLE centros_educativos (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(150) NOT NULL,
    tipo VARCHAR(10) NOT NULL,
    nivel VARCHAR(20) DEFAULT 'universidad'
);

CREATE TABLE centros_atencion (
    id SERIAL PRIMARY KEY,
    codigo VARCHAR(50) NOT NULL UNIQUE,
    nombre VARCHAR(150) NOT NULL,
    provincia VARCHAR(30) NOT NULL,
    tipo VARCHAR(30) NOT NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE INDEX ix_centros_atencion_provincia ON centros_atencion (provincia);

CREATE TABLE tipos_beca (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL
);

CREATE TABLE tipos_documento (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL
);

-- Personas ------------------------------------------------------------------

CREATE TABLE administradores (
    id SERIAL PRIMARY KEY,
    usuario VARCHAR(50) NOT NULL UNIQUE,
    contrasena_hash VARCHAR(255) NOT NULL,
    nombre_completo VARCHAR(150),
    fecha_creacion TIMESTAMP NOT NULL DEFAULT now(),
    correo VARCHAR(150),
    rol VARCHAR(20) NOT NULL DEFAULT 'junior',
    centro_atencion_id INTEGER REFERENCES centros_atencion(id) ON DELETE RESTRICT,
    alcance VARCHAR(20) NOT NULL DEFAULT 'centro',
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT ck_administradores_rol CHECK (rol IN ('junior', 'senior')),
    CONSTRAINT ck_administradores_alcance CHECK (alcance IN ('centro', 'provincia'))
);
CREATE UNIQUE INDEX uq_administradores_correo_lower
    ON administradores (LOWER(correo))
    WHERE correo IS NOT NULL AND correo <> '';
CREATE INDEX ix_administradores_centro_atencion ON administradores (centro_atencion_id);

CREATE TABLE estudiantes (
    id SERIAL PRIMARY KEY,
    cedula VARCHAR(20) NOT NULL UNIQUE,
    nombre VARCHAR(100) NOT NULL,
    apellido VARCHAR(100) NOT NULL,
    universidad_id INTEGER REFERENCES centros_educativos(id),
    correo VARCHAR(150),
    telefono VARCHAR(20),
    fecha_registro TIMESTAMP NOT NULL DEFAULT now(),
    fecha_nacimiento DATE,
    sexo VARCHAR(20),
    tipo_identificacion VARCHAR(30),
    nacionalidad VARCHAR(60),
    pais_origen VARCHAR(60),
    es_extranjero BOOLEAN NOT NULL DEFAULT FALSE,
    anios_residencia INTEGER,
    representante_nombre VARCHAR(150),
    representante_cedula VARCHAR(20),
    representante_parentesco VARCHAR(60),
    representante_telefono VARCHAR(20),
    centro_educativo VARCHAR(200),
    tipo_centro VARCHAR(20),
    nivel_educativo VARCHAR(30),
    programa_solicitado VARCHAR(40),
    carrera VARCHAR(150),
    tipo_carrera VARCHAR(30),
    promedio_academico NUMERIC(4, 2),
    indice_academico NUMERIC(4, 2),
    ingreso_familiar NUMERIC(12, 2),
    personas_hogar INTEGER,
    tiene_discapacidad BOOLEAN NOT NULL DEFAULT FALSE,
    detalle_discapacidad TEXT,
    banco VARCHAR(100),
    tipo_cuenta_bancaria VARCHAR(30),
    numero_cuenta VARCHAR(50),
    titular_cuenta VARCHAR(150),
    provincia VARCHAR(30),
    centro_atencion_id INTEGER REFERENCES centros_atencion(id) ON DELETE SET NULL
);
CREATE INDEX ix_estudiantes_centro_atencion ON estudiantes (centro_atencion_id);

CREATE TABLE cuentas_estudiante (
    estudiante_id INTEGER PRIMARY KEY REFERENCES estudiantes(id) ON DELETE CASCADE,
    correo VARCHAR(150) NOT NULL UNIQUE,
    contrasena_hash VARCHAR(255) NOT NULL,
    fecha_creacion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Solicitudes y revisión ----------------------------------------------------

CREATE TABLE solicitudes_beca (
    id BIGSERIAL PRIMARY KEY,
    estudiante_id INTEGER NOT NULL REFERENCES estudiantes(id) ON DELETE CASCADE,
    programa_solicitado VARCHAR(40) NOT NULL,
    convocatoria VARCHAR(80) NOT NULL,
    estado VARCHAR(20) NOT NULL DEFAULT 'en_revision',
    datos JSONB NOT NULL DEFAULT '{}'::jsonb,
    observaciones_admin TEXT,
    fecha_solicitud TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_actualizacion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    senior_asignado_id INTEGER REFERENCES administradores(id) ON DELETE RESTRICT,
    junior_asignado_id INTEGER,
    CONSTRAINT solicitudes_beca_estado_check
        CHECK (estado IN ('borrador', 'en_revision', 'pendiente_aprobacion',
                          'aprobada', 'rechazada', 'requiere_cambios')),
    CONSTRAINT fk_solicitudes_beca_junior_asignado
        FOREIGN KEY (junior_asignado_id) REFERENCES administradores(id) ON DELETE RESTRICT
);
CREATE INDEX ix_solicitudes_beca_estudiante ON solicitudes_beca (estudiante_id, fecha_solicitud DESC);
CREATE INDEX ix_solicitudes_beca_estado ON solicitudes_beca (estado);
CREATE INDEX ix_solicitudes_beca_senior_pendientes
    ON solicitudes_beca (senior_asignado_id, estado) WHERE estado = 'pendiente_aprobacion';
CREATE INDEX ix_solicitudes_beca_junior_revision
    ON solicitudes_beca (junior_asignado_id, estado) WHERE estado = 'en_revision';
CREATE UNIQUE INDEX uq_solicitudes_beca_estudiante_no_rechazada
    ON solicitudes_beca (estudiante_id) WHERE estado <> 'rechazada';

CREATE TABLE documentos (
    id SERIAL PRIMARY KEY,
    estudiante_id INTEGER NOT NULL REFERENCES estudiantes(id),
    tipo_documento_id INTEGER NOT NULL REFERENCES tipos_documento(id),
    ruta_archivo VARCHAR(255) NOT NULL,
    fecha_carga TIMESTAMP NOT NULL DEFAULT now(),
    estado VARCHAR(15) NOT NULL DEFAULT 'pendiente',
    solicitud_id BIGINT REFERENCES solicitudes_beca(id) ON DELETE CASCADE,
    observacion VARCHAR(500),
    revisado_por_id INTEGER REFERENCES administradores(id) ON DELETE SET NULL,
    fecha_revision TIMESTAMP WITHOUT TIME ZONE,
    CONSTRAINT ck_documentos_estado CHECK (estado IN ('pendiente', 'verificado', 'rechazado'))
);
CREATE INDEX ix_documentos_solicitud ON documentos (solicitud_id);

CREATE TABLE ausencias_administrador (
    id SERIAL PRIMARY KEY,
    administrador_id INTEGER NOT NULL REFERENCES administradores(id) ON DELETE RESTRICT,
    fecha_inicio DATE NOT NULL,
    fecha_fin DATE NOT NULL,
    estado VARCHAR(20) NOT NULL DEFAULT 'programada',
    motivo VARCHAR(500),
    creado_por_id INTEGER REFERENCES administradores(id) ON DELETE RESTRICT,
    fecha_creacion TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_cancelacion TIMESTAMP WITHOUT TIME ZONE,
    cancelado_por_id INTEGER REFERENCES administradores(id) ON DELETE RESTRICT,
    procesada_inicio_at TIMESTAMP WITHOUT TIME ZONE,
    CONSTRAINT ck_ausencias_administrador_fechas CHECK (fecha_fin >= fecha_inicio),
    CONSTRAINT ck_ausencias_administrador_estado CHECK (estado IN ('programada', 'cancelada')),
    CONSTRAINT ck_ausencias_administrador_cancelacion CHECK (
        (estado = 'programada' AND fecha_cancelacion IS NULL)
        OR (estado = 'cancelada' AND fecha_cancelacion IS NOT NULL)
    )
);
CREATE INDEX ix_ausencias_administrador_periodo
    ON ausencias_administrador (administrador_id, fecha_inicio, fecha_fin) WHERE estado = 'programada';

CREATE TABLE historial_asignaciones_solicitud (
    id BIGSERIAL PRIMARY KEY,
    solicitud_id BIGINT NOT NULL REFERENCES solicitudes_beca(id) ON DELETE RESTRICT,
    rol_revisor VARCHAR(20) NOT NULL,
    accion VARCHAR(20) NOT NULL,
    revisor_anterior_id INTEGER REFERENCES administradores(id) ON DELETE RESTRICT,
    revisor_nuevo_id INTEGER REFERENCES administradores(id) ON DELETE RESTRICT,
    realizado_por_id INTEGER REFERENCES administradores(id) ON DELETE RESTRICT,
    motivo VARCHAR(500),
    fecha_evento TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_historial_asignacion_rol CHECK (rol_revisor IN ('junior', 'senior')),
    CONSTRAINT ck_historial_asignacion_accion CHECK (accion IN ('asignacion', 'reasignacion')),
    CONSTRAINT ck_historial_asignacion_cambio CHECK (
        (accion = 'asignacion' AND revisor_anterior_id IS NULL AND revisor_nuevo_id IS NOT NULL)
        OR (accion = 'reasignacion' AND revisor_anterior_id IS NOT NULL
            AND revisor_anterior_id IS DISTINCT FROM revisor_nuevo_id)
    )
);
CREATE INDEX ix_historial_asignaciones_solicitud_fecha
    ON historial_asignaciones_solicitud (solicitud_id, fecha_evento DESC);
CREATE INDEX ix_historial_asignaciones_revisor_fecha
    ON historial_asignaciones_solicitud (revisor_nuevo_id, fecha_evento DESC);

-- Becas, cuentas bancarias y pagos ------------------------------------------

CREATE TABLE becas (
    id SERIAL PRIMARY KEY,
    estudiante_id INTEGER NOT NULL REFERENCES estudiantes(id),
    tipo_beca_id INTEGER NOT NULL REFERENCES tipos_beca(id),
    fecha_otorgamiento DATE NOT NULL,
    estado VARCHAR(10) NOT NULL DEFAULT 'activa',
    solicitud_id BIGINT,
    CONSTRAINT fk_becas_solicitud
        FOREIGN KEY (solicitud_id) REFERENCES solicitudes_beca(id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX uq_becas_estudiante_activa ON becas (estudiante_id) WHERE estado = 'activa';
CREATE UNIQUE INDEX uq_becas_solicitud_id ON becas (solicitud_id) WHERE solicitud_id IS NOT NULL;

CREATE TABLE cuentas_bancarias_estudiante (
    id BIGSERIAL PRIMARY KEY,
    estudiante_id INTEGER NOT NULL REFERENCES estudiantes(id) ON DELETE RESTRICT,
    banco VARCHAR(100) NOT NULL,
    tipo_cuenta VARCHAR(30) NOT NULL,
    numero_cuenta VARCHAR(50) NOT NULL,
    titular VARCHAR(150) NOT NULL,
    estado VARCHAR(20) NOT NULL DEFAULT 'activa' CHECK (estado IN ('activa', 'inactiva')),
    fecha_creacion TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_actualizacion TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    titular_unico_confirmado BOOLEAN NOT NULL DEFAULT FALSE,
    certificacion_ruta VARCHAR(255),
    certificacion_nombre_archivo VARCHAR(255),
    certificacion_estado VARCHAR(30) NOT NULL DEFAULT 'faltante',
    certificacion_fecha_revision TIMESTAMP WITHOUT TIME ZONE,
    certificacion_revisada_por_id INTEGER REFERENCES administradores(id) ON DELETE SET NULL,
    certificacion_observacion VARCHAR(1000),
    CONSTRAINT ck_cuentas_bancarias_certificacion_estado
        CHECK (certificacion_estado IN ('faltante', 'pendiente_revision', 'verificada', 'rechazada'))
);
CREATE UNIQUE INDEX ux_cuenta_bancaria_estudiante_activa
    ON cuentas_bancarias_estudiante (estudiante_id) WHERE estado = 'activa';
CREATE INDEX ix_cuenta_bancaria_estudiante
    ON cuentas_bancarias_estudiante (estudiante_id, fecha_creacion DESC);

CREATE TABLE pagos (
    id SERIAL PRIMARY KEY,
    beca_id INTEGER NOT NULL REFERENCES becas(id),
    monto NUMERIC(10, 2) NOT NULL,
    fecha_pago DATE NOT NULL,
    estado VARCHAR(24) NOT NULL DEFAULT 'pendiente',
    cuenta_bancaria_id BIGINT,
    periodo VARCHAR(40),
    referencia_simulacion VARCHAR(40),
    fecha_ejecucion_simulada TIMESTAMP WITHOUT TIME ZONE,
    creado_por_id INTEGER REFERENCES administradores(id) ON DELETE RESTRICT,
    simulado_por_id INTEGER REFERENCES administradores(id) ON DELETE RESTRICT,
    CONSTRAINT fk_pagos_cuenta_bancaria
        FOREIGN KEY (cuenta_bancaria_id) REFERENCES cuentas_bancarias_estudiante(id) ON DELETE RESTRICT
);
CREATE UNIQUE INDEX ux_pagos_referencia_simulacion
    ON pagos (referencia_simulacion) WHERE referencia_simulacion IS NOT NULL;

CREATE TABLE historial_pagos (
    id BIGSERIAL PRIMARY KEY,
    pago_id INTEGER NOT NULL REFERENCES pagos(id) ON DELETE RESTRICT,
    estado_anterior VARCHAR(24),
    estado_nuevo VARCHAR(24) NOT NULL,
    realizado_por_id INTEGER REFERENCES administradores(id) ON DELETE RESTRICT,
    nota VARCHAR(500),
    fecha_evento TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_historial_pagos_fecha ON historial_pagos (pago_id, fecha_evento DESC);

-- Auditoría (solo lectura) --------------------------------------------------

CREATE TABLE registros_auditoria (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    administrador_id INTEGER REFERENCES administradores(id) ON DELETE SET NULL,
    administrador_usuario VARCHAR(50) NOT NULL,
    administrador_nombre VARCHAR(150),
    administrador_rol VARCHAR(20) NOT NULL,
    centro_atencion_id INTEGER NOT NULL,
    accion VARCHAR(30) NOT NULL,
    modulo VARCHAR(80) NOT NULL,
    registro_tipo VARCHAR(80) NOT NULL,
    registro_id VARCHAR(100),
    beneficiario_id INTEGER,
    beneficiario VARCHAR(250),
    valores_anteriores JSONB,
    valores_nuevos JSONB,
    direccion_ip VARCHAR(64),
    navegador VARCHAR(500),
    ruta VARCHAR(300) NOT NULL,
    metodo_http VARCHAR(10) NOT NULL,
    fecha_evento TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_registros_auditoria_centro_fecha ON registros_auditoria (centro_atencion_id, fecha_evento DESC);
CREATE INDEX ix_registros_auditoria_admin_fecha ON registros_auditoria (administrador_id, fecha_evento DESC);
CREATE INDEX ix_registros_auditoria_accion_fecha ON registros_auditoria (accion, fecha_evento DESC);
CREATE INDEX ix_registros_auditoria_beneficiario_fecha ON registros_auditoria (beneficiario_id, fecha_evento DESC);

CREATE FUNCTION rechazar_cambios_registros_auditoria()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = public
AS $$
BEGIN
    RAISE EXCEPTION 'Los registros de auditoria son de solo lectura.';
END;
$$;

CREATE TRIGGER trg_registros_auditoria_inmutables
    BEFORE UPDATE OR DELETE ON registros_auditoria
    FOR EACH ROW EXECUTE FUNCTION rechazar_cambios_registros_auditoria();

-- Intentos de inicio de sesión (HU-48) ---------------------------------------

CREATE TABLE intentos_login (
    identificador VARCHAR(200) PRIMARY KEY,
    intentos_fallidos INTEGER NOT NULL DEFAULT 0,
    bloqueado_hasta TIMESTAMP WITHOUT TIME ZONE,
    ultimo_intento TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now()
);

-- Políticas, trazabilidad, notificaciones y duplicados (Sprint 10) -----------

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

-- Seguridad -----------------------------------------------------------------
-- RLS activado y sin políticas: los roles públicos de Supabase (anon,
-- authenticated) no pueden leer ni escribir. El backend se conecta como el
-- dueño de las tablas (postgres), que no está sujeto a RLS.

ALTER TABLE centros_educativos ENABLE ROW LEVEL SECURITY;
ALTER TABLE centros_atencion ENABLE ROW LEVEL SECURITY;
ALTER TABLE tipos_beca ENABLE ROW LEVEL SECURITY;
ALTER TABLE tipos_documento ENABLE ROW LEVEL SECURITY;
ALTER TABLE administradores ENABLE ROW LEVEL SECURITY;
ALTER TABLE estudiantes ENABLE ROW LEVEL SECURITY;
ALTER TABLE cuentas_estudiante ENABLE ROW LEVEL SECURITY;
ALTER TABLE solicitudes_beca ENABLE ROW LEVEL SECURITY;
ALTER TABLE documentos ENABLE ROW LEVEL SECURITY;
ALTER TABLE ausencias_administrador ENABLE ROW LEVEL SECURITY;
ALTER TABLE historial_asignaciones_solicitud ENABLE ROW LEVEL SECURITY;
ALTER TABLE becas ENABLE ROW LEVEL SECURITY;
ALTER TABLE cuentas_bancarias_estudiante ENABLE ROW LEVEL SECURITY;
ALTER TABLE pagos ENABLE ROW LEVEL SECURITY;
ALTER TABLE historial_pagos ENABLE ROW LEVEL SECURITY;
ALTER TABLE registros_auditoria ENABLE ROW LEVEL SECURITY;
ALTER TABLE intentos_login ENABLE ROW LEVEL SECURITY;
