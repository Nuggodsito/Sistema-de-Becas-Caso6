import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4

from flask import Blueprint, g, jsonify, request
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError

from api import admin_can_access_student, current_admin_scope, body, error, require_admin_role, require_auth, require_student, student_json
from bank_accounts import sync_legacy_account
from extensions import db
from models import (
    Administrador, Beca, CentroAtencion, Documento, Estudiante,
    HistorialAsignacionSolicitud, RegistroAuditoria, SolicitudBeca,
    TipoBeca, TipoDocumento,
)
from routes.documento import safe_upload_path, validate_upload
from routes.estudiantes import validate_student_payload
from review_workflow import admin_availability, bogota_now, eligible_reviewers, record_assignment
from scholarship_catalog import PROGRAMS, PROGRAM_IDS, SOCIOECONOMIC_PROGRAMS

bp = Blueprint("solicitudes", __name__)
ALLOWED_STATES = {"en_revision", "pendiente_aprobacion", "aprobada", "rechazada", "requiere_cambios"}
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


def normalized_program_name(value):
    decomposed = unicodedata.normalize("NFKD", value)
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", without_accents.casefold()).split())


def find_or_create_scholarship_type(program_id):
    program = next((item for item in PROGRAMS if item["id"] == program_id), None)
    if not program:
        return None
    normalized_name = normalized_program_name(program["nombre"])
    for scholarship_type in db.session.query(TipoBeca).all():
        if normalized_program_name(scholarship_type.nombre) == normalized_name:
            return scholarship_type
    scholarship_type = TipoBeca(nombre=program["nombre"])
    db.session.add(scholarship_type)
    db.session.flush()
    return scholarship_type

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
    application_data = row.datos if isinstance(row.datos, dict) else {}
    application_data = {
        key: value for key, value in application_data.items()
        if key not in {"banco", "tipo_cuenta_bancaria", "numero_cuenta", "titular_cuenta"}
    }
    result = {
        "id": row.id,
        "estudiante_id": row.estudiante_id,
        "senior_asignado_id": row.senior_asignado_id,
        "senior_asignado": ({"id": row.senior_asignado.id,
                             "nombre_completo": row.senior_asignado.nombre_completo,
                             "usuario": row.senior_asignado.usuario}
                            if row.senior_asignado else None),
        "junior_asignado_id": row.junior_asignado_id,
        "junior_asignado": ({"id": row.junior_asignado.id,
                             "nombre_completo": row.junior_asignado.nombre_completo,
                             "usuario": row.junior_asignado.usuario}
                            if row.junior_asignado else None),
        "programa_solicitado": row.programa_solicitado,
        "convocatoria": row.convocatoria,
        "estado": row.estado,
        "observaciones_admin": row.observaciones_admin,
        "datos": application_data,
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
        if column.name not in {"id", "banco", "tipo_cuenta_bancaria", "numero_cuenta", "titular_cuenta"}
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
    if student.centro_atencion_id is not None and values["centro_atencion_id"] != student.centro_atencion_id:
        return None, error("El centro IFARHU de la cuenta no se puede cambiar desde una solicitud. Contacta al administrador de tu región.", 403)
    program_error = _validate_program(program, values, complete)
    if program_error:
        return None, program_error
    program_fields, fields_error = _program_fields(incoming_data, previous_data, program, complete)
    if fields_error:
        return None, fields_error

    snapshot = dict(previous_data) if isinstance(previous_data, dict) else {}
    snapshot.update(json_safe(incoming_data))
    snapshot.update(json_safe(values))
    for sensitive_field in ("banco", "tipo_cuenta_bancaria", "numero_cuenta", "titular_cuenta"):
        snapshot.pop(sensitive_field, None)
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
    sync_error = sync_legacy_account(student, values)
    if sync_error:
        return None, error(sync_error, 400)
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
    if row.estado not in {"borrador", "requiere_cambios"}:
        return error("Solo puedes editar un borrador o una solicitud devuelta para correcciones.", 409)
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
    if row.estado not in {"borrador", "requiere_cambios"}:
        return error("Esta solicitud no está disponible para edición o reenvío.", 409)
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
    from review_workflow import assign_application
    assign_application(row, "junior", reason="Solicitud enviada para revisión")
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
    if application.estado not in {"borrador", "requiere_cambios"}:
        return error("Solo puedes agregar archivos a un borrador o a una solicitud devuelta para correcciones.", 409)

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
    if application.estado not in {"borrador", "requiere_cambios"}:
        return error("Solo puedes quitar archivos de un borrador o de una solicitud devuelta para correcciones.", 409)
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
    scope = current_admin_scope()
    if not scope:
        return error("Tu cuenta administrativa no tiene un centro de atención asignado.", 403)
    center_id, province, extent = scope
    query = db.session.query(SolicitudBeca).join(Estudiante, SolicitudBeca.estudiante_id == Estudiante.id)
    if extent == "provincia":
        query = query.join(CentroAtencion, Estudiante.centro_atencion_id == CentroAtencion.id)
        query = query.filter(CentroAtencion.provincia == province)
    else:
        query = query.filter(Estudiante.centro_atencion_id == center_id)
    if g.auth_claims.get("admin_role") == "senior":
        query = query.filter(or_(SolicitudBeca.estado != "pendiente_aprobacion",
                                 SolicitudBeca.senior_asignado_id == g.auth_claims["admin_id"]))
    else:
        query = query.filter(or_(SolicitudBeca.estado != "en_revision",
                                 SolicitudBeca.junior_asignado_id == g.auth_claims["admin_id"]))
    rows = query.order_by(SolicitudBeca.fecha_solicitud.desc(), SolicitudBeca.id.desc()).all()
    return jsonify([solicitud_json(row, include_student=True) for row in rows])


@bp.get("/solicitudes/resumen-junior")
@require_admin_role("junior")
def resumen_junior():
    admin = db.session.get(Administrador, g.auth_claims["admin_id"])
    if not admin or not admin.centro_atencion_id:
        return error("Tu cuenta Junior no tiene un centro de atención asignado.", 403)

    assigned = (
        db.session.query(SolicitudBeca)
        .join(Estudiante, SolicitudBeca.estudiante_id == Estudiante.id)
        .filter(
            SolicitudBeca.junior_asignado_id == admin.id,
            Estudiante.centro_atencion_id == admin.centro_atencion_id,
            SolicitudBeca.estado.in_(
                {"en_revision", "requiere_cambios", "pendiente_aprobacion"},
            ),
        )
    )
    rows = assigned.order_by(
        SolicitudBeca.fecha_solicitud.asc(), SolicitudBeca.id.asc(),
    ).all()
    counts = {
        "pendientes_revision": sum(row.estado == "en_revision" for row in rows),
        "devueltas_estudiante": sum(row.estado == "requiere_cambios" for row in rows),
        "enviadas_senior": sum(row.estado == "pendiente_aprobacion" for row in rows),
    }
    counts["reasignadas_vacaciones"] = (
        db.session.query(func.count(func.distinct(SolicitudBeca.id)))
        .join(
            HistorialAsignacionSolicitud,
            HistorialAsignacionSolicitud.solicitud_id == SolicitudBeca.id,
        )
        .join(Estudiante, SolicitudBeca.estudiante_id == Estudiante.id)
        .filter(
            SolicitudBeca.junior_asignado_id == admin.id,
            Estudiante.centro_atencion_id == admin.centro_atencion_id,
            SolicitudBeca.estado.in_(
                {"en_revision", "requiere_cambios", "pendiente_aprobacion"},
            ),
            HistorialAsignacionSolicitud.rol_revisor == "junior",
            HistorialAsignacionSolicitud.accion == "reasignacion",
            HistorialAsignacionSolicitud.revisor_nuevo_id == admin.id,
            HistorialAsignacionSolicitud.motivo.like("Vacaciones programadas:%"),
        )
        .scalar()
    ) or 0

    activity = (
        RegistroAuditoria.query
        .filter_by(administrador_id=admin.id, modulo="Solicitudes")
        .order_by(RegistroAuditoria.fecha_evento.desc(), RegistroAuditoria.id.desc())
        .limit(5).all()
    )
    applications = []
    for row in rows:
        item = solicitud_json(row, include_student=True)
        item["documentos"] = [
            {key: value for key, value in document.items() if key != "ruta_archivo"}
            for document in item["documentos"]
        ]
        applications.append(item)
    return jsonify({
        "disponibilidad": admin_availability(admin),
        "conteos": counts,
        "solicitudes": applications,
        "actividad": [{
            "id": row.id,
            "fecha": row.fecha_evento.isoformat() if row.fecha_evento else None,
            "accion": row.accion,
            "beneficiario": row.beneficiario,
            "registro_id": row.registro_id,
        } for row in activity],
    })


@bp.get("/solicitudes/en-revision")
@require_admin_role("senior")
def listar_trabajo_junior():
    """Lista el trabajo abierto de Juniors dentro del alcance del Senior."""
    scope = current_admin_scope()
    if not scope:
        return error("Tu cuenta administrativa no tiene un centro de atención asignado.", 403)
    center_id, province, extent = scope
    query = (db.session.query(SolicitudBeca)
             .join(Estudiante, SolicitudBeca.estudiante_id == Estudiante.id)
             .filter(SolicitudBeca.estado == "en_revision"))
    if extent == "provincia":
        query = (query.join(CentroAtencion, Estudiante.centro_atencion_id == CentroAtencion.id)
                 .filter(CentroAtencion.provincia == province))
    else:
        query = query.filter(Estudiante.centro_atencion_id == center_id)

    rows = query.order_by(SolicitudBeca.fecha_solicitud.asc(), SolicitudBeca.id.asc()).all()
    workloads = dict(
        db.session.query(SolicitudBeca.junior_asignado_id, func.count(SolicitudBeca.id))
        .filter(SolicitudBeca.estado == "en_revision")
        .group_by(SolicitudBeca.junior_asignado_id).all()
    )

    eligible_by_center = {}
    result = []
    for row in rows:
        center_id = row.estudiante.centro_atencion_id
        if center_id not in eligible_by_center:
            eligible_by_center[center_id] = eligible_reviewers(row.estudiante, "junior")
        reviewers = [reviewer for reviewer in eligible_by_center[center_id]
                     if reviewer.id != row.junior_asignado_id]
        reviewers.sort(key=lambda reviewer: (workloads.get(reviewer.id, 0), reviewer.id))
        item = solicitud_json(row, include_student=True)
        item["revisores_disponibles"] = [{
            "id": reviewer.id,
            "usuario": reviewer.usuario,
            "nombre_completo": reviewer.nombre_completo,
            "carga_abierta": workloads.get(reviewer.id, 0),
        } for reviewer in reviewers]
        result.append(item)
    return jsonify(result)


@bp.patch("/solicitudes/<int:application_id>/junior")
@require_admin_role("senior")
def reasignar_junior(application_id):
    row = (db.session.query(SolicitudBeca).filter_by(id=application_id)
           .with_for_update().one_or_none())
    if not row:
        return error("Solicitud no encontrada.", 404)
    if row.estado != "en_revision":
        return error("Solo se puede reasignar una solicitud que esté en revisión por un Junior.", 409)
    if not admin_can_access_student(row.estudiante):
        return error("No tienes acceso a solicitudes de otro centro o provincia.", 403)

    data = body()
    new_reviewer_id = data.get("junior_id") if data else None
    if type(new_reviewer_id) is not int or new_reviewer_id <= 0:
        return error("Indique el junior_id de un administrador Junior disponible.", 400)
    if row.junior_asignado_id == new_reviewer_id:
        return error("La solicitud ya está asignada a ese Junior.", 409)

    reason = data.get("motivo")
    if reason is not None and (not isinstance(reason, str) or len(reason.strip()) > 500):
        return error("El motivo debe ser texto de hasta 500 caracteres.", 400)

    # Bloquea la cuenta elegida y vuelve a validar su disponibilidad en el servidor.
    reviewer = (db.session.query(Administrador).filter_by(id=new_reviewer_id)
                .with_for_update().one_or_none())
    excluded = {row.junior_asignado_id} if row.junior_asignado_id is not None else set()
    eligible = eligible_reviewers(row.estudiante, "junior", exclude_ids=excluded)
    if not reviewer or all(candidate.id != reviewer.id for candidate in eligible):
        return error("El Junior seleccionado no está disponible, está de vacaciones o no atiende esta solicitud.", 409)

    record_assignment(
        row,
        "junior",
        reviewer.id,
        actor_id=g.auth_claims["admin_id"],
        reason=(reason.strip() if isinstance(reason, str) and reason.strip()
                else "Reasignación manual por un administrador Senior"),
    )
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error("No se pudo reasignar la solicitud por un conflicto con los datos.", 409)

    return jsonify({
        "mensaje": "Solicitud reasignada correctamente.",
        "solicitud": solicitud_json(row, include_student=True),
    })


@bp.patch("/solicitudes/<int:application_id>")
@require_auth
def actualizar_solicitud(application_id):
    row = (db.session.query(SolicitudBeca).filter_by(id=application_id)
           .with_for_update().one_or_none())
    if not row:
        return error("Solicitud no encontrada.", 404)
    if not admin_can_access_student(row.estudiante):
        return error("No tienes acceso a solicitudes de otro centro o provincia.", 403)
    payload = body()
    if not payload or not isinstance(payload.get("estado"), str) or payload["estado"] not in ALLOWED_STATES:
        return error("Indique un estado válido.", 400)
    role = g.auth_claims.get("admin_role")
    requested_state = payload["estado"]
    if role == "junior":
        if row.estado != "en_revision" or requested_state not in {"en_revision", "requiere_cambios", "pendiente_aprobacion"}:
            return error("Un administrador Junior puede revisar, devolver para correcciones o pasar la solicitud al Admin Senior.", 403)
        if row.junior_asignado_id != g.auth_claims.get("admin_id"):
            return error("Esta solicitud está asignada a otro administrador Junior.", 403)
    elif role == "senior":
        if row.estado != "pendiente_aprobacion" or requested_state not in {"aprobada", "rechazada"}:
            return error("Un administrador Senior solo puede aprobar o rechazar solicitudes que el Junior haya remitido.", 403)
        if row.senior_asignado_id != g.auth_claims.get("admin_id"):
            return error("Esta solicitud está asignada a otro administrador Senior.", 403)
    else:
        return error("El rol administrativo no es válido.", 403)
    if role == "junior" and requested_state == "pendiente_aprobacion":
        values, validation_error = validate_student_payload(
            _application_data(row.estudiante, row.datos, {}),
            exclude_student_id=row.estudiante_id,
            require_complete=True,
        )
        if validation_error:
            return validation_error
        required_names = _required_documents(values, row.programa_solicitado)
        available_names = {doc.tipo_documento.nombre.casefold() for doc in row.documentos}
        verified_names = {doc.tipo_documento.nombre.casefold() for doc in row.documentos
                          if doc.estado == "verificado"}
        missing = sorted(name for name in required_names if name.casefold() not in available_names)
        if missing:
            return error("No se puede remitir al Senior. Faltan documentos: " + ", ".join(missing) + ".", 409)
        unverified = sorted(name for name in required_names if name.casefold() not in verified_names)
        if unverified:
            return error("Antes de remitir, marca como verificados estos documentos: " + ", ".join(unverified) + ".", 409)
        from review_workflow import assign_application
        senior = assign_application(row, "senior", g.auth_claims.get("admin_id"),
                                    "Solicitud remitida por el Junior")
        if not senior:
            return error("no hay ningun administrador senior para esta region", 409)
    observation = payload.get("observaciones_admin")
    if observation is not None and (not isinstance(observation, str) or len(observation) > 2000):
        return error("Las observaciones deben ser texto de hasta 2000 caracteres.", 400)
    awarded_scholarship = None
    if role == "senior" and requested_state == "aprobada":
        active_scholarship = db.session.query(Beca).filter_by(
            estudiante_id=row.estudiante_id, estado="activa",
        ).first()
        if active_scholarship:
            return error("El estudiante ya tiene una beca activa; no se puede aprobar otra.", 409)
        scholarship_type = find_or_create_scholarship_type(row.programa_solicitado)
        if not scholarship_type:
            return error("El programa de la solicitud no está definido en el catálogo de becas.", 409)
        awarded_scholarship = Beca(
            estudiante_id=row.estudiante_id,
            tipo_beca_id=scholarship_type.id,
            fecha_otorgamiento=bogota_now().date(),
            estado="activa",
            solicitud_id=row.id,
        )
        db.session.add(awarded_scholarship)
    row.estado = payload["estado"]
    row.observaciones_admin = observation.strip() or None if isinstance(observation, str) else None
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error("No se pudo actualizar la solicitud por un conflicto con los datos existentes.", 409)
    response_data = solicitud_json(row)
    if awarded_scholarship:
        response_data["beca"] = {
            "id": awarded_scholarship.id,
            "tipo_beca": awarded_scholarship.tipo_beca.nombre,
            "estado": awarded_scholarship.estado,
        }
    return jsonify(response_data)
