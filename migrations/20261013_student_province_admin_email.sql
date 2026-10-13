ALTER TABLE estudiantes
    ADD COLUMN IF NOT EXISTS provincia VARCHAR(30);

ALTER TABLE administradores
    ADD COLUMN IF NOT EXISTS correo VARCHAR(150);

CREATE UNIQUE INDEX IF NOT EXISTS uq_administradores_correo_lower
    ON administradores (LOWER(correo))
    WHERE correo IS NOT NULL AND correo <> '';
