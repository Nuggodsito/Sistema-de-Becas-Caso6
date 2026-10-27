-- Vincula la aprobación de una solicitud con una beca activa elegible para pagos.
-- Ejecutar una sola vez en Supabase antes de desplegar el backend actualizado.
-- La migración conserva las becas anteriores y materializa solicitudes aprobadas.
BEGIN;

ALTER TABLE becas
    ADD COLUMN IF NOT EXISTS solicitud_id BIGINT;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_becas_solicitud'
    ) THEN
        ALTER TABLE becas
            ADD CONSTRAINT fk_becas_solicitud
            FOREIGN KEY (solicitud_id) REFERENCES solicitudes_beca(id) ON DELETE SET NULL;
    END IF;
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS uq_becas_solicitud_id
    ON becas (solicitud_id) WHERE solicitud_id IS NOT NULL;

-- El catálogo de formularios es la fuente del nombre oficial de cada tipo.
WITH programas(nombre) AS (
    VALUES
        ('Concurso General — Primaria'),
        ('Concurso General — Premedia y Media'),
        ('Concurso General — Universidad, primer ingreso'),
        ('Concurso General — Universidad, continuación'),
        ('Concurso General — Postgrado / Maestría'),
        ('Puesto distinguido'),
        ('Exoneración de impuesto de inmueble'),
        ('Beca deportiva'),
        ('Bellas artes'),
        ('Área cultural'),
        ('PASE-U'),
        ('Asistencia socioeconómica'),
        ('Apoyo por discapacidad'),
        ('Vulnerabilidad / pobreza'),
        ('Apoyo por corregimiento'),
        ('Erradicación del trabajo infantil'),
        ('Beca internacional'),
        ('Perfeccionamiento profesional para servidores públicos')
),
normalizados AS (
    SELECT nombre,
           regexp_replace(translate(lower(btrim(nombre)), 'áéíóúüñ', 'aeiouun'), '[^a-z0-9]+', ' ', 'g') AS clave
    FROM programas
)
INSERT INTO tipos_beca (nombre)
SELECT p.nombre
FROM normalizados p
WHERE NOT EXISTS (
    SELECT 1 FROM tipos_beca t
    WHERE regexp_replace(translate(lower(btrim(t.nombre)), 'áéíóúüñ', 'aeiouun'), '[^a-z0-9]+', ' ', 'g') = p.clave
);

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM solicitudes_beca s
        WHERE s.estado = 'aprobada'
          AND s.programa_solicitado NOT IN (
              'concurso_primaria', 'concurso_premedia_media', 'concurso_primer_ingreso',
              'concurso_continuacion', 'concurso_postgrado', 'puesto_distinguido',
              'exoneracion', 'deporte', 'bellas_artes', 'cultura', 'pase_u',
              'socioeconomico', 'discapacidad', 'vulnerabilidad', 'corregimiento',
              'trabajo_infantil', 'internacional', 'servidores_publicos'
          )
    ) THEN
        RAISE EXCEPTION 'Migración detenida: hay solicitudes aprobadas con un programa fuera del catálogo.';
    END IF;
END $$;

-- Si ya existe una beca activa para una solicitud aprobada, solo se vincula
-- automáticamente cuando su tipo coincide con el programa solicitado.
WITH programas(programa_id, nombre) AS (
    VALUES
        ('concurso_primaria', 'Concurso General — Primaria'),
        ('concurso_premedia_media', 'Concurso General — Premedia y Media'),
        ('concurso_primer_ingreso', 'Concurso General — Universidad, primer ingreso'),
        ('concurso_continuacion', 'Concurso General — Universidad, continuación'),
        ('concurso_postgrado', 'Concurso General — Postgrado / Maestría'),
        ('puesto_distinguido', 'Puesto distinguido'), ('exoneracion', 'Exoneración de impuesto de inmueble'),
        ('deporte', 'Beca deportiva'), ('bellas_artes', 'Bellas artes'), ('cultura', 'Área cultural'),
        ('pase_u', 'PASE-U'), ('socioeconomico', 'Asistencia socioeconómica'),
        ('discapacidad', 'Apoyo por discapacidad'), ('vulnerabilidad', 'Vulnerabilidad / pobreza'),
        ('corregimiento', 'Apoyo por corregimiento'), ('trabajo_infantil', 'Erradicación del trabajo infantil'),
        ('internacional', 'Beca internacional'),
        ('servidores_publicos', 'Perfeccionamiento profesional para servidores públicos')
), tipos AS (
    SELECT t.id, regexp_replace(translate(lower(btrim(t.nombre)), 'áéíóúüñ', 'aeiouun'), '[^a-z0-9]+', ' ', 'g') AS clave
    FROM tipos_beca t
), solicitudes_catalogadas AS (
    SELECT s.id, s.estudiante_id,
           regexp_replace(translate(lower(btrim(p.nombre)), 'áéíóúüñ', 'aeiouun'), '[^a-z0-9]+', ' ', 'g') AS clave
    FROM solicitudes_beca s JOIN programas p ON p.programa_id = s.programa_solicitado
    WHERE s.estado = 'aprobada'
)
UPDATE becas b
SET solicitud_id = s.id
FROM solicitudes_catalogadas s
JOIN tipos t ON t.clave = s.clave
WHERE b.estudiante_id = s.estudiante_id
  AND b.estado = 'activa'
  AND b.tipo_beca_id = t.id
  AND b.solicitud_id IS NULL
  AND NOT EXISTS (SELECT 1 FROM becas linked WHERE linked.solicitud_id = s.id);

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM solicitudes_beca s
        JOIN becas b ON b.estudiante_id = s.estudiante_id AND b.estado = 'activa'
        WHERE s.estado = 'aprobada'
          AND b.solicitud_id IS NULL
          AND NOT EXISTS (
              SELECT 1
              FROM tipos_beca t
              JOIN (VALUES
                  ('concurso_primaria', 'Concurso General — Primaria'),
                  ('concurso_premedia_media', 'Concurso General — Premedia y Media'),
                  ('concurso_primer_ingreso', 'Concurso General — Universidad, primer ingreso'),
                  ('concurso_continuacion', 'Concurso General — Universidad, continuación'),
                  ('concurso_postgrado', 'Concurso General — Postgrado / Maestría'),
                  ('puesto_distinguido', 'Puesto distinguido'), ('exoneracion', 'Exoneración de impuesto de inmueble'),
                  ('deporte', 'Beca deportiva'), ('bellas_artes', 'Bellas artes'), ('cultura', 'Área cultural'),
                  ('pase_u', 'PASE-U'), ('socioeconomico', 'Asistencia socioeconómica'),
                  ('discapacidad', 'Apoyo por discapacidad'), ('vulnerabilidad', 'Vulnerabilidad / pobreza'),
                  ('corregimiento', 'Apoyo por corregimiento'), ('trabajo_infantil', 'Erradicación del trabajo infantil'),
                  ('internacional', 'Beca internacional'),
                  ('servidores_publicos', 'Perfeccionamiento profesional para servidores públicos')
              ) AS p(programa_id, nombre) ON p.programa_id = s.programa_solicitado
              WHERE t.id = b.tipo_beca_id
                AND regexp_replace(translate(lower(btrim(t.nombre)), 'áéíóúüñ', 'aeiouun'), '[^a-z0-9]+', ' ', 'g')
                    = regexp_replace(translate(lower(btrim(p.nombre)), 'áéíóúüñ', 'aeiouun'), '[^a-z0-9]+', ' ', 'g')
          )
    ) THEN
        RAISE EXCEPTION 'Migración detenida: una solicitud aprobada tiene una beca activa de otro tipo. Revise esos registros manualmente.';
    END IF;
END $$;

WITH programas(programa_id, nombre) AS (
    VALUES
        ('concurso_primaria', 'Concurso General — Primaria'),
        ('concurso_premedia_media', 'Concurso General — Premedia y Media'),
        ('concurso_primer_ingreso', 'Concurso General — Universidad, primer ingreso'),
        ('concurso_continuacion', 'Concurso General — Universidad, continuación'),
        ('concurso_postgrado', 'Concurso General — Postgrado / Maestría'),
        ('puesto_distinguido', 'Puesto distinguido'), ('exoneracion', 'Exoneración de impuesto de inmueble'),
        ('deporte', 'Beca deportiva'), ('bellas_artes', 'Bellas artes'), ('cultura', 'Área cultural'),
        ('pase_u', 'PASE-U'), ('socioeconomico', 'Asistencia socioeconómica'),
        ('discapacidad', 'Apoyo por discapacidad'), ('vulnerabilidad', 'Vulnerabilidad / pobreza'),
        ('corregimiento', 'Apoyo por corregimiento'), ('trabajo_infantil', 'Erradicación del trabajo infantil'),
        ('internacional', 'Beca internacional'),
        ('servidores_publicos', 'Perfeccionamiento profesional para servidores públicos')
), tipos AS (
    SELECT t.id, regexp_replace(translate(lower(btrim(t.nombre)), 'áéíóúüñ', 'aeiouun'), '[^a-z0-9]+', ' ', 'g') AS clave
    FROM tipos_beca t
), solicitudes_catalogadas AS (
    SELECT s.id, s.estudiante_id, s.fecha_actualizacion, s.fecha_solicitud,
           regexp_replace(translate(lower(btrim(p.nombre)), 'áéíóúüñ', 'aeiouun'), '[^a-z0-9]+', ' ', 'g') AS clave
    FROM solicitudes_beca s JOIN programas p ON p.programa_id = s.programa_solicitado
    WHERE s.estado = 'aprobada'
)
INSERT INTO becas (estudiante_id, tipo_beca_id, fecha_otorgamiento, estado, solicitud_id)
SELECT s.estudiante_id, t.id, COALESCE(s.fecha_actualizacion, s.fecha_solicitud)::date, 'activa', s.id
FROM solicitudes_catalogadas s
JOIN tipos t ON t.clave = s.clave
WHERE NOT EXISTS (SELECT 1 FROM becas b WHERE b.solicitud_id = s.id)
  AND NOT EXISTS (SELECT 1 FROM becas b WHERE b.estudiante_id = s.estudiante_id AND b.estado = 'activa');

COMMIT;
