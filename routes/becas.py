from flask import Blueprint, jsonify
from sqlalchemy.exc import IntegrityError

from api import admin_can_access_student, body, error, parse_date, require_admin_role, require_auth, scholarship_json
from extensions import db
from models import Beca, Estudiante, TipoBeca

bp = Blueprint("becas", __name__)


@bp.get("/tipos-beca")
@require_auth
def tipos():
    return jsonify([{"id": t.id, "nombre": t.nombre} for t in db.session.query(TipoBeca).order_by(TipoBeca.nombre).all()])


@bp.post("/becas")
@require_admin_role("senior")
def crear():
    data = body()
    if not data or type(data.get("estudiante_id")) is not int or type(data.get("tipo_beca_id")) is not int:
        return error("Se requieren estudiante_id y tipo_beca_id enteros.", 400)
    awarded = parse_date(data.get("fecha_otorgamiento"))
    if not awarded:
        return error("fecha_otorgamiento debe tener formato YYYY-MM-DD.", 400)
    student = db.session.get(Estudiante, data["estudiante_id"])
    if not student:
        return error("Estudiante no encontrado.", 404)
    if not admin_can_access_student(student):
        return error("No tienes acceso a estudiantes de otro centro o provincia.", 403)
    if not db.session.get(TipoBeca, data["tipo_beca_id"]):
        return error("Tipo de beca no encontrado.", 400)
    b = Beca(estudiante_id=data["estudiante_id"], tipo_beca_id=data["tipo_beca_id"], fecha_otorgamiento=awarded)
    db.session.add(b)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error("El estudiante ya tiene una beca activa o los datos entran en conflicto.", 409)
    return jsonify(scholarship_json(b)), 201


@bp.patch("/becas/<int:beca_id>/estado")
@require_admin_role("senior")
def estado(beca_id):
    data = body()
    if not data or data.get("estado") not in ("activa", "inactiva"):
        return error("estado debe ser 'activa' o 'inactiva'.", 400)
    b = db.session.get(Beca, beca_id)
    if not b:
        return error("Beca no encontrada.", 404)
    if not admin_can_access_student(b.estudiante):
        return error("No tienes acceso a becas de otro centro o provincia.", 403)
    b.estado = data["estado"]
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error("El estudiante ya tiene otra beca activa.", 409)
    return jsonify(scholarship_json(b))


@bp.get("/estudiantes/<int:student_id>/becas")
@require_auth
def listar_estudiante(student_id):
    student = db.session.get(Estudiante, student_id)
    if not student:
        return error("Estudiante no encontrado.", 404)
    if not admin_can_access_student(student):
        return error("No tienes acceso a becas de otro centro o provincia.", 403)
    return jsonify([scholarship_json(b) for b in db.session.query(Beca).filter_by(estudiante_id=student_id).order_by(Beca.id).all()])
