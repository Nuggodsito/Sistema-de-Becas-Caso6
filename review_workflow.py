from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_

from extensions import db
from models import (
    Administrador,
    AusenciaAdministrador,
    CentroAtencion,
    HistorialAsignacionSolicitud,
    SolicitudBeca,
)

BOGOTA = ZoneInfo("America/Bogota")
OPEN_STATES = {"junior": "en_revision", "senior": "pendiente_aprobacion"}


def bogota_now():
    return datetime.now(BOGOTA).replace(tzinfo=None)


def is_on_vacation(admin_id, on_date=None):
    on_date = on_date or bogota_now().date()
    return db.session.query(AusenciaAdministrador.id).filter(
        AusenciaAdministrador.administrador_id == admin_id,
        AusenciaAdministrador.estado == "programada",
        AusenciaAdministrador.fecha_inicio <= on_date,
        AusenciaAdministrador.fecha_fin >= on_date,
    ).first() is not None


def admin_availability(admin):
    on_vacation = bool(admin and admin.activo and is_on_vacation(admin.id))
    absence = None
    if on_vacation:
        absence = (db.session.query(AusenciaAdministrador)
                   .filter(AusenciaAdministrador.administrador_id == admin.id,
                           AusenciaAdministrador.estado == "programada",
                           AusenciaAdministrador.fecha_inicio <= bogota_now().date(),
                           AusenciaAdministrador.fecha_fin >= bogota_now().date())
                   .order_by(AusenciaAdministrador.fecha_fin.desc()).first())
    return {
        "activo": bool(admin and admin.activo),
        "en_vacaciones": on_vacation,
        "acceso_limitado": on_vacation,
        "vacaciones_hasta": absence.fecha_fin.isoformat() if absence else None,
        "mensaje": (
            f"Tu acceso está limitado por vacaciones hasta el {absence.fecha_fin.isoformat()}. "
            "Puedes consultar información, pero no revisar documentos ni modificar solicitudes."
            if absence else None
        ),
    }


def eligible_reviewers(student, role, on_date=None, exclude_ids=None):
    on_date = on_date or bogota_now().date()
    exclude_ids = set(exclude_ids or ())
    center = student.centro_atencion
    if not center:
        return []

    candidates = (db.session.query(Administrador)
                  .join(CentroAtencion, Administrador.centro_atencion_id == CentroAtencion.id)
                  .filter(Administrador.rol == role,
                          Administrador.activo.is_(True),
                          CentroAtencion.activo.is_(True))
                  .filter(or_(and_(Administrador.alcance == "centro",
                                   Administrador.centro_atencion_id == center.id),
                              and_(Administrador.alcance == "provincia",
                                   CentroAtencion.provincia == center.provincia)))
                  .order_by(Administrador.id.asc()).all())
    if not candidates:
        return []

    away_ids = {row[0] for row in db.session.query(AusenciaAdministrador.administrador_id)
                .filter(AusenciaAdministrador.estado == "programada",
                        AusenciaAdministrador.fecha_inicio <= on_date,
                        AusenciaAdministrador.fecha_fin >= on_date).all()}
    unavailable_ids = away_ids | exclude_ids
    return [admin for admin in candidates if admin.id not in unavailable_ids]


def least_loaded_reviewer(student, role, on_date=None, exclude_ids=None, exclude_application_id=None):
    candidates = eligible_reviewers(student, role, on_date, exclude_ids)
    if not candidates:
        return None

    field = SolicitudBeca.junior_asignado_id if role == "junior" else SolicitudBeca.senior_asignado_id
    counts = dict(db.session.query(field, func.count(SolicitudBeca.id))
                  .filter(SolicitudBeca.estado == OPEN_STATES[role],
                          field.in_([admin.id for admin in candidates]))
                  .group_by(field).all())
    if exclude_application_id:
        current = db.session.get(SolicitudBeca, exclude_application_id)
        current_id = getattr(current, "junior_asignado_id" if role == "junior" else "senior_asignado_id", None)
        if current_id in counts:
            counts[current_id] = max(0, counts[current_id] - 1)
    return min(candidates, key=lambda admin: (counts.get(admin.id, 0), admin.id))


def record_assignment(application, role, new_admin_id, actor_id=None, reason=None):
    attribute = "junior_asignado_id" if role == "junior" else "senior_asignado_id"
    previous_id = getattr(application, attribute)
    if previous_id == new_admin_id:
        return False

    setattr(application, attribute, new_admin_id)
    if previous_id is None and new_admin_id is None:
        return False
    db.session.add(HistorialAsignacionSolicitud(
        solicitud_id=application.id,
        rol_revisor=role,
        accion="asignacion" if previous_id is None else "reasignacion",
        revisor_anterior_id=previous_id,
        revisor_nuevo_id=new_admin_id,
        realizado_por_id=actor_id,
        motivo=reason,
    ))
    return True


def assign_application(application, role, actor_id=None, reason="Asignación automática"):
    reviewer = least_loaded_reviewer(
        application.estudiante, role, exclude_application_id=application.id
    )
    record_assignment(application, role, reviewer.id if reviewer else None, actor_id, reason)
    return reviewer


def reassign_open_work(admin_id, actor_id=None, reason="Reasignación por inactividad"):
    rows = (db.session.query(SolicitudBeca)
            .filter(or_(and_(SolicitudBeca.estado == "en_revision",
                             SolicitudBeca.junior_asignado_id == admin_id),
                        and_(SolicitudBeca.estado == "pendiente_aprobacion",
                             SolicitudBeca.senior_asignado_id == admin_id)))
            .order_by(SolicitudBeca.fecha_solicitud, SolicitudBeca.id)
            .with_for_update().all())
    for application in rows:
        role = "junior" if application.estado == "en_revision" else "senior"
        replacement = least_loaded_reviewer(
            application.estudiante, role, exclude_ids={admin_id},
            exclude_application_id=application.id,
        )
        record_assignment(application, role, replacement.id if replacement else None,
                          actor_id, reason)
    return len(rows)


def process_due_absences():
    """Aplica una sola vez cada ausencia al llegar su fecha de inicio.

    Se ejecuta al recibir una petición autenticada; por eso el proceso no
    necesita un worker aparte y se activa con el siguiente uso de la API.
    """
    today = bogota_now().date()
    due = (db.session.query(AusenciaAdministrador)
           .filter(AusenciaAdministrador.estado == "programada",
                   AusenciaAdministrador.fecha_inicio <= today,
                   AusenciaAdministrador.fecha_fin >= today,
                   AusenciaAdministrador.procesada_inicio_at.is_(None))
           .order_by(AusenciaAdministrador.fecha_inicio, AusenciaAdministrador.id)
           .with_for_update().all())
    if not due:
        return

    for absence in due:
        absence.procesada_inicio_at = bogota_now()
        reassign_open_work(
            absence.administrador_id,
            reason=f"Vacaciones programadas: ausencia #{absence.id}",
        )
    db.session.commit()
