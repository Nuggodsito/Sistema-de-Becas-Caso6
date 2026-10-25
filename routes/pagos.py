from datetime import datetime
from decimal import Decimal, InvalidOperation

from flask import Blueprint, g, jsonify

from api import (admin_can_access_student, body, error, mask_account_number,
                 parse_date, payment_json, require_admin_role, require_auth,
                 require_student)
from extensions import db
from models import (Administrador, Beca, CuentaBancariaEstudiante, Estudiante,
                    HistorialPago, Pago)

bp = Blueprint("pagos", __name__)


def _money(value):
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent < -2 or amount >= Decimal("100000000"):
            raise InvalidOperation
        return amount
    except (InvalidOperation, ValueError, TypeError):
        return None


def _record(pago, old_state, new_state, note=None):
    db.session.add(HistorialPago(
        pago=pago, estado_anterior=old_state, estado_nuevo=new_state,
        realizado_por_id=g.auth_claims.get("admin_id"), nota=note,
    ))


def _student_account(account):
    if not account:
        return None
    return {"id": account.id, "banco": account.banco, "tipo_cuenta": account.tipo_cuenta,
            "titular": account.titular, "numero_mascara": mask_account_number(account.numero_cuenta)}


@bp.get("/pagos/gestion")
@require_admin_role("senior")
def gestion():
    rows = (db.session.query(Beca).filter(Beca.estado == "activa")
            .order_by(Beca.id.desc()).all())
    scholarships = []
    for scholarship in rows:
        student = scholarship.estudiante
        if not admin_can_access_student(student):
            continue
        account = (db.session.query(CuentaBancariaEstudiante)
                   .filter_by(estudiante_id=student.id, estado="activa").first())
        scholarships.append({
            "beca": {"id": scholarship.id, "tipo_beca": scholarship.tipo_beca.nombre,
                     "estado": scholarship.estado},
            "estudiante": {"id": student.id, "nombre": student.nombre, "apellido": student.apellido,
                           "cedula": student.cedula},
            "cuenta_bancaria": _student_account(account),
        })
    payments = (db.session.query(Pago).join(Beca).order_by(Pago.fecha_pago.desc(), Pago.id.desc()).all())
    return jsonify({"becas_activas": scholarships,
                    "pagos": [payment_json(p) for p in payments if admin_can_access_student(p.beca.estudiante)]})


@bp.post("/pagos")
@require_admin_role("senior")
def crear():
    data = body()
    if not data or type(data.get("beca_id")) is not int:
        return error("beca_id es requerido y debe ser entero.", 400)
    amount = _money(data.get("monto"))
    if amount is None:
        return error("monto debe ser un numero positivo con maximo dos decimales.", 400)
    pay_date = parse_date(data.get("fecha_pago"))
    if not pay_date:
        return error("fecha_pago debe tener formato YYYY-MM-DD.", 400)
    period = data.get("periodo")
    if period is not None and (not isinstance(period, str) or len(period.strip()) > 40):
        return error("periodo debe ser texto de hasta 40 caracteres.", 400)
    scholarship = db.session.get(Beca, data["beca_id"])
    if not scholarship or scholarship.estado != "activa":
        return error("Solo se pueden registrar pagos para una beca activa.", 400)
    if not admin_can_access_student(scholarship.estudiante):
        return error("No tienes acceso a becas de otro centro o provincia.", 403)
    account = (db.session.query(CuentaBancariaEstudiante)
               .filter_by(estudiante_id=scholarship.estudiante_id, estado="activa").first())
    if not account:
        return error("El estudiante debe registrar una cuenta bancaria activa antes de programar pagos.", 409)
    p = Pago(beca_id=scholarship.id, cuenta_bancaria_id=account.id, monto=amount,
             fecha_pago=pay_date, periodo=period.strip() if period else None,
             estado="pendiente", creado_por_id=g.auth_claims["admin_id"])
    db.session.add(p)
    db.session.flush()
    _record(p, None, p.estado, "Pago simulado programado")
    db.session.commit()
    return jsonify(payment_json(p)), 201


@bp.post("/pagos/<int:payment_id>/simular")
@require_admin_role("senior")
def simular(payment_id):
    data = body()
    if not data or data.get("resultado") not in {"exitoso", "fallido"}:
        return error("resultado debe ser 'exitoso' o 'fallido'.", 400)
    p = db.session.get(Pago, payment_id)
    if not p:
        return error("Pago no encontrado.", 404)
    if not admin_can_access_student(p.beca.estudiante):
        return error("No tienes acceso a pagos de otro centro o provincia.", 403)
    if p.estado != "pendiente":
        return error("Solo se puede simular un pago pendiente.", 409)
    old = p.estado
    p.estado = "pagado_simulado" if data["resultado"] == "exitoso" else "fallido_simulado"
    p.fecha_ejecucion_simulada = datetime.now()
    p.simulado_por_id = g.auth_claims["admin_id"]
    p.referencia_simulacion = f"SIM-{p.fecha_ejecucion_simulada:%Y}-{p.id:06d}"
    _record(p, old, p.estado, "Resultado academico simulado; no hubo transferencia bancaria")
    db.session.commit()
    return jsonify(payment_json(p))


@bp.post("/pagos/<int:payment_id>/cancelar")
@require_admin_role("senior")
def cancelar(payment_id):
    p = db.session.get(Pago, payment_id)
    if not p:
        return error("Pago no encontrado.", 404)
    if not admin_can_access_student(p.beca.estudiante):
        return error("No tienes acceso a pagos de otro centro o provincia.", 403)
    if p.estado != "pendiente":
        return error("Solo se pueden cancelar pagos pendientes.", 409)
    old = p.estado
    p.estado = "cancelado"
    _record(p, old, p.estado, "Pago cancelado por un Senior")
    db.session.commit()
    return jsonify(payment_json(p))


@bp.patch("/pagos/<int:payment_id>/estado")
@require_auth
def estado(payment_id):
    return error("El estado se cambia mediante las acciones de simulacion o cancelacion disponibles para Senior.", 410)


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


@bp.get("/estudiante/pagos")
@require_student
def historial_estudiante():
    student_id = g.auth_claims.get("student_id")
    rows = (db.session.query(Pago).join(Beca).filter(Beca.estudiante_id == student_id)
            .order_by(Pago.fecha_pago.desc(), Pago.id.desc()).all())
    return jsonify([payment_json(p) for p in rows])


@bp.get("/estudiante/cuenta-bancaria")
@require_student
def obtener_cuenta_estudiante():
    student_id = g.auth_claims.get("student_id")
    account = (db.session.query(CuentaBancariaEstudiante)
               .filter_by(estudiante_id=student_id, estado="activa").first())
    return jsonify(_student_account(account))


@bp.put("/estudiante/cuenta-bancaria")
@require_student
def actualizar_cuenta_estudiante():
    data = body()
    keys = ("banco", "tipo_cuenta", "numero_cuenta", "titular")
    if not data or any(not isinstance(data.get(key), str) or not data[key].strip() for key in keys):
        return error("Indica banco, tipo de cuenta, numero de cuenta y titular.", 400)
    limits = dict(zip(keys, (100, 30, 50, 150)))
    if any(len(data[key].strip()) > limits[key] for key in keys):
        return error("Uno o mas datos de la cuenta superan el limite permitido.", 400)
    if data["tipo_cuenta"].strip() not in {"ahorro", "corriente", "otro"}:
        return error("tipo_cuenta debe ser ahorro, corriente u otro.", 400)
    student_id = g.auth_claims.get("student_id")
    old = (db.session.query(CuentaBancariaEstudiante)
           .filter_by(estudiante_id=student_id, estado="activa").first())
    if old and all(getattr(old, key) == data[key].strip() for key in keys):
        return jsonify(_student_account(old))
    if old:
        old.estado = "inactiva"
        old.fecha_actualizacion = datetime.now()
    account = CuentaBancariaEstudiante(
        estudiante_id=student_id,
        banco=data["banco"].strip(), tipo_cuenta=data["tipo_cuenta"].strip(),
        numero_cuenta=data["numero_cuenta"].strip(), titular=data["titular"].strip(), estado="activa",
    )
    db.session.add(account)
    db.session.commit()
    return jsonify(_student_account(account)), 201
