-- Ejecutar después de 20260927_student_application.sql y
-- 20260930_student_portal.sql. No modifica ni elimina datos existentes.

DO $$
BEGIN
    IF EXISTS (
        SELECT estudiante_id
        FROM becas
        WHERE estado = 'activa'
        GROUP BY estudiante_id
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION
            'Migración cancelada: hay estudiantes con más de una beca activa en becas. Resuelva los duplicados manualmente y vuelva a ejecutar.';
    END IF;

    IF EXISTS (
        SELECT estudiante_id
        FROM solicitudes_beca
        WHERE estado <> 'rechazada'
        GROUP BY estudiante_id
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION
            'Migración cancelada: hay estudiantes con más de una solicitud no rechazada en solicitudes_beca. Resuelva los duplicados manualmente y vuelva a ejecutar.';
    END IF;
END;
$$;

CREATE UNIQUE INDEX IF NOT EXISTS uq_becas_estudiante_activa
    ON becas (estudiante_id)
    WHERE estado = 'activa';

CREATE UNIQUE INDEX IF NOT EXISTS uq_solicitudes_beca_estudiante_no_rechazada
    ON solicitudes_beca (estudiante_id)
    WHERE estado <> 'rechazada';
