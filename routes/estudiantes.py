from flask import Blueprint, jsonify
from sqlalchemy.exc import IntegrityError

from api import body, error, require_auth, student_json
from extensions import db
from models import Estudiante, Universidad

bp = Blueprint("estudiantes", __name__)


@bp.post("/estudiantes")
@require_auth
def crear():
    data = body()
    if not data:
        return error("El cuerpo debe ser un objeto JSON.", 400)
    for field, limit in (("cedula", 20), ("nombre", 100), ("apellido", 100)):
        if not isinstance(data.get(field), str) or not data[field].strip() or len(data[field].strip()) > limit:
            return error(f"{field} es requerido y debe ser texto de máximo {limit} caracteres.", 400)
    for field, limit in (("correo", 150), ("telefono", 20)):
        if data.get(field) is not None and (not isinstance(data[field], str) or len(data[field]) > limit):
            return error(f"{field} debe ser texto de máximo {limit} caracteres.", 400)
    uid = data.get("universidad_id")
    if uid is not None and (type(uid) is not int or not db.session.get(Universidad, uid)):
        return error("universidad_id debe corresponder a una universidad existente.", 400)
    cedula = data["cedula"].strip()
    if db.session.query(Estudiante.id).filter_by(cedula=cedula).first():
        return error("Ya existe un estudiante con esa cédula.", 409)
    student = Estudiante(cedula=cedula, nombre=data["nombre"].strip(), apellido=data["apellido"].strip(),
                         universidad_id=uid, correo=data.get("correo"), telefono=data.get("telefono"))
    try:
        db.session.add(student)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error("No se pudo registrar el estudiante; verifica que la cédula no esté duplicada.", 409)
    return jsonify(student_json(student)), 201


@bp.get("/estudiantes")
@require_auth
def listar():
    rows = db.session.query(Estudiante).order_by(Estudiante.id).all()
    return jsonify([student_json(s) for s in rows])


@bp.get("/estudiantes/<int:student_id>")
@require_auth
def detalle(student_id):
    s = db.session.get(Estudiante, student_id)
    return (jsonify(student_json(s)), 200) if s else error("Estudiante no encontrado.", 404)


@bp.get("/universidades")
@require_auth
def universidades():
    return jsonify([{"id": u.id, "nombre": u.nombre, "tipo": u.tipo, "nivel": u.nivel} for u in db.session.query(Universidad).order_by(Universidad.nombre).all()])