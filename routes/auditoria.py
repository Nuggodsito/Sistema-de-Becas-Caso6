from datetime import datetime, time, timedelta, timezone

from flask import Blueprint, g, jsonify, request

from api import error, require_admin_role
from extensions import db
from models import Administrador, RegistroAuditoria

bp = Blueprint("auditoria", __name__)


def _date_filter(name):
    value = request.args.get(name)
    if value is None:
        return None, None
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None, error(f"{name} debe tener formato AAAA-MM-DD.", 400)
    return parsed, None


@bp.get("/auditoria")
@require_admin_role("senior")
def listar_registros():
    admin = db.session.get(Administrador, g.auth_claims["admin_id"])
    if not admin or not admin.centro_atencion_id:
        return error("Tu cuenta Senior no tiene una oficina de trabajo asignada.", 403)

    start_date, validation_error = _date_filter("desde")
    if validation_error:
        return validation_error
    end_date, validation_error = _date_filter("hasta")
    if validation_error:
        return validation_error
    if start_date and end_date and start_date > end_date:
        return error("La fecha desde no puede ser posterior a la fecha hasta.", 400)

    query = RegistroAuditoria.query.filter_by(centro_atencion_id=admin.centro_atencion_id)
    administrator_id = request.args.get("administrador_id", type=int)
    if request.args.get("administrador_id") and administrator_id is None:
        return error("administrador_id debe ser un entero.", 400)
    if administrator_id is not None:
        query = query.filter_by(administrador_id=administrator_id)

    action = request.args.get("accion")
    if action:
        if action not in {"creacion", "edicion", "eliminacion", "aprobacion", "rechazo", "inicio_sesion"}:
            return error("El filtro accion no es válido.", 400)
        query = query.filter_by(accion=action)

    beneficiary = request.args.get("beneficiario", "").strip()
    if beneficiary:
        query = query.filter(RegistroAuditoria.beneficiario.ilike(f"%{beneficiary}%"))

    if start_date:
        start = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        query = query.filter(RegistroAuditoria.fecha_evento >= start)
    if end_date:
        end = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=timezone.utc)
        query = query.filter(RegistroAuditoria.fecha_evento < end)

    page = request.args.get("pagina", default=1, type=int)
    page_size = request.args.get("limite", default=50, type=int)
    if page is None or page < 1:
        return error("pagina debe ser un entero mayor que cero.", 400)
    if page_size is None or not 1 <= page_size <= 100:
        return error("limite debe estar entre 1 y 100.", 400)

    total = query.count()
    rows = (query.order_by(RegistroAuditoria.fecha_evento.desc(), RegistroAuditoria.id.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    administrators = (
        db.session.query(Administrador)
        .filter_by(centro_atencion_id=admin.centro_atencion_id)
        .order_by(Administrador.nombre_completo, Administrador.usuario)
        .all()
    )
    response = jsonify({
        "administradores": [{
            "id": row.id,
            "usuario": row.usuario,
            "nombre": row.nombre_completo,
            "rol": row.rol,
        } for row in administrators],
        "registros": [{
            "id": row.id,
            "fecha": row.fecha_evento.isoformat() if row.fecha_evento else None,
            "administrador": {
                "id": row.administrador_id,
                "usuario": row.administrador_usuario,
                "nombre": row.administrador_nombre,
                "rol": row.administrador_rol,
            },
            "accion": row.accion,
            "modulo": row.modulo,
            "registro": {"tipo": row.registro_tipo, "id": row.registro_id},
            "beneficiario": {"id": row.beneficiario_id, "nombre": row.beneficiario}
            if row.beneficiario_id is not None else None,
            "valores_anteriores": row.valores_anteriores,
            "valores_nuevos": row.valores_nuevos,
            "direccion_ip": row.direccion_ip,
            "navegador": row.navegador,
            "ruta": row.ruta,
        } for row in rows],
        "total": total,
        "pagina": page,
        "limite": page_size,
    })
    response.headers["Cache-Control"] = "no-store"
    return response
