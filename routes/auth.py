from flask import Blueprint, current_app, jsonify
from werkzeug.security import check_password_hash

from api import body, error, issue_token
from extensions import db
from models import Administrador

bp = Blueprint("auth", __name__, url_prefix="/auth")


@bp.post("/login")
def login():
    data = body()
    if not data or not isinstance(data.get("usuario"), str) or not isinstance(data.get("contrasena"), str):
        return error("Se requieren usuario y contrasena como texto.", 400)
    admin = db.session.query(Administrador).filter_by(usuario=data["usuario"].strip()).first()
    if not admin or not check_password_hash(admin.contrasena_hash, data["contrasena"]):
        return error("Credenciales inválidas.", 401)
    return jsonify(token=issue_token(admin), token_type="Bearer", expires_in=current_app.config["TOKEN_TTL_SECONDS"],
                   administrador={"id": admin.id, "usuario": admin.usuario, "nombre_completo": admin.nombre_completo}), 200
