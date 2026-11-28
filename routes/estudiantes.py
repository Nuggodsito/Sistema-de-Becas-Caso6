from datetime import date
from decimal import Decimal, InvalidOperation
import re

from flask import Blueprint, jsonify
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from api import admin_can_access_student, admin_can_assign_center, body, error, parse_date, require_auth, student_json
from identificacion import MENSAJE_CEDULA, cedula_canonica, cedula_valida
from bank_accounts import sync_legacy_account
from politica import anios_residencia_minimos
from duplicados import detectar_y_avisar
from extensions import db
from models import CentroAtencion, Estudiante, Universidad

bp = Blueprint("estudiantes", __name__)

TEXT_LIMITS = {
    "sexo": 20, "tipo_identificacion": 30, "nacionalidad": 60, "pais_origen": 60,
    "provincia": 30,
    "representante_nombre": 150, "representante_cedula": 20,
    "representante_parentesco": 60, "representante_telefono": 20,
    "centro_educativo": 200, "tipo_centro": 20, "nivel_educativo": 30,
    "programa_solicitado": 40, "carrera": 150, "tipo_carrera": 30,
    "detalle_discapacidad": 500, "banco": 100, "tipo_cuenta_bancaria": 30,
    "numero_cuenta": 50, "titular_cuenta": 150,
}
ALLOWED_VALUES = {
    "sexo": {"femenino", "masculino", "otro", "no_indica"},
    "provincia": {
        "bocas_del_toro", "cocle", "colon", "chiriqui", "darien", "herrera",
        "los_santos", "panama", "panama_oeste", "veraguas",
        "guna_yala", "embera_wounaan", "ngabe_bugle",
    },
    "tipo_identificacion": {"cedula_juvenil", "certificado_nacimiento", "cedula", "pasaporte"},
    "nacionalidad": {"panamena", "extranjera"},
    "tipo_centro": {"publica", "privada"},
    "nivel_educativo": {"primaria", "premedia", "media", "tecnico", "licenciatura", "maestria", "doctorado"},
    "programa_solicitado": {
        "concurso_general", "pase_u", "socioeconomico", "discapacidad", "otro",
        "concurso_primaria", "concurso_premedia_media", "concurso_primer_ingreso",
        "concurso_continuacion", "concurso_postgrado", "puesto_distinguido", "exoneracion",
        "deporte", "bellas_artes", "cultura", "vulnerabilidad", "corregimiento",
        "trabajo_infantil", "internacional", "servidores_publicos",
    },
    "tipo_carrera": {"primer_ingreso", "continuacion"},
    "tipo_cuenta_bancaria": {"ahorro", "corriente", "tarjeta", "otro"},
}
INTEGER_FIELDS = {"anios_residencia": (0, 120), "personas_hogar": (1, 50)}
DECIMAL_FIELDS = {
    "promedio_academico": Decimal("5"),
    "indice_academico": Decimal("3"),
    "ingreso_familiar": Decimal("999999999.99"),
}
PANAMA_ID_TYPES = {"cedula", "cedula_juvenil"}
SOCIOECONOMIC_PROGRAMS = {"socioeconomico", "vulnerabilidad", "corregimiento", "trabajo_infantil"}


def valid_panama_id(value):
    return cedula_valida(value)


def valid_person_name(value):
    return bool(re.fullmatch(r"[^\W\d_]+(?:[ '\u2019.-][^\W\d_]+)*", value, re.UNICODE))


def validate_student_payload(data, exclude_student_id=None, require_complete=True):
    if not isinstance(data, dict) or not data:
        return None, error("El cuerpo debe ser un objeto JSON.", 400)

    for field, limit in (("cedula", 20), ("nombre", 100), ("apellido", 100)):
        value = data.get(field)
        if (require_complete and (not isinstance(value, str) or not value.strip())
                or value is not None and (not isinstance(value, str) or not value.strip()
                                          or len(value.strip()) > limit)):
            return None, error(f"{field} es requerido y debe ser texto de máximo {limit} caracteres.", 400)

    required_fields = (
        "correo", "telefono", "provincia", "fecha_nacimiento", "sexo", "tipo_identificacion", "nacionalidad",
        "nivel_educativo", "programa_solicitado", "centro_educativo", "tipo_centro",
    )
    if any(data.get(field) is not None and not isinstance(data.get(field), str)
           for field in required_fields):
        return None, error("Los campos de identidad y datos académicos deben ser texto.", 400)
    if require_complete and any(not isinstance(data.get(field), str) or not data[field].strip()
                                for field in required_fields):
        return None, error("Complete todos los campos obligatorios de identidad y datos académicos.", 400)

    center_id = data.get("centro_atencion_id")
    if center_id in (None, ""):
        center_id = None
    elif type(center_id) is not int:
        return None, error("centro_atencion_id debe ser un centro de atención válido.", 400)
    center = db.session.get(CentroAtencion, center_id) if center_id is not None else None
    if center_id is not None and (not center or not center.activo):
        return None, error("El centro de atención no existe o está inactivo.", 400)
    if require_complete and center is None:
        return None, error("Seleccione el centro de atención que le corresponde al estudiante.", 400)
    for field in ("nombre", "apellido"):
        if data.get(field) and not valid_person_name(data[field].strip()):
            return None, error(f"{field} solo puede contener letras, espacios, apóstrofes y guiones.", 400)

    identification_type = data.get("tipo_identificacion")
    identification_type = identification_type.strip() if isinstance(identification_type, str) else ""
    identification = data.get("cedula") or ""
    identification = identification.strip() if isinstance(identification, str) else identification
    if identification_type in PANAMA_ID_TYPES and identification:
        if not valid_panama_id(identification):
            return None, error(MENSAJE_CEDULA, 400)
        identification = cedula_canonica(identification)
    elif identification_type and identification and (
        len(identification) > 20 or not re.fullmatch(r"[^\W_]+(?:[./-][^\W_]+)*", identification, re.UNICODE)
    ):
        return None, error("El número de pasaporte o certificado debe tener entre 3 y 20 letras, números o separadores válidos.", 400)

    correo = data.get("correo", "")
    correo = correo.strip().lower() if isinstance(correo, str) else correo
    if correo and (len(correo) > 150 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", correo)):
        return None, error("Ingrese un correo electrónico válido.", 400)
    telefono_input = data.get("telefono", "")
    telefono_input = telefono_input.strip() if isinstance(telefono_input, str) else telefono_input
    if telefono_input and not re.fullmatch(r"(?:\d{8}|\d{4}[- ]\d{4})", telefono_input):
        return None, error("El teléfono debe tener exactamente 8 dígitos.", 400)
    telefono = re.sub(r"[-\s]", "", telefono_input) if telefono_input else telefono_input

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

    bank_fields = ("banco", "tipo_cuenta_bancaria", "numero_cuenta", "titular_cuenta")
    if any(optional_text[field] for field in bank_fields) and not all(optional_text[field] for field in bank_fields):
        return None, error("Indica todos los datos de la cuenta bancaria o deja todos vacios.", 400)

    if require_complete and "tiene_discapacidad" not in data:
        return None, error("Indique si el estudiante tiene una discapacidad.", 400)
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
    program = optional_text["programa_solicitado"]
    allowed_levels = {
        "concurso_primaria": {"primaria"},
        "concurso_premedia_media": {"premedia", "media"},
        "concurso_primer_ingreso": {"licenciatura"},
        "concurso_continuacion": {"licenciatura"},
        "concurso_postgrado": {"maestria", "doctorado"},
        "pase_u": {"primaria", "premedia", "media"},
    }.get(program)
    if allowed_levels and level is not None and level not in allowed_levels:
        return None, error("El nivel educativo no corresponde al programa de beca seleccionado.", 400)
    if (program == "exoneracion" and optional_text["tipo_centro"] is not None
            and optional_text["tipo_centro"] != "privada"):
        return None, error("El programa de exoneración corresponde a centros educativos privados.", 400)
    if require_complete and level == "licenciatura" and not all(optional_text[field] for field in ("carrera", "tipo_carrera")):
        return None, error("Para licenciatura indique la carrera y si es de primer ingreso o continuación.", 400)
    if require_complete and booleans["tiene_discapacidad"] and not optional_text["detalle_discapacidad"]:
        return None, error("Describa la discapacidad indicada.", 400)
    if require_complete and program == "discapacidad" and not booleans["tiene_discapacidad"]:
        return None, error("El programa de discapacidad requiere indicar que el estudiante tiene una discapacidad.", 400)
    if require_complete and program in SOCIOECONOMIC_PROGRAMS and (
        data.get("ingreso_familiar") in (None, "") or data.get("personas_hogar") in (None, "")
    ):
        return None, error("Para este programa indique el ingreso familiar y la cantidad de personas del hogar.", 400)
    if require_complete and level in {"primaria", "premedia", "media", "tecnico"} and decimals["promedio_academico"] is None:
        return None, error("promedio_academico es requerido para el nivel educativo seleccionado.", 400)
    if require_complete and level in {"licenciatura", "maestria", "doctorado"} and decimals["indice_academico"] is None:
        return None, error("indice_academico es requerido para el nivel educativo seleccionado.", 400)
    if (require_complete and booleans["es_extranjero"]
            != (optional_text["nacionalidad"] == "extranjera")):
        return None, error("La nacionalidad y el estatus de estudiante extranjero deben coincidir.", 400)
    if require_complete and booleans["es_extranjero"] and integers["anios_residencia"] is None:
        return None, error("anios_residencia es requerido para estudiantes extranjeros.", 400)
    if require_complete and booleans["es_extranjero"] and integers["anios_residencia"] < anios_residencia_minimos():
        return None, error(f"La política vigente exige al menos {anios_residencia_minimos()} años de residencia "
                           "para estudiantes extranjeros.", 400)
    if require_complete and booleans["es_extranjero"] and not optional_text["pais_origen"]:
        return None, error("pais_origen es requerido para estudiantes extranjeros.", 400)

    if require_complete and date_of_birth is not None:
        today = date.today()
        age = today.year - date_of_birth.year - ((today.month, today.day) < (date_of_birth.month, date_of_birth.day))
        if age < 18:
            if not all(optional_text[field] for field in (
                "representante_nombre", "representante_cedula", "representante_parentesco", "representante_telefono"
            )):
                return None, error("Para estudiantes menores de edad se requieren los datos del representante legal.", 400)
            if not valid_person_name(optional_text["representante_nombre"]):
                return None, error("El nombre del representante solo puede contener letras, espacios, apóstrofes y guiones.", 400)
            if not valid_panama_id(optional_text["representante_cedula"]):
                return None, error("Cédula del representante no válida. " + MENSAJE_CEDULA.split(". ", 1)[1], 400)
            if not re.fullmatch(r"(?:\d{8}|\d{4}[- ]\d{4})", optional_text["representante_telefono"]):
                return None, error("El teléfono del representante debe tener exactamente 8 dígitos.", 400)

    university_id = data.get("universidad_id")
    if university_id in (None, ""):
        university_id = None
    elif type(university_id) is not int or not db.session.get(Universidad, university_id):
        return None, error("universidad_id debe corresponder a un centro educativo existente.", 400)

    cedula = identification
    duplicate_query = db.session.query(Estudiante.id)
    if cedula:
        duplicate_query = duplicate_query.filter(
            func.upper(func.replace(Estudiante.cedula, " ", "")) == cedula
            if identification_type in PANAMA_ID_TYPES else Estudiante.cedula == cedula
        )
    else:
        duplicate_query = None
    if exclude_student_id is not None:
        if duplicate_query is not None:
            duplicate_query = duplicate_query.filter(Estudiante.id != exclude_student_id)
    if duplicate_query is not None and duplicate_query.first():
        return None, error("Ya existe un estudiante con esa cédula.", 409)

    values = {
        "cedula": cedula,
        "nombre": data.get("nombre").strip() if isinstance(data.get("nombre"), str) else data.get("nombre"),
        "apellido": data.get("apellido").strip() if isinstance(data.get("apellido"), str) else data.get("apellido"),
        "correo": correo,
        "telefono": telefono,
        "universidad_id": university_id,
        "centro_atencion_id": center.id if center else None,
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
    data = body()
    values, validation_error = validate_student_payload(data)
    if validation_error:
        return validation_error
    center = db.session.get(CentroAtencion, values["centro_atencion_id"])
    if not admin_can_assign_center(center):
        return error("Solo puedes registrar estudiantes asignados a tu centro o provincia.", 403)
    student = Estudiante(**values)
    try:
        db.session.add(student)
        db.session.flush()
        sync_error = sync_legacy_account(student, values)
        if sync_error:
            db.session.rollback()
            return error(sync_error, 400)
        db.session.flush()
        detectar_y_avisar()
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
    if not admin_can_access_student(student):
        return error("No tienes acceso a estudiantes de otro centro o provincia.", 403)
    values, validation_error = validate_student_payload(body(), exclude_student_id=student_id)
    if validation_error:
        return validation_error
    center = db.session.get(CentroAtencion, values["centro_atencion_id"])
    if not admin_can_assign_center(center):
        return error("Solo puedes asignar estudiantes a tu centro o provincia.", 403)
    for field, value in values.items():
        setattr(student, field, value)
    try:
        sync_error = sync_legacy_account(student, values)
        if sync_error:
            db.session.rollback()
            return error(sync_error, 400)
        db.session.flush()
        detectar_y_avisar()
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error("No se pudo actualizar el estudiante; verifica que la cédula no esté duplicada.", 409)
    return jsonify(student_json(student, include_profile=True))


@bp.get("/estudiantes")
@require_auth
def listar():
    rows = db.session.query(Estudiante).order_by(Estudiante.id).all()
    rows = [student for student in rows if admin_can_access_student(student)]
    return jsonify([student_json(s) for s in rows])


@bp.get("/estudiantes/<int:student_id>")
@require_auth
def detalle(student_id):
    student = db.session.get(Estudiante, student_id)
    if not student:
        return error("Estudiante no encontrado.", 404)
    if not admin_can_access_student(student):
        return error("No tienes acceso a estudiantes de otro centro o provincia.", 403)
    return jsonify(student_json(student, include_profile=True)), 200


@bp.get("/universidades")
def universidades():
    return jsonify([{"id": u.id, "nombre": u.nombre, "tipo": u.tipo}
                    for u in db.session.query(Universidad).order_by(Universidad.nombre).all()])
