from mimetypes import guess_type
from pathlib import PurePosixPath
from uuid import uuid4

from flask import Blueprint, current_app, g, jsonify, request
from werkzeug.utils import secure_filename

from api import admin_can_access_student, document_json, error, require_auth, require_admin_role
from extensions import db
from models import Documento, Estudiante, TipoDocumento
from storage import delete_file, is_valid_name, save_upload, send_stored_file

bp = Blueprint("documentos", __name__)
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg"}
CONTENT_TYPES = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}


def max_upload_mb():
    return current_app.config.get("MAX_UPLOAD_MB", 4)


def validate_upload(upload):
    if not upload or not upload.filename:
        return None, error("Se requiere un archivo en el campo 'archivo'.", 400)
    filename = secure_filename(upload.filename)
    if not filename or "." not in filename or filename.rsplit(".", 1)[1].lower() not in ALLOWED_EXTENSIONS:
        return None, error("Formato no permitido. Usa PDF, PNG, JPG o JPEG.", 400)
    extension = filename.rsplit(".", 1)[1].lower()
    upload.stream.seek(0, 2)
    file_size = upload.stream.tell()
    upload.stream.seek(0)
    if file_size > max_upload_mb() * 1024 * 1024:
        return None, error(f"El archivo supera el límite de {max_upload_mb()} MB.", 413)
    signature = upload.stream.read(8)
    upload.stream.seek(0)
    valid_signature = (
        extension == "pdf" and signature.startswith(b"%PDF-")
        or extension == "png" and signature.startswith(b"\x89PNG\r\n\x1a\n")
        or extension in {"jpg", "jpeg"} and signature.startswith(b"\xff\xd8\xff")
    )
    if not valid_signature:
        return None, error("El contenido del archivo no coincide con su extensión.", 400)
    return extension, None


def store_upload(upload, extension):
    """Guarda el archivo validado con un nombre aleatorio y devuelve ese nombre."""
    stored_name = f"{uuid4().hex}.{extension}"
    save_upload(stored_name, upload, CONTENT_TYPES.get(extension))
    return stored_name


def student_in_admin_scope(student):
    return student is not None and admin_can_access_student(student)


@bp.get("/tipos-documento")
def tipos():
    return jsonify([{"id": t.id, "nombre": t.nombre} for t in db.session.query(TipoDocumento).order_by(TipoDocumento.nombre).all()])


@bp.post("/documentos")
@require_auth
def crear():
    upload = request.files.get("archivo")
    student_id = request.form.get("estudiante_id", type=int)
    type_id = request.form.get("tipo_documento_id", type=int)
    extension, upload_error = validate_upload(upload)
    if upload_error:
        return upload_error
    if student_id is None or type_id is None:
        return error("estudiante_id y tipo_documento_id son requeridos como enteros.", 400)
    student = db.session.get(Estudiante, student_id)
    if not student:
        return error("Estudiante no encontrado.", 404)
    if not student_in_admin_scope(student):
        return error("No tienes acceso a estudiantes de otro centro o provincia.", 403)
    if not db.session.get(TipoDocumento, type_id):
        return error("Tipo de documento no encontrado.", 400)
    stored_name = store_upload(upload, extension)
    doc = Documento(estudiante_id=student_id, tipo_documento_id=type_id, ruta_archivo=stored_name)
    try:
        db.session.add(doc)
        db.session.commit()
    except Exception:
        db.session.rollback()
        delete_file(stored_name)
        raise
    return jsonify(document_json(doc)), 201


@bp.put("/documentos/<int:document_id>")
@require_auth
def reemplazar(document_id):
    doc = db.session.get(Documento, document_id)
    if not doc:
        return error("Documento no encontrado.", 404)
    if not student_in_admin_scope(db.session.get(Estudiante, doc.estudiante_id)):
        return error("No tienes acceso a documentos de otro centro o provincia.", 403)
    if (g.auth_claims.get("admin_role") == "junior"
            and doc.solicitud_id is not None
            and doc.solicitud
            and doc.solicitud.junior_asignado_id != g.auth_claims.get("admin_id")):
        return error("Esta solicitud está asignada a otro administrador Junior.", 403)
    upload = request.files.get("archivo")
    extension, upload_error = validate_upload(upload)
    if upload_error:
        return upload_error

    old_name = doc.ruta_archivo
    if not is_valid_name(old_name):
        return error("La ruta del documento guardado no es válida.", 400)
    stored_name = store_upload(upload, extension)
    doc.ruta_archivo = stored_name
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        delete_file(stored_name)
        raise
    delete_file(old_name)
    return jsonify(document_json(doc))


@bp.delete("/documentos/<int:document_id>")
@require_auth
def eliminar(document_id):
    doc = db.session.get(Documento, document_id)
    if not doc:
        return error("Documento no encontrado.", 404)
    if not student_in_admin_scope(db.session.get(Estudiante, doc.estudiante_id)):
        return error("No tienes acceso a documentos de otro centro o provincia.", 403)
    stored_name = doc.ruta_archivo
    if not is_valid_name(stored_name):
        return error("La ruta del documento guardado no es válida.", 400)
    db.session.delete(doc)
    db.session.commit()
    delete_file(stored_name)
    return jsonify({"mensaje": "Documento eliminado correctamente."})


@bp.patch("/documentos/<int:document_id>/estado")
@require_admin_role("junior")
def estado(document_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get("estado") != "verificado":
        return error("estado debe ser 'verificado'.", 400)
    doc = db.session.get(Documento, document_id)
    if not doc:
        return error("Documento no encontrado.", 404)
    if not student_in_admin_scope(db.session.get(Estudiante, doc.estudiante_id)):
        return error("No tienes acceso a documentos de otro centro o provincia.", 403)
    if (doc.solicitud_id is not None and doc.solicitud
            and doc.solicitud.junior_asignado_id != g.auth_claims.get("admin_id")):
        return error("Esta solicitud está asignada a otro administrador Junior.", 403)
    doc.estado = "verificado"
    db.session.commit()
    return jsonify(document_json(doc))


@bp.get("/estudiantes/<int:student_id>/documentos")
@require_auth
def estudiante(student_id):
    student = db.session.get(Estudiante, student_id)
    if not student:
        return error("Estudiante no encontrado.", 404)
    if not student_in_admin_scope(student):
        return error("No tienes acceso a documentos de otro centro o provincia.", 403)
    rows = db.session.query(Documento).filter_by(estudiante_id=student_id).order_by(Documento.id).all()
    return jsonify([document_json(d) for d in rows])


@bp.get("/documentos/<int:document_id>/archivo")
@require_auth
def archivo(document_id):
    doc = db.session.get(Documento, document_id)
    if not doc:
        return error("Documento no encontrado.", 404)
    if not student_in_admin_scope(db.session.get(Estudiante, doc.estudiante_id)):
        return error("No tienes acceso a documentos de otro centro o provincia.", 403)
    if (g.auth_claims.get("admin_role") == "junior"
            and doc.solicitud_id is not None
            and doc.solicitud
            and doc.solicitud.junior_asignado_id != g.auth_claims.get("admin_id")):
        return error("Esta solicitud está asignada a otro administrador Junior.", 403)
    response = None
    if is_valid_name(doc.ruta_archivo):
        name = PurePosixPath(doc.ruta_archivo).name
        mime_type = guess_type(name)[0] or "application/octet-stream"
        suffix = PurePosixPath(name).suffix.lower() or ".bin"
        response = send_stored_file(doc.ruta_archivo, mime_type, f"documento-{doc.id}{suffix}", as_attachment=False)
    if response is None:
        return error("El archivo no existe en el almacenamiento.", 404)
    return response
