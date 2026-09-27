from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, jsonify
from sqlalchemy.exc import IntegrityError

from api import body, error, parse_date, require_auth, student_json
from extensions import db
from models import Estudiante, Universidad

bp = Blueprint("estudiantes", __name__)

TEXT_LIMITS = {
    "sexo": 20, "tipo_identificacion": 30, "nacionalidad": 60, "pais_origen": 60,
    "representante_nombre": 150, "representante_cedula": 20,
    "representante_parentesco": 60, "representante_telefono": 20,
    "centro_educativo": 200, "tipo_centro": 20, "nivel_educativo": 30,
    "programa_solicitado": 40, "carrera": 150, "tipo_carrera": 30,
    "detalle_discapacidad": 500, "banco": 100, "tipo_cuenta_bancaria": 30,
    "numero_cuenta": 50, "titular_cuenta": 150,
}
ALLOWED_VALUES = {
    "sexo": {"femenino", "masculino", "otro", "no_indica"},
    "tipo_identificacion": {"cedula_juvenil", "certificado_nacimiento", "cedula", "pasaporte"},
    "tipo_centro": {"publica", "privada"},
    "nivel_educativo": {"primaria", "premedia", "media", "tecnico", "licenciatura", "maestria", "doctorado"},
    "programa_solicitado": {"concurso_general", "pase_u", "socioeconomico", "discapacidad", "otro"},
    "tipo_carrera": {"primer_ingreso", "continuacion"},
    "tipo_cuenta_bancaria": {"ahorro", "corriente", "tarjeta", "otro"},
}
INTEGER_FIELDS = {"anios_residencia": (0, 120), "personas_hogar": (1, 50)}
DECIMAL_FIELDS = {
    "promedio_academico": Decimal("5"),
    "indice_academico": Decimal("3"),
    "ingreso_familiar": Decimal("999999999.99"),
}


def validate_student_payload(data, exclude_student_id=None):
    if not isinstance(data, dict) or not data:
        return None, error("El cuerpo debe ser un objeto JSON.", 400)

    for field, limit in (("cedula", 20), ("nombre", 100), ("apellido", 100)):
        value = data.get(field)
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
            return None, error(f"{field} es requerido y debe ser texto de máximo {limit} caracteres.", 400)

    for field, limit in (("correo", 150), ("telefono", 20)):
        value = data.get(field)
        if value is not None and (not isinstance(value, str) or len(value) > limit):
            return None, error(f"{field} debe ser texto de máximo {limit} caracteres.", 400)

    optional_text = {}
    for field, limit in TEXT_LIMITS.items():
        value = data.get(field)
        if value is not None and (not isinstance(value, str) or len(value.strip()) > limit):
            return None, error(f"{field} debe ser texto de máximo {limit} caracteres.", 400)
        optional_text[field] = value.strip() or None if isinstance(value, str) else None

    for field, choices in ALLOWED_VALUES.items():
        value = optional_text[field]
        if value is not None and value not in choices:
            return None, error(f"{field} no tiene un valor permitido.", 400)

    booleans = {}
    for field in ("es_extranjero", "tiene_discapacidad"):
        value = data.get(field, False)
        if type(value) is not bool:
            return None, error(f"{field} debe ser verdadero o falso.", 400)
        booleans[field] = value

    date_of_birth = None
    if data.get("fecha_nacimiento") not in (None, ""):
        date_of_birth = parse_date(data.get("fecha_nacimiento"))
        if date_of_birth is None or date_of_birth > date.today():
            return None, error("fecha_nacimiento debe ser una fecha válida que no esté en el futuro.", 400)

    integers = {}
    for field, (minimum, maximum) in INTEGER_FIELDS.items():
        value = data.get(field)
        if value in (None, ""):
            integers[field] = None
        elif type(value) is not int or not minimum <= value <= maximum:
            return None, error(f"{field} debe ser un entero entre {minimum} y {maximum}.", 400)
        else:
            integers[field] = value

    decimals = {}
    for field, maximum in DECIMAL_FIELDS.items():
        value = data.get(field)
        if value in (None, ""):
            decimals[field] = None
            continue
        try:
            number = Decimal(str(value))
            if not number.is_finite() or number < 0 or number > maximum or number.as_tuple().exponent < -2:
                raise InvalidOperation
        except (InvalidOperation, ValueError, TypeError):
            return None, error(f"{field} debe ser un número válido con máximo dos decimales.", 400)
        decimals[field] = number

    level = optional_text["nivel_educativo"]
    if level in {"primaria", "premedia", "media", "tecnico"} and decimals["promedio_academico"] is None:
        return None, error("promedio_academico es requerido para el nivel educativo seleccionado.", 400)
    if level in {"licenciatura", "maestria", "doctorado"} and decimals["indice_academico"] is None:
        return None, error("indice_academico es requerido para el nivel educativo seleccionado.", 400)
    if booleans["es_extranjero"] and integers["anios_residencia"] is None:
        return None, error("anios_residencia es requerido para estudiantes extranjeros.", 400)
    if booleans["es_extranjero"] and not optional_text["pais_origen"]:
        return None, error("pais_origen es requerido para estudiantes extranjeros.", 400)

    if date_of_birth is not None:
        today = date.today()
        age = today.year - date_of_birth.year - ((today.month, today.day) < (date_of_birth.month, date_of_birth.day))
        if age < 18 and not all(optional_text[field] for field in (
            "representante_nombre", "representante_cedula", "representante_parentesco", "representante_telefono"
        )):
            return None, error("Para estudiantes menores de edad se requieren los datos del representante legal.", 400)

    university_id = data.get("universidad_id")
    if university_id in (None, ""):
        university_id = None
    elif type(university_id) is not int or not db.session.get(Universidad, university_id):
        return None, error("universidad_id debe corresponder a un centro educativo existente.", 400)

    cedula = data["cedula"].strip()
    duplicate_query = db.session.query(Estudiante.id).filter_by(cedula=cedula)
    if exclude_student_id is not None:
        duplicate_query = duplicate_query.filter(Estudiante.id != exclude_student_id)
    if duplicate_query.first():
        return None, error("Ya existe un estudiante con esa cédula.", 409)

    values = {
        "cedula": cedula,
        "nombre": data["nombre"].strip(),
        "apellido": data["apellido"].strip(),
        "correo": data.get("correo").strip() or None if isinstance(data.get("correo"), str) else None,
        "telefono": data.get("telefono").strip() or None if isinstance(data.get("telefono"), str) else None,
        "universidad_id": university_id,
        "fecha_nacimiento": date_of_birth,
        **optional_text,
        **booleans,
        **integers,
        **decimals,
    }
    return values, None


@bp.post("/estudiantes")
@require_auth
def crear():
    values, validation_error = validate_student_payload(body())
    if validation_error:
        return validation_error
    student = Estudiante(**values)
    try:
        db.session.add(student)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error("No se pudo registrar el estudiante; verifica que la cédula no esté duplicada.", 409)
    return jsonify(student_json(student)), 201


@bp.put("/estudiantes/<int:student_id>")
@require_auth
def actualizar(student_id):
    student = db.session.get(Estudiante, student_id)
    if not student:
        return error("Estudiante no encontrado.", 404)
    values, validation_error = validate_student_payload(body(), exclude_student_id=student_id)
    if validation_error:
        return validation_error
    for field, value in values.items():
        setattr(student, field, value)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error("No se pudo actualizar el estudiante; verifica que la cédula no esté duplicada.", 409)
    return jsonify(student_json(student, include_profile=True))


@bp.get("/estudiantes")
@require_auth
def listar():
    rows = db.session.query(Estudiante).order_by(Estudiante.id).all()
    return jsonify([student_json(s) for s in rows])


@bp.get("/estudiantes/<int:student_id>")
@require_auth
def detalle(student_id):
    student = db.session.get(Estudiante, student_id)
    return (jsonify(student_json(student, include_profile=True)), 200) if student else error("Estudiante no encontrado.", 404)


@bp.get("/universidades")
@require_auth
def universidades():
    return jsonify([{"id": u.id, "nombre": u.nombre, "tipo": u.tipo}
                    for u in db.session.query(Universidad).order_by(Universidad.nombre).all()])
