-- Complemento requerido para procesar automaticamente el inicio de ausencias
-- y conservar eventos cuando no hay otro revisor elegible.
-- Ejecutar despues de 20261023_reviewer_vacations_reassignment.sql.

BEGIN;

ALTER TABLE ausencias_administrador
    ADD COLUMN IF NOT EXISTS procesada_inicio_at TIMESTAMP WITHOUT TIME ZONE;

ALTER TABLE historial_asignaciones_solicitud
    ALTER COLUMN revisor_nuevo_id DROP NOT NULL;

ALTER TABLE historial_asignaciones_solicitud
    DROP CONSTRAINT IF EXISTS ck_historial_asignacion_cambio;

ALTER TABLE historial_asignaciones_solicitud
    ADD CONSTRAINT ck_historial_asignacion_cambio
    CHECK (
        (accion = 'asignacion'
         AND revisor_anterior_id IS NULL
         AND revisor_nuevo_id IS NOT NULL)
        OR
        (accion = 'reasignacion'
         AND revisor_anterior_id IS NOT NULL
         AND revisor_anterior_id IS DISTINCT FROM revisor_nuevo_id)
    );

COMMIT;
