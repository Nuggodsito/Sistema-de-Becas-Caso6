from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy.exc import IntegrityError
from werkzeug.utils import secure_filename

from api import body, error, require_auth, require_student, student_json
from extensions import db
from models import Documento, Estudiante, SolicitudBeca, TipoDocumento
from routes.estudiantes import validate_student_payload
from scholarship_catalog import PROGRAMS, PROGRAM_IDS, SOCIOECONOMIC_PROGRAMS

bp = Blueprint("solicitudes", __name__)
ALLOWED_STATES = {"en_revision", "aprobada", "rechazada", "requiere_cambios"}
MAX_FILE_SIZE = 10 * 1024 * 1024


@bp.get("/programas-beca")
def programas_beca():
    return jsonify(PROGRAMS)


def json_safe(value):
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    if isinstance(value, (datetime,)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def solicitud_json(row, include_student=False):
    result = {"id": row.id, "estudiante_id": row.estudiante_id,
              "programa_solicitado": row.programa_solicitado, "convocatoria": row.convocatoria,
              "estado": row.estado, "observaciones_admin": row.observaciones_admin,
              "datos": row.datos, "fecha_solicitud": row.fecha_solicitud.isoformat() if row.fecha_solicitud else None,
              "documentos": [{"id": doc.id, "tipo_documento": doc.tipo_documento.nombre,
                              "ruta_archivo": doc.ruta_archivo, "estado": doc.estado,
                              "fecha_carga": doc.fecha_carga.isoformat() if doc.fecha_carga else None}
                             for doc in row.documentos]}
    if include_student:
        result["estudiante"] = student_json(row.estudiante, include_profile=True)
    return result


@bp.get("/estudiante/perfil")
@require_student
def perfil_estudiante():
    student = db.session.get(Estudiante, g.auth_claims["student_id"])
    return jsonify(student_json(student, include_profile=True)) if student else error("Estudiante no encontrado.", 404)


@bp.get("/estudiante/solicitudes")
@require_student
def mis_solicitudes():
    rows = (db.session.query(SolicitudBeca).filter_by(estudiante_id=g.auth_claims["student_id"])
            .order_by(SolicitudBeca.fecha_solicitud.desc()).all())
    return jsonify([solicitud_json(row) for row in rows])


@bp.post("/estudiante/solicitudes")
@require_student
def crear_solicitud():
    payload = body()
    if not payload:
        return error("El cuerpo debe ser un objeto JSON.", 400)
    student_id = g.auth_claims["student_id"]
    previous = (db.session.query(SolicitudBeca).filter_by(estudiante_id=student_id)
                .order_by(SolicitudBeca.fecha_solicitud.desc()).first())
    if previous and previous.estado != "rechazada":
        return error("Solo puedes presentar otra solicitud después de que la anterior sea rechazada.", 409)

    student_data = payload.get("estudiante")
    if not isinstance(student_data, dict) or any(not student_data.get(field) for field in (
        "fecha_nacimiento", "sexo", "tipo_identificacion", "nivel_educativo", "programa_solicitado"
    )):
        return error("Complete fecha de nacimiento, sexo, identificación, nivel educativo y programa.", 400)
    values, validation_error = validate_student_payload(student_data, exclude_student_id=student_id)
    if validation_error:
        return validation_error
    student = db.session.get(Estudiante, student_id)
    for field, value in values.items():
        setattr(student, field, value)
    programa = values["programa_solicitado"]
    if programa not in PROGRAM_IDS:
        return error("Seleccione un programa de beca disponible en la lista.", 400)
    level_by_program = {
        "concurso_primaria": {"primaria"},
        "concurso_premedia_media": {"premedia", "media"},
        "concurso_primer_ingreso": {"licenciatura"},
        "concurso_continuacion": {"licenciatura"},
        "concurso_postgrado": {"maestria", "doctorado"},
        "pase_u": {"primaria", "premedia", "media"},
    }
    allowed_levels = level_by_program.get(programa)
    if allowed_levels and values.get("nivel_educativo") not in allowed_levels:
        return error("El nivel educativo no corresponde al programa seleccionado.", 400)
    if programa == "exoneracion" and values.get("tipo_centro") != "privada":
        return error("El programa de exoneración corresponde a escuelas y universidades particulares.", 400)
    if programa in SOCIOECONOMIC_PROGRAMS and (
        values.get("ingreso_familiar") is None or values.get("personas_hogar") is None
    ):
        return error("Indique el ingreso familiar y la cantidad de personas del hogar para este apoyo.", 400)
    program_fields = student_data.get("programa_campos") or {}
    if not isinstance(program_fields, dict):
        return error("Los datos adicionales del programa no tienen un formato válido.", 400)
    field_limits = {"pais_destino": 100, "institucion_destino": 200, "modalidad_internacional": 30,
                    "detalle_logro": 200, "detalle_convocatoria": 200}
    extra = {}
    for field, limit in field_limits.items():
        value = program_fields.get(field)
        if value is not None and (not isinstance(value, str) or len(value.strip()) > limit):
            return error(f"{field} debe ser texto de máximo {limit} caracteres.", 400)
        extra[field] = value.strip() if isinstance(value, str) and value.strip() else None
    if extra["modalidad_internacional"] and extra["modalidad_internacional"] not in {
        "completa", "parcial", "cupo", "ayuda", "corta_duracion", "larga_duracion", "licenciatura", "ingles"
    }:
        return error("La modalidad internacional seleccionada no es válida.", 400)
    if programa == "internacional" and not all(extra[field] for field in (
        "pais_destino", "institucion_destino", "modalidad_internacional", "detalle_convocatoria"
    )):
        return error("Indique país, institución, modalidad y convocatoria para la beca internacional.", 400)
    if programa in {"puesto_distinguido", "deporte", "bellas_artes", "cultura"} and not extra["detalle_logro"]:
        return error("Describa el mérito, disciplina o logro relacionado con el programa.", 400)
    if programa in {"puesto_distinguido", "deporte", "bellas_artes", "cultura"} and not extra["detalle_convocatoria"]:
        return error("Indique la convocatoria o programa al que aplica.", 400)
    if programa == "servidores_publicos" and not all(extra[field] for field in (
        "institucion_destino", "detalle_convocatoria"
    )):
        return error("Indique la institución y el curso o especialidad para el perfeccionamiento profesional.", 400)
    snapshot = json_safe(values)
    snapshot["programa_campos"] = extra
    row = SolicitudBeca(estudiante_id=student_id, programa_solicitado=programa,
                        convocatoria=str(payload.get("convocatoria") or "vigente")[:80],
                        estado="borrador", datos=snapshot)
    db.session.add(row)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return error("No se pudo guardar la solicitud. Revise los datos e inténtelo nuevamente.", 400)
    return jsonify(solicitud_json(row)), 201


@bp.post("/estudiante/solicitudes/<int:application_id>/enviar")
@require_student
def enviar_solicitud(application_id):
    row = db.session.get(SolicitudBeca, application_id)
    if not row or row.estudiante_id != g.auth_claims["student_id"]:
        return error("Solicitud no encontrada.", 404)
    if row.estado != "borrador":
        return error("Esta solicitud ya fue enviada o revisada.", 409)
    data = row.datos or {}
    required = {"Identificación del estudiante", "Foto carné"}
    birth = data.get("fecha_nacimiento")
    try:
        dob = date.fromisoformat(birth) if birth else None
    except ValueError:
        dob = None
    if not dob:
        return error("La solicitud debe incluir una fecha de nacimiento válida.", 400)
    if dob:
        today = date.today()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        if age < 18:
            required.add("Identificación del representante")
    if data.get("es_extranjero"):
        required.add("Certificación migratoria")
    if data.get("nivel_educativo") in {"primaria", "premedia", "media", "tecnico"}:
        required.add("Boletín de calificaciones")
    if data.get("nivel_educativo") in {"licenciatura", "maestria", "doctorado"}:
        required.update({"Créditos académicos", "Comprobante de matrícula"})
    if data.get("programa_solicitado") == "discapacidad" and data.get("nivel_educativo") in {"primaria", "premedia", "media", "tecnico"}:
        required.add("Comprobante de matrícula")
    if data.get("programa_solicitado") in SOCIOECONOMIC_PROGRAMS:
        required.add("Declaración jurada socioeconómica")
    if data.get("tiene_discapacidad"):
        required.add("Formulario de discapacidad")
    program = data.get("programa_solicitado")
    if program in {"internacional", "puesto_distinguido", "deporte", "bellas_artes", "cultura", "servidores_publicos"}:
        required.add("Otro documento")
    present = {doc.tipo_documento.nombre.lower() for doc in row.documentos}
    missing = sorted(name for name in required if name.lower() not in present)
    if missing:
        return error("Faltan documentos requeridos: " + ", ".join(missing) + ".", 400)
    row.estado = "en_revision"
    db.session.commit()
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
    if not upload or not upload.filename or not type_id:
        return error("Se requieren archivo y tipo_documento_id.", 400)
    filename = secure_filename(upload.filename)
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in {"pdf", "png", "jpg", "jpeg"}:
        return error("Formato no permitido. Usa PDF, PNG, JPG o JPEG.", 400)
    upload.stream.seek(0, 2)
    size = upload.stream.tell()
    upload.stream.seek(0)
    signature = upload.stream.read(8)
    upload.stream.seek(0)
    valid = ((extension == "pdf" and signature.startswith(b"%PDF-"))
             or (extension == "png" and signature.startswith(b"\x89PNG\r\n\x1a\n"))
             or (extension in {"jpg", "jpeg"} and signature.startswith(b"\xff\xd8\xff")))
    if size > MAX_FILE_SIZE:
        return error("El archivo supera el límite de 10 MB.", 413)
    if not valid:
        return error("El contenido del archivo no coincide con su extensión.", 400)
    document_type = db.session.get(TipoDocumento, type_id)
    if not document_type:
        return error("Tipo de documento no encontrado.", 400)
    stored = f"{uuid4().hex}.{extension}"
    target = Path(current_app.config["UPLOAD_FOLDER"]) / stored
    target.parent.mkdir(parents=True, exist_ok=True)
    upload.save(target)
    doc = Documento(estudiante_id=application.estudiante_id, solicitud_id=application.id,
                    tipo_documento_id=type_id, ruta_archivo=stored)
    db.session.add(doc)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        target.unlink(missing_ok=True)
        raise
    return jsonify({"id": doc.id, "tipo_documento": document_type.nombre, "estado": doc.estado}), 201


@bp.delete("/estudiante/solicitudes/<int:application_id>/documentos/<int:document_id>")
@require_student
def eliminar_documento_solicitud(application_id, document_id):
    application = db.session.get(SolicitudBeca, application_id)
    if not application or application.estudiante_id != g.auth_claims["student_id"]:
        return error("Solicitud no encontrada.", 404)
    if application.estado != "borrador":
        return error("Solo puedes quitar archivos mientras la solicitud esté en borrador.", 409)
    document = (db.session.query(Documento)
                .filter_by(id=document_id, solicitud_id=application.id)
                .first())
    if not document:
        return error("El archivo no pertenece a este borrador o ya fue eliminado.", 404)
    root = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    target = (root / document.ruta_archivo).resolve()
    if root not in target.parents:
        return error("La ruta del archivo guardado no es válida.", 400)
    db.session.delete(document)
    db.session.commit()
    target.unlink(missing_ok=True)
    return jsonify({"mensaje": "Archivo eliminado de la solicitud."})


@bp.get("/solicitudes")
@require_auth
def listar_solicitudes():
    rows = (db.session.query(SolicitudBeca).filter(SolicitudBeca.estado != "borrador")
            .order_by(SolicitudBeca.fecha_solicitud.desc()).all())
    return jsonify([solicitud_json(row, include_student=True) for row in rows])


@bp.patch("/solicitudes/<int:application_id>")
@require_auth
def actualizar_solicitud(application_id):
    row = db.session.get(SolicitudBeca, application_id)
    if not row:
        return error("Solicitud no encontrada.", 404)
    payload = body()
    if not payload or payload.get("estado") not in ALLOWED_STATES:
        return error("Indique un estado válido.", 400)
    observation = payload.get("observaciones_admin")
    if observation is not None and (not isinstance(observation, str) or len(observation) > 2000):
        return error("Las observaciones deben ser texto de hasta 2000 caracteres.", 400)
    row.estado = payload["estado"]
    row.observaciones_admin = observation.strip() or None if isinstance(observation, str) else None
    db.session.commit()
    return jsonify(solicitud_json(row))
