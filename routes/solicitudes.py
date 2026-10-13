from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4

from flask import Blueprint, g, jsonify, request
from sqlalchemy.exc import IntegrityError

from api import body, error, require_auth, require_student, student_json
from extensions import db
from models import Beca, Documento, Estudiante, SolicitudBeca, TipoDocumento
from routes.documento import safe_upload_path, validate_upload
from routes.estudiantes import validate_student_payload
from scholarship_catalog import PROGRAMS, PROGRAM_IDS, SOCIOECONOMIC_PROGRAMS

bp = Blueprint("solicitudes", __name__)
ALLOWED_STATES = {"en_revision", "aprobada", "rechazada", "requiere_cambios"}
ADMIN_TRANSITIONS = {
    "en_revision": {"aprobada", "rechazada", "requiere_cambios"},
    "requiere_cambios": {"en_revision", "aprobada", "rechazada"},
    "aprobada": set(),
    "rechazada": set(),
}
PROGRAM_FIELD_LIMITS = {
    "pais_destino": 100,
    "institucion_destino": 200,
    "modalidad_internacional": 30,
    "detalle_logro": 200,
    "detalle_convocatoria": 200,
}
ALLOWED_INTERNATIONAL_MODES = {
    "completa", "parcial", "cupo", "ayuda", "corta_duracion",
    "larga_duracion", "licenciatura", "ingles",
}


@bp.get("/programas-beca")
def programas_beca():
    return jsonify(PROGRAMS)


def json_safe(value):
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def solicitud_json(row, include_student=False):
    result = {
        "id": row.id,
        "estudiante_id": row.estudiante_id,
        "programa_solicitado": row.programa_solicitado,
        "convocatoria": row.convocatoria,
        "estado": row.estado,
        "observaciones_admin": row.observaciones_admin,
        "datos": row.datos,
        "fecha_solicitud": row.fecha_solicitud.isoformat() if row.fecha_solicitud else None,
        "fecha_actualizacion": row.fecha_actualizacion.isoformat() if row.fecha_actualizacion else None,
        "documentos": [
            {
                "id": doc.id,
                "estudiante_id": doc.estudiante_id,
                "solicitud_id": doc.solicitud_id,
                "tipo_documento_id": doc.tipo_documento_id,
                "tipo_documento": doc.tipo_documento.nombre,
                "ruta_archivo": doc.ruta_archivo,
                "estado": doc.estado,
                "fecha_carga": doc.fecha_carga.isoformat() if doc.fecha_carga else None,
            }
            for doc in row.documentos
        ],
    }
    if include_student:
        result["estudiante"] = student_json(row.estudiante, include_profile=True)
    return result


def _profile_data(student):
    return {
        column.name: json_safe(getattr(student, column.name))
        for column in Estudiante.__table__.columns
        if column.name != "id"
    }


def _application_data(student, existing_data, incoming_data):
    candidate = _profile_data(student)
    if isinstance(existing_data, dict):
        candidate.update({
            key: existing_data[key]
            for key in candidate
            if key in existing_data
        })
    candidate.update({
        key: value for key, value in incoming_data.items()
        if key in candidate and key != "programa_campos"
    })
    return candidate


def _program_fields(incoming_data, existing_data, program, complete):
    old_fields = existing_data.get("programa_campos", {}) if isinstance(existing_data, dict) else {}
    if not isinstance(old_fields, dict):
        old_fields = {}
    new_fields = incoming_data.get("programa_campos", {})
    if not isinstance(new_fields, dict):
        return None, error("Los datos adicionales del programa deben ser un objeto JSON.", 400)

    fields = {**old_fields, **new_fields}
    for field, limit in PROGRAM_FIELD_LIMITS.items():
        value = fields.get(field)
        if value is not None and (not isinstance(value, str) or len(value.strip()) > limit):
            return None, error(f"{field} debe ser texto de máximo {limit} caracteres.", 400)
        fields[field] = value.strip() if isinstance(value, str) and value.strip() else None

    if fields["modalidad_internacional"] and fields["modalidad_internacional"] not in ALLOWED_INTERNATIONAL_MODES:
        return None, error("La modalidad internacional seleccionada no es válida.", 400)

    if complete:
        if program == "internacional" and not all(fields[field] for field in (
            "pais_destino", "institucion_destino", "modalidad_internacional", "detalle_convocatoria"
        )):
            return None, error("Indique país, institución, modalidad y convocatoria para la beca internacional.", 400)
        if program in {"puesto_distinguido", "deporte", "bellas_artes", "cultura"}:
            if not fields["detalle_logro"]:
                return None, error("Describa el mérito, disciplina o logro relacionado con el programa.", 400)
            if not fields["detalle_convocatoria"]:
                return None, error("Indique la convocatoria o programa al que aplica.", 400)
        if program == "servidores_publicos" and not all(fields[field] for field in (
            "institucion_destino", "detalle_convocatoria"
        )):
            return None, error("Indique la institución y el curso o especialidad para el perfeccionamiento profesional.", 400)
    return fields, None


def _validate_program(program, values, complete):
    if not isinstance(program, str) or program not in PROGRAM_IDS:
        return error("Seleccione un programa de beca disponible en la lista.", 400)

    level_by_program = {
        "concurso_primaria": {"primaria"},
        "concurso_premedia_media": {"premedia", "media"},
        "concurso_primer_ingreso": {"licenciatura"},
        "concurso_continuacion": {"licenciatura"},
        "concurso_postgrado": {"maestria", "doctorado"},
        "pase_u": {"primaria", "premedia", "media"},
    }
    allowed_levels = level_by_program.get(program)
    if allowed_levels and values.get("nivel_educativo") and values["nivel_educativo"] not in allowed_levels:
        return error("El nivel educativo no corresponde al programa seleccionado.", 400)
    if program == "exoneracion" and values.get("tipo_centro") and values["tipo_centro"] != "privada":
        return error("El programa de exoneración corresponde a centros educativos privados.", 400)
    if complete and program in SOCIOECONOMIC_PROGRAMS and (
        values.get("ingreso_familiar") is None or values.get("personas_hogar") is None
    ):
        return error("Indique el ingreso familiar y la cantidad de personas del hogar para este apoyo.", 400)
    return None


def _has_active_scholarship(student_id):
    return db.session.query(Beca.id).filter_by(estudiante_id=student_id, estado="activa").first() is not None


def _has_open_application(student_id):
    return db.session.query(SolicitudBeca.id).filter(
        SolicitudBeca.estudiante_id == student_id,
        SolicitudBeca.estado != "rechazada",
    ).first() is not None


def _save_application(student, incoming_data, existing=None, complete=False):
    previous_data = existing.datos if existing else {}
    candidate = _application_data(student, previous_data, incoming_data)
    program = candidate.get("programa_solicitado")
    if not isinstance(program, str) or program not in PROGRAM_IDS:
        return None, error("Seleccione un programa de beca disponible en la lista.", 400)

    values, validation_error = validate_student_payload(
        candidate,
        exclude_student_id=student.id,
        require_complete=complete,
    )
    if validation_error:
        return None, validation_error
    program_error = _validate_program(program, values, complete)
    if program_error:
        return None, program_error
    program_fields, fields_error = _program_fields(incoming_data, previous_data, program, complete)
    if fields_error:
        return None, fields_error

    snapshot = dict(previous_data) if isinstance(previous_data, dict) else {}
    snapshot.update(json_safe(incoming_data))
    snapshot.update(json_safe(values))
    snapshot["programa_campos"] = program_fields
    if existing:
        if "convocatoria" in incoming_data:
            convocatoria = incoming_data["convocatoria"]
            if not isinstance(convocatoria, str) or len(convocatoria) > 80:
                return None, error("convocatoria debe ser texto de hasta 80 caracteres.", 400)
            existing.convocatoria = convocatoria.strip() or "vigente"
        existing.programa_solicitado = program
        existing.datos = snapshot
        row = existing
    else:
        convocatoria = incoming_data.get("convocatoria", "vigente")
        if not isinstance(convocatoria, str) or len(convocatoria) > 80:
            return None, error("convocatoria debe ser texto de hasta 80 caracteres.", 400)
        row = SolicitudBeca(
            estudiante_id=student.id,
            programa_solicitado=program,
            convocatoria=convocatoria.strip() or "vigente",
            estado="borrador",
            datos=snapshot,
        )
        db.session.add(row)

    for field, value in values.items():
        setattr(student, field, value)
    return row, None


def _required_documents(values, program):
    required = {"Identificación del estudiante", "Foto carné"}
    birth = values.get("fecha_nacimiento")
    if birth:
        today = date.today()
        age = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
        if age < 18:
            required.add("Identificación del representante")
    if values.get("es_extranjero"):
        required.add("Certificación migratoria")
    if values.get("nivel_educativo") in {"primaria", "premedia", "media", "tecnico"}:
        required.add("Boletín de calificaciones")
    if values.get("nivel_educativo") in {"licenciatura", "maestria", "doctorado"}:
        required.update({"Créditos académicos", "Comprobante de matrícula"})
    if program == "discapacidad" and values.get("nivel_educativo") in {
        "primaria", "premedia", "media", "tecnico"
    }:
        required.add("Comprobante de matrícula")
    if program in SOCIOECONOMIC_PROGRAMS:
        required.add("Declaración jurada socioeconómica")
    if values.get("tiene_discapacidad"):
        required.add("Formulario de discapacidad")
    if program in {
        "internacional", "puesto_distinguido", "deporte", "bellas_artes",
        "cultura", "servidores_publicos",
    }:
        required.add("Otro documento")
    return required


@bp.get("/estudiante/perfil")
@require_student
def perfil_estudiante():
    student = db.session.get(Estudiante, g.auth_claims["student_id"])
    if not student:
        return error("Estudiante no encontrado.", 404)
    result = student_json(student, include_profile=True)
    result["beca_activa"] = _has_active_scholarship(student.id)
    return jsonify(result)


@bp.get("/estudiante/solicitudes")
@require_student
def mis_solicitudes():
    rows = (
        db.session.query(SolicitudBeca)
        .filter_by(estudiante_id=g.auth_claims["student_id"])
        .order_by(SolicitudBeca.fecha_solicitud.desc(), SolicitudBeca.id.desc())
        .all()
    )
    return jsonify([solicitud_json(row) for row in rows])


def _create_request(complete):
    payload = body()
    if not payload:
        return error("El cuerpo debe ser un objeto JSON.", 400)
    student_data = payload.get("estudiante")
    if not isinstance(student_data, dict):
        return error("estudiante debe ser un objeto JSON.", 400)
    student_id = g.auth_claims["student_id"]
    student = db.session.get(Estudiante, student_id)
    if not student:
        return error("Estudiante no encontrado.", 404)
    if not isinstance(student_data.get("programa_solicitado"), str) or (
        student_data["programa_solicitado"] not in PROGRAM_IDS
    ):
        return error("Seleccione un programa de beca válido.", 400)
    if "convocatoria" in payload:
        student_data = {**student_data, "convocatoria": payload["convocatoria"]}
    if _has_active_scholarship(student_id):
        return error("No puedes solicitar otra beca mientras tengas una beca activa.", 409)
    if _has_open_application(student_id):
        return error("Solo puedes presentar otra solicitud después de que la anterior sea rechazada.", 409)

    row, validation_error = _save_application(student, student_data, complete=complete)
    if validation_error:
        db.session.rollback()
        return validation_error
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error("Ya existe una solicitud no rechazada para este estudiante.", 409)
    return jsonify(solicitud_json(row)), 201


@bp.post("/estudiante/solicitudes")
@require_student
def crear_solicitud():
    return _create_request(complete=True)


@bp.post("/estudiante/solicitudes/borradores")
@require_student
def crear_borrador():
    return _create_request(complete=False)


@bp.put("/estudiante/solicitudes/<int:application_id>")
@require_student
def actualizar_borrador(application_id):
    row = db.session.get(SolicitudBeca, application_id)
    if not row or row.estudiante_id != g.auth_claims["student_id"]:
        return error("Solicitud no encontrada.", 404)
    if row.estado != "borrador":
        return error("Solo puedes editar una solicitud en borrador.", 409)
    payload = body()
    if not payload or not isinstance(payload.get("estudiante"), dict):
        return error("estudiante debe ser un objeto JSON.", 400)
    partial = payload.get("parcial")
    if type(partial) is not bool:
        return error("parcial debe ser verdadero o falso.", 400)
    incoming_data = payload["estudiante"]
    if "convocatoria" in payload:
        incoming_data = {**incoming_data, "convocatoria": payload["convocatoria"]}
    if "programa_solicitado" not in incoming_data:
        incoming_data = {**incoming_data, "programa_solicitado": row.programa_solicitado}

    student = db.session.get(Estudiante, row.estudiante_id)
    updated, validation_error = _save_application(student, incoming_data, row, complete=not partial)
    if validation_error:
        db.session.rollback()
        return validation_error
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error("No se pudo actualizar la solicitud por un conflicto con los datos existentes.", 409)
    return jsonify(solicitud_json(updated))


@bp.post("/estudiante/solicitudes/<int:application_id>/enviar")
@require_student
def enviar_solicitud(application_id):
    row = db.session.get(SolicitudBeca, application_id)
    if not row or row.estudiante_id != g.auth_claims["student_id"]:
        return error("Solicitud no encontrada.", 404)
    if row.estado != "borrador":
        return error("Esta solicitud ya fue enviada o revisada.", 409)
    if _has_active_scholarship(row.estudiante_id):
        return error("No puedes enviar una solicitud mientras tengas una beca activa.", 409)

    student = db.session.get(Estudiante, row.estudiante_id)
    values, validation_error = validate_student_payload(
        _application_data(student, row.datos, {}),
        exclude_student_id=student.id,
        require_complete=True,
    )
    if validation_error:
        db.session.rollback()
        return validation_error
    program = row.programa_solicitado
    program_error = _validate_program(program, values, complete=True)
    if program_error:
        return program_error
    program_fields, fields_error = _program_fields(
        {}, row.datos, program, complete=True
    )
    if fields_error:
        return fields_error

    required = _required_documents(values, program)
    present = {doc.tipo_documento.nombre.casefold() for doc in row.documentos}
    missing = sorted(name for name in required if name.casefold() not in present)
    if missing:
        return error("Faltan documentos requeridos: " + ", ".join(missing) + ".", 400)

    snapshot = dict(row.datos or {})
    snapshot.update(json_safe(values))
    snapshot["programa_campos"] = program_fields
    row.datos = snapshot
    row.estado = "en_revision"
    for field, value in values.items():
        setattr(student, field, value)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error("No se pudo enviar la solicitud por un conflicto con los datos existentes.", 409)
    return jsonify(solicitud_json(row))


@bp.post("/estudiante/solicitudes/<int:application_id>/documentos")
@require_student
def subir_documento_solicitud(application_id):
    application = db.session.get(SolicitudBeca, application_id)
    if not application or application.estudiante_id != g.auth_claims["student_id"]:
        return error("Solicitud no encontrada.", 404)
    if application.estado != "borrador":
        return error("Solo puedes agregar archivos mientras la solicitud esté en borrador.", 409)

    upload = request.files.get("archivo")
    type_id = request.form.get("tipo_documento_id", type=int)
    extension, upload_error = validate_upload(upload)
    if upload_error:
        return upload_error
    if type_id is None:
        return error("tipo_documento_id debe ser un entero.", 400)
    document_type = db.session.get(TipoDocumento, type_id)
    if not document_type:
        return error("Tipo de documento no encontrado.", 400)

    stored_name = f"{uuid4().hex}.{extension}"
    target = safe_upload_path(stored_name)
    if target is None:
        return error("No se pudo determinar una ruta segura para el archivo.", 500)
    target.parent.mkdir(parents=True, exist_ok=True)
    upload.save(target)
    document = Documento(
        estudiante_id=application.estudiante_id,
        solicitud_id=application.id,
        tipo_documento_id=type_id,
        ruta_archivo=stored_name,
    )
    db.session.add(document)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        target.unlink(missing_ok=True)
        return error("No se pudo asociar el documento con la solicitud.", 409)
    return jsonify({
        "id": document.id,
        "estudiante_id": document.estudiante_id,
        "solicitud_id": document.solicitud_id,
        "tipo_documento_id": document.tipo_documento_id,
        "tipo_documento": document_type.nombre,
        "ruta_archivo": document.ruta_archivo,
        "estado": document.estado,
        "fecha_carga": document.fecha_carga.isoformat() if document.fecha_carga else None,
    }), 201


@bp.delete("/estudiante/solicitudes/<int:application_id>/documentos/<int:document_id>")
@require_student
def eliminar_documento_solicitud(application_id, document_id):
    application = db.session.get(SolicitudBeca, application_id)
    if not application or application.estudiante_id != g.auth_claims["student_id"]:
        return error("Solicitud no encontrada.", 404)
    if application.estado != "borrador":
        return error("Solo puedes quitar archivos mientras la solicitud esté en borrador.", 409)
    document = db.session.query(Documento).filter_by(
        id=document_id, solicitud_id=application.id
    ).first()
    if not document:
        return error("El archivo no pertenece a este borrador o ya fue eliminado.", 404)
    target = safe_upload_path(document.ruta_archivo)
    if target is None:
        return error("La ruta del archivo guardado no es válida.", 400)
    db.session.delete(document)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error("No se pudo eliminar el documento.", 409)
    target.unlink(missing_ok=True)
    return jsonify({"mensaje": "Archivo eliminado de la solicitud."})


@bp.get("/solicitudes")
@require_auth
def listar_solicitudes():
    rows = (
        db.session.query(SolicitudBeca)
        .order_by(SolicitudBeca.fecha_solicitud.desc(), SolicitudBeca.id.desc())
        .all()
    )
    return jsonify([solicitud_json(row, include_student=True) for row in rows])


@bp.patch("/solicitudes/<int:application_id>")
@require_auth
def actualizar_solicitud(application_id):
    row = db.session.get(SolicitudBeca, application_id)
    if not row:
        return error("Solicitud no encontrada.", 404)
    payload = body()
    if not payload or not isinstance(payload.get("estado"), str) or payload["estado"] not in ALLOWED_STATES:
        return error("Indique un estado válido.", 400)
    if payload["estado"] != row.estado and payload["estado"] not in ADMIN_TRANSITIONS.get(row.estado, set()):
        return error("La transición de estado solicitada no está permitida.", 409)
    observation = payload.get("observaciones_admin")
    if observation is not None and (not isinstance(observation, str) or len(observation) > 2000):
        return error("Las observaciones deben ser texto de hasta 2000 caracteres.", 400)
    row.estado = payload["estado"]
    row.observaciones_admin = observation.strip() or None if isinstance(observation, str) else None
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error("No se pudo actualizar la solicitud por un conflicto con los datos existentes.", 409)
    return jsonify(solicitud_json(row))
