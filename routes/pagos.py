from decimal import Decimal, InvalidOperation

from flask import Blueprint, jsonify

from api import admin_can_access_student, body, error, parse_date, payment_json, require_auth
from extensions import db
from models import Beca, Estudiante, Pago

bp = Blueprint("pagos", __name__)


@bp.post("/pagos")
@require_auth
def crear():
    data = body()
    if not data or type(data.get("beca_id")) is not int:
        return error("beca_id es requerido y debe ser entero.", 400)
    try:
        amount = Decimal(str(data.get("monto")))
        if not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent < -2 or amount >= Decimal("100000000"):
            raise InvalidOperation
    except (InvalidOperation, ValueError, TypeError):
        return error("monto debe ser un número positivo con máximo dos decimales.", 400)
    paid = parse_date(data.get("fecha_pago"))
    if not paid:
        return error("fecha_pago debe tener formato YYYY-MM-DD.", 400)
    scholarship = db.session.get(Beca, data["beca_id"])
    if not scholarship:
        return error("La beca indicada no existe.", 400)
    if not admin_can_access_student(scholarship.estudiante):
        return error("No tienes acceso a becas de otro centro o provincia.", 403)
    p = Pago(beca_id=data["beca_id"], monto=amount, fecha_pago=paid)
    db.session.add(p)
    db.session.commit()
    return jsonify(payment_json(p)), 201


@bp.patch("/pagos/<int:payment_id>/estado")
@require_auth
def estado(payment_id):
    data = body()
    if not data or data.get("estado") not in ("pendiente", "pagado"):
        return error("estado debe ser 'pendiente' o 'pagado'.", 400)
    p = db.session.get(Pago, payment_id)
    if not p:
        return error("Pago no encontrado.", 404)
    if not admin_can_access_student(p.beca.estudiante):
        return error("No tienes acceso a pagos de otro centro o provincia.", 403)
    p.estado = data["estado"]
    db.session.commit()
    return jsonify(payment_json(p))


@bp.get("/estudiantes/<int:student_id>/pagos")
@require_auth
def historial(student_id):
    student = db.session.get(Estudiante, student_id)
    if not student:
        return error("Estudiante no encontrado.", 404)
    if not admin_can_access_student(student):
        return error("No tienes acceso a pagos de otro centro o provincia.", 403)
    rows = (db.session.query(Pago).join(Beca).filter(Beca.estudiante_id == student_id)
            .order_by(Pago.fecha_pago.desc(), Pago.id.desc()).all())
    return jsonify([payment_json(p) for p in rows])
