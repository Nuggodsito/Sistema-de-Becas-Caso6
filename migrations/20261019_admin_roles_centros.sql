-- Ejecutar una vez en PostgreSQL/Supabase antes de desplegar el backend y frontend.
-- Los estudiantes y administradores existentes quedan sin centro hasta asignarles
-- la oficina real; no se infiere la oficina a partir del domicilio del estudiante.

CREATE TABLE IF NOT EXISTS centros_atencion (
    id SERIAL PRIMARY KEY,
    codigo VARCHAR(50) NOT NULL UNIQUE,
    nombre VARCHAR(150) NOT NULL,
    provincia VARCHAR(30) NOT NULL,
    tipo VARCHAR(30) NOT NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE INDEX IF NOT EXISTS ix_centros_atencion_provincia
    ON centros_atencion (provincia);

INSERT INTO centros_atencion (codigo, nombre, provincia, tipo) VALUES
    ('planta_central', 'Planta Central, Ciudad de Panamá (El Carmen)', 'panama', 'sede_central'),
    ('panama_centro', 'Dirección Provincial de Panamá Centro', 'panama', 'direccion_provincial'),
    ('san_miguelito', 'Agencia Regional de San Miguelito', 'panama', 'agencia_regional'),
    ('panama_norte', 'Agencia Regional de Panamá Norte', 'panama', 'agencia_regional'),
    ('panama_este', 'Agencia Regional de Panamá Este (Chepo / Tortí)', 'panama', 'agencia_regional'),
    ('penonome', 'Dirección Provincial de Coclé, Penonomé', 'cocle', 'direccion_provincial'),
    ('aguadulce', 'Agencia Regional de Aguadulce', 'cocle', 'agencia_regional'),
    ('chitre', 'Dirección Provincial de Herrera, Chitré', 'herrera', 'direccion_provincial'),
    ('las_tablas', 'Dirección Provincial de Los Santos, Las Tablas', 'los_santos', 'direccion_provincial'),
    ('santiago_veraguas', 'Dirección Provincial de Veraguas, Santiago', 'veraguas', 'direccion_provincial'),
    ('sona', 'Agencia Regional de Soná', 'veraguas', 'agencia_regional'),
    ('changuinola', 'Dirección Provincial de Bocas del Toro, Changuinola', 'bocas_del_toro', 'direccion_provincial'),
    ('david', 'Dirección Provincial de Chiriquí, David', 'chiriqui', 'direccion_provincial'),
    ('bugaba', 'Agencia Regional de Bugaba', 'chiriqui', 'agencia_regional'),
    ('baru', 'Agencia Regional de Barú, Puerto Armuelles', 'chiriqui', 'agencia_regional'),
    ('colon', 'Dirección Provincial de Colón, Ciudad de Colón', 'colon', 'direccion_provincial'),
    ('la_palma', 'Dirección Provincial de Darién, La Palma', 'darien', 'direccion_provincial'),
    ('meteti', 'Oficina de Enlace de Metetí', 'darien', 'oficina_enlace'),
    ('la_chorrera', 'Dirección Provincial de Panamá Oeste, La Chorrera', 'panama_oeste', 'direccion_provincial'),
    ('arraijan', 'Agencia Regional de Arraiján', 'panama_oeste', 'agencia_regional'),
    ('coronado', 'Agencia Regional de Coronado', 'panama_oeste', 'agencia_regional'),
    ('guna_yala', 'Dirección Comarcal de Guna Yala', 'guna_yala', 'direccion_comarcal'),
    ('embera_wounaan', 'Dirección Comarcal Emberá-Wounaan', 'embera_wounaan', 'direccion_comarcal'),
    ('ngabe_bugle', 'Dirección Comarcal Ngäbe-Buglé', 'ngabe_bugle', 'direccion_comarcal')
ON CONFLICT (codigo) DO UPDATE SET
    nombre = EXCLUDED.nombre,
    provincia = EXCLUDED.provincia,
    tipo = EXCLUDED.tipo,
    activo = TRUE;

ALTER TABLE estudiantes
    ADD COLUMN IF NOT EXISTS centro_atencion_id INTEGER
        REFERENCES centros_atencion(id) ON DELETE SET NULL;

ALTER TABLE administradores
    ADD COLUMN IF NOT EXISTS rol VARCHAR(20) NOT NULL DEFAULT 'junior',
    ADD COLUMN IF NOT EXISTS centro_atencion_id INTEGER
        REFERENCES centros_atencion(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS alcance VARCHAR(20) NOT NULL DEFAULT 'centro';

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_administradores_rol') THEN
        ALTER TABLE administradores ADD CONSTRAINT ck_administradores_rol
            CHECK (rol IN ('junior', 'senior'));
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_administradores_alcance') THEN
        ALTER TABLE administradores ADD CONSTRAINT ck_administradores_alcance
            CHECK (alcance IN ('centro', 'provincia'));
    END IF;
END;
$$;

CREATE INDEX IF NOT EXISTS ix_estudiantes_centro_atencion
    ON estudiantes (centro_atencion_id);
CREATE INDEX IF NOT EXISTS ix_administradores_centro_atencion
    ON administradores (centro_atencion_id);

-- Los estados aprobada y rechazada solo pueden ser asignados por un Senior.
ALTER TABLE solicitudes_beca
    DROP CONSTRAINT IF EXISTS solicitudes_beca_estado_check;
ALTER TABLE solicitudes_beca
    ADD CONSTRAINT solicitudes_beca_estado_check
    CHECK (estado IN ('borrador', 'en_revision', 'pendiente_aprobacion',
                      'aprobada', 'rechazada', 'requiere_cambios'));

CREATE INDEX IF NOT EXISTS ix_solicitudes_beca_estado
    ON solicitudes_beca (estado);

-- Antes de habilitar las vistas regionales, asigna el centro real a los registros
-- preexistentes. Ejemplo: UPDATE estudiantes SET centro_atencion_id =
-- (SELECT id FROM centros_atencion WHERE codigo = 'penonome') WHERE id = <ID>;
-- Asigna el primer Senior manualmente y luego podrá dar de alta a otros:
-- UPDATE administradores SET rol = 'senior', centro_atencion_id =
-- (SELECT id FROM centros_atencion WHERE codigo = 'planta_central'), alcance = 'provincia'
-- WHERE usuario = '<USUARIO_ADMIN_EXISTENTE>';
