import re
from datetime import date

from flask import Blueprint, g, jsonify
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from api import body, error, require_admin_role, require_auth
from extensions import db
from models import Administrador, AusenciaAdministrador, CentroAtencion, SolicitudBeca
from review_workflow import admin_availability, bogota_now, is_on_vacation, process_due_absences, reassign_open_work

bp = Blueprint("administradores", __name__)


def senior_office_admin(admin_id):
    """Un Senior administra a cualquier cuenta: la oficina ya no limita la gestión."""
    admin = db.session.get(Administrador, admin_id)
    if not admin:
        return None, error("Administrador no encontrado.", 404)
    return admin, None


@bp.get("/centros-atencion")
def listar_centros_atencion():
    rows = (db.session.query(CentroAtencion).filter_by(activo=True)
            .order_by(CentroAtencion.provincia, CentroAtencion.nombre).all())
    return jsonify([{
        "id": row.id, "codigo": row.codigo, "nombre": row.nombre,
        "provincia": row.provincia, "tipo": row.tipo,
    } for row in rows])


@bp.get("/administradores")
@require_admin_role("senior")
def listar_administradores():
    rows = (db.session.query(Administrador)
            .order_by(Administrador.nombre_completo, Administrador.usuario).all())
    workload = dict(db.session.query(SolicitudBeca.junior_asignado_id, func.count(SolicitudBeca.id))
                    .filter(SolicitudBeca.estado == "en_revision")
                    .group_by(SolicitudBeca.junior_asignado_id).all())
    senior_workload = dict(db.session.query(SolicitudBeca.senior_asignado_id, func.count(SolicitudBeca.id))
                           .filter(SolicitudBeca.estado == "pendiente_aprobacion")
                           .group_by(SolicitudBeca.senior_asignado_id).all())
    return jsonify([{
        "id": row.id, "usuario": row.usuario, "correo": row.correo,
        "nombre_completo": row.nombre_completo, "rol": row.rol,
        "alcance": row.alcance, "centro_atencion_id": row.centro_atencion_id,
        "centro_atencion": row.centro_atencion.nombre if row.centro_atencion else None,
        "misma_oficina": True,
        "activo": row.activo,
        "en_vacaciones": is_on_vacation(row.id),
        "carga_abierta": (workload if row.rol == "junior" else senior_workload).get(row.id, 0),
    } for row in rows])


@bp.get("/administradores/mi-disponibilidad")
@require_auth
def mi_disponibilidad():
    admin = db.session.get(Administrador, g.auth_claims["admin_id"])
    return jsonify(admin_availability(admin))


@bp.get("/administradores/ausencias")
@require_admin_role("senior")
def listar_ausencias():
    rows = (db.session.query(AusenciaAdministrador)
            .order_by(AusenciaAdministrador.fecha_inicio.desc(), AusenciaAdministrador.id.desc()).all())
    return jsonify([{
        "id": row.id,
        "administrador_id": row.administrador_id,
        "administrador": row.administrador.nombre_completo or row.administrador.usuario,
        "rol": row.administrador.rol,
        "fecha_inicio": row.fecha_inicio.isoformat(),
        "fecha_fin": row.fecha_fin.isoformat(),
        "estado": row.estado,
        "motivo": row.motivo,
        "procesada": row.procesada_inicio_at is not None,
    } for row in rows])


@bp.post("/administradores/<int:admin_id>/vacaciones")
@require_admin_role("senior")
def programar_vacaciones(admin_id):
    admin, scope_error = senior_office_admin(admin_id)
    if scope_error:
        return scope_error
    if not admin.activo:
        return error("No se pueden programar vacaciones para una cuenta inactiva.", 409)

    data = body()
    if not data:
        return error("Indique fecha_inicio y fecha_fin.", 400)
    try:
        start = date.fromisoformat(data.get("fecha_inicio", ""))
        end = date.fromisoformat(data.get("fecha_fin", ""))
    except (TypeError, ValueError):
        return error("Use fechas válidas en formato AAAA-MM-DD.", 400)
    today = bogota_now().date()
    if start < today or end < start:
        return error("La fecha inicial no puede estar en el pasado y la fecha final debe ser igual o posterior.", 400)
    reason = data.get("motivo")
    if reason is not None and (not isinstance(reason, str) or len(reason.strip()) > 500):
        return error("El motivo debe ser texto de hasta 500 caracteres.", 400)
    overlap = db.session.query(AusenciaAdministrador.id).filter(
        AusenciaAdministrador.administrador_id == admin.id,
        AusenciaAdministrador.estado == "programada",
        AusenciaAdministrador.fecha_inicio <= end,
        AusenciaAdministrador.fecha_fin >= start,
    ).first()
    if overlap:
        return error("El revisor ya tiene una ausencia programada que coincide con esas fechas.", 409)

    absence = AusenciaAdministrador(
        administrador_id=admin.id,
        fecha_inicio=start,
        fecha_fin=end,
        motivo=reason.strip() if isinstance(reason, str) and reason.strip() else None,
        creado_por_id=g.auth_claims["admin_id"],
    )
    db.session.add(absence)
    db.session.flush()
    if start <= today <= end:
        process_due_absences()
    else:
        db.session.commit()
    return jsonify({
        "mensaje": "Vacaciones programadas. Las solicitudes abiertas se reasignan automáticamente al comenzar.",
        "ausencia": {
            "id": absence.id,
            "administrador_id": absence.administrador_id,
            "fecha_inicio": absence.fecha_inicio.isoformat(),
            "fecha_fin": absence.fecha_fin.isoformat(),
            "estado": absence.estado,
            "procesada": absence.procesada_inicio_at is not None,
        },
    }), 201


@bp.patch("/administradores/<int:admin_id>/activo")
@require_admin_role("senior")
def actualizar_estado_cuenta(admin_id):
    data = body()
    if not data or type(data.get("activo")) is not bool:
        return error("Indique activo como valor booleano.", 400)
    admin, scope_error = senior_office_admin(admin_id)
    if scope_error:
        return scope_error
    if admin.id == g.auth_claims["admin_id"] and not data["activo"]:
        return error("No puedes inactivar tu propia cuenta.", 409)
    if admin.activo and not data["activo"] and admin.rol == "senior":
        other_active_senior = db.session.query(Administrador.id).filter(
            Administrador.rol == "senior",
            Administrador.activo.is_(True),
            Administrador.id != admin.id,
        ).first()
        if not other_active_senior:
            return error("Debe permanecer al menos un administrador Senior activo.", 409)
    admin.activo = data["activo"]
    if not admin.activo:
        reassign_open_work(admin.id, g.auth_claims["admin_id"], "Cuenta inactivada por un Senior")
    db.session.commit()
    return jsonify({
        "mensaje": "Cuenta activada correctamente." if admin.activo else "Cuenta inactivada; se reasignó su trabajo abierto.",
        "administrador": {"id": admin.id, "activo": admin.activo},
    })


@bp.patch("/administradores/ausencias/<int:absence_id>/cancelar")
@require_admin_role("senior")
def cancelar_vacaciones(absence_id):
    absence = db.session.get(AusenciaAdministrador, absence_id)
    if not absence:
        return error("Ausencia no encontrada.", 404)
    _, scope_error = senior_office_admin(absence.administrador_id)
    if scope_error:
        return scope_error
    if absence.estado == "cancelada":
        return error("La ausencia ya estaba cancelada.", 409)
    absence.estado = "cancelada"
    absence.fecha_cancelacion = bogota_now()
    absence.cancelado_por_id = g.auth_claims["admin_id"]
    db.session.commit()
    return jsonify({"mensaje": "Vacaciones canceladas. El revisor vuelve a ser elegible para nuevas asignaciones."})


@bp.post("/administradores")
@require_admin_role("senior")
def crear_administrador():
    data = body()
    required = ("usuario", "correo", "nombre_completo", "contrasena", "rol", "alcance")
    if not data or any(not isinstance(data.get(key), str) or not data[key].strip() for key in required):
        return error("Complete usuario, correo, nombre, contraseña, rol y alcance.", 400)

    usuario = data["usuario"].strip()
    correo = data["correo"].strip().lower()
    nombre = data["nombre_completo"].strip()
    password = data["contrasena"]
    role = data["rol"].strip().lower()
    extent = data["alcance"].strip().lower()
    center_id = data.get("centro_atencion_id")

    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,50}", usuario):
        return error("El usuario debe tener entre 3 y 50 caracteres: letras, números, punto, guion o guion bajo.", 400)
    if len(correo) > 150 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", correo):
        return error("Ingrese un correo válido.", 400)
    if not nombre or len(nombre) > 150:
        return error("El nombre completo es obligatorio y admite hasta 150 caracteres.", 400)
    if len(password) < 12:
        return error("La contraseña administrativa debe tener al menos 12 caracteres.", 400)
    if role not in {"junior", "senior"}:
        return error("El rol debe ser junior o senior.", 400)
    if extent not in {"centro", "provincia"}:
        return error("El alcance debe ser centro o provincia.", 400)
    if type(center_id) is not int:
        return error("Seleccione el centro de atención del administrador.", 400)
    center = db.session.get(CentroAtencion, center_id)
    if not center or not center.activo:
        return error("El centro de atención seleccionado no existe o está inactivo.", 400)

    admin = Administrador(
        usuario=usuario,
        correo=correo,
        nombre_completo=nombre,
        contrasena_hash=generate_password_hash(password),
        rol=role,
        centro_atencion_id=center.id,
        alcance=extent,
    )
    db.session.add(admin)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error("Ya existe una cuenta administrativa con ese usuario o correo.", 409)

    return jsonify({
        "mensaje": "Administrador creado correctamente.",
        "administrador": {
            "id": admin.id, "usuario": admin.usuario, "correo": admin.correo,
            "nombre_completo": admin.nombre_completo, "rol": admin.rol,
            "alcance": admin.alcance, "centro_atencion_id": admin.centro_atencion_id,
            "centro_atencion": center.nombre,
        },
    }), 201


@bp.get("/administradores/respaldo")
@require_admin_role("senior")
def descargar_respaldo():
    """HU-49: el Senior descarga un respaldo con fecha de toda la base (.sql)."""
    from flask import Response, request

    from models import RegistroAuditoria
    from respaldo import generar_respaldo

    nombre, contenido, filas = generar_respaldo()
    admin = db.session.get(Administrador, g.auth_claims["admin_id"])
    db.session.add(RegistroAuditoria(
        administrador_id=admin.id, administrador_usuario=admin.usuario,
        administrador_nombre=admin.nombre_completo, administrador_rol=admin.rol,
        centro_atencion_id=admin.centro_atencion_id or 0, accion="exportacion",
        modulo="Respaldo", registro_tipo="Respaldo de base de datos", registro_id=nombre[:100],
        valores_nuevos={"tablas": len(filas), "filas": sum(filas.values())},
        direccion_ip=request.remote_addr, navegador=request.user_agent.string[:500],
        ruta=request.path[:300], metodo_http=request.method[:10],
    ))
    db.session.commit()
    return Response(contenido, mimetype="application/sql", headers={
        "Content-Disposition": f'attachment; filename="{nombre}"',
        "Cache-Control": "no-store",
    })
