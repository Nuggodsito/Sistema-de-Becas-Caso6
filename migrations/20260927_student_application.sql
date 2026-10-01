-- Ejecutar una sola vez en la base PostgreSQL/Supabase antes de desplegar
-- el backend y el frontend actualizados.

ALTER TABLE estudiantes
    ADD COLUMN IF NOT EXISTS fecha_nacimiento DATE,
    ADD COLUMN IF NOT EXISTS sexo VARCHAR(20),
    ADD COLUMN IF NOT EXISTS tipo_identificacion VARCHAR(30),
    ADD COLUMN IF NOT EXISTS nacionalidad VARCHAR(60),
    ADD COLUMN IF NOT EXISTS pais_origen VARCHAR(60),
    ADD COLUMN IF NOT EXISTS es_extranjero BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS anios_residencia INTEGER,
    ADD COLUMN IF NOT EXISTS representante_nombre VARCHAR(150),
    ADD COLUMN IF NOT EXISTS representante_cedula VARCHAR(20),
    ADD COLUMN IF NOT EXISTS representante_parentesco VARCHAR(60),
    ADD COLUMN IF NOT EXISTS representante_telefono VARCHAR(20),
    ADD COLUMN IF NOT EXISTS centro_educativo VARCHAR(200),
    ADD COLUMN IF NOT EXISTS tipo_centro VARCHAR(20),
    ADD COLUMN IF NOT EXISTS nivel_educativo VARCHAR(30),
    ADD COLUMN IF NOT EXISTS programa_solicitado VARCHAR(40),
    ADD COLUMN IF NOT EXISTS carrera VARCHAR(150),
    ADD COLUMN IF NOT EXISTS tipo_carrera VARCHAR(30),
    ADD COLUMN IF NOT EXISTS promedio_academico NUMERIC(4, 2),
    ADD COLUMN IF NOT EXISTS indice_academico NUMERIC(4, 2),
    ADD COLUMN IF NOT EXISTS ingreso_familiar NUMERIC(12, 2),
    ADD COLUMN IF NOT EXISTS personas_hogar INTEGER,
    ADD COLUMN IF NOT EXISTS tiene_discapacidad BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS detalle_discapacidad TEXT,
    ADD COLUMN IF NOT EXISTS banco VARCHAR(100),
    ADD COLUMN IF NOT EXISTS tipo_cuenta_bancaria VARCHAR(30),
    ADD COLUMN IF NOT EXISTS numero_cuenta VARCHAR(50),
    ADD COLUMN IF NOT EXISTS titular_cuenta VARCHAR(150);

INSERT INTO tipos_documento (nombre)
SELECT requerido.nombre
FROM (VALUES
    ('Identificación del estudiante'),
    ('Foto carné'),
    ('Identificación del representante'),
    ('Certificación migratoria'),
    ('Boletín de calificaciones'),
    ('Créditos académicos'),
    ('Comprobante de matrícula'),
    ('Declaración jurada socioeconómica'),
    ('Formulario de discapacidad'),
    ('Certificación bancaria'),
    ('Otro documento')
) AS requerido(nombre)
WHERE NOT EXISTS (
    SELECT 1
    FROM tipos_documento existente
    WHERE lower(existente.nombre) = lower(requerido.nombre)
);
