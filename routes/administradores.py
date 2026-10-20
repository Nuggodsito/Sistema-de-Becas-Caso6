import re

from flask import Blueprint, jsonify
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from api import body, error, require_admin_role
from extensions import db
from models import Administrador, CentroAtencion

bp = Blueprint("administradores", __name__)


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
    rows = db.session.query(Administrador).order_by(Administrador.nombre_completo, Administrador.usuario).all()
    return jsonify([{
        "id": row.id, "usuario": row.usuario, "correo": row.correo,
        "nombre_completo": row.nombre_completo, "rol": row.rol,
        "alcance": row.alcance, "centro_atencion_id": row.centro_atencion_id,
        "centro_atencion": row.centro_atencion.nombre if row.centro_atencion else None,
    } for row in rows])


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
