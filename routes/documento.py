from pathlib import Path
from uuid import uuid4

from flask import Blueprint, current_app, jsonify, request
from werkzeug.utils import secure_filename

from api import document_json, error, require_auth
from extensions import db
from models import Documento, Estudiante, TipoDocumento

bp = Blueprint("documentos", __name__)
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg"}
MAX_FILE_SIZE = 10 * 1024 * 1024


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
    if file_size > MAX_FILE_SIZE:
        return None, error("El archivo supera el límite de 10 MB.", 413)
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


def safe_upload_path(filename):
    root = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    path = (root / filename).resolve()
    if root not in path.parents:
        return None
    return path


@bp.get("/tipos-documento")
@require_auth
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
    if not db.session.get(Estudiante, student_id):
        return error("Estudiante no encontrado.", 404)
    if not db.session.get(TipoDocumento, type_id):
        return error("Tipo de documento no encontrado.", 400)
    stored_name = f"{uuid4().hex}.{extension}"
    destination = Path(current_app.config["UPLOAD_FOLDER"]) / stored_name
    destination.parent.mkdir(parents=True, exist_ok=True)
    upload.save(destination)
    doc = Documento(estudiante_id=student_id, tipo_documento_id=type_id, ruta_archivo=stored_name)
    try:
        db.session.add(doc)
        db.session.commit()
    except Exception:
        db.session.rollback()
        destination.unlink(missing_ok=True)
        raise
    return jsonify(document_json(doc)), 201


@bp.put("/documentos/<int:document_id>")
@require_auth
def reemplazar(document_id):
    doc = db.session.get(Documento, document_id)
    if not doc:
        return error("Documento no encontrado.", 404)
    upload = request.files.get("archivo")
    extension, upload_error = validate_upload(upload)
    if upload_error:
        return upload_error

    old_path = safe_upload_path(doc.ruta_archivo)
    if old_path is None:
        return error("La ruta del documento guardado no es válida.", 400)
    stored_name = f"{uuid4().hex}.{extension}"
    new_path = safe_upload_path(stored_name)
    new_path.parent.mkdir(parents=True, exist_ok=True)
    upload.save(new_path)
    doc.ruta_archivo = stored_name
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        new_path.unlink(missing_ok=True)
        raise
    old_path.unlink(missing_ok=True)
    return jsonify(document_json(doc))


@bp.delete("/documentos/<int:document_id>")
@require_auth
def eliminar(document_id):
    doc = db.session.get(Documento, document_id)
    if not doc:
        return error("Documento no encontrado.", 404)
    path = safe_upload_path(doc.ruta_archivo)
    if path is None:
        return error("La ruta del documento guardado no es válida.", 400)
    db.session.delete(doc)
    db.session.commit()
    path.unlink(missing_ok=True)
    return jsonify({"mensaje": "Documento eliminado correctamente."})


@bp.patch("/documentos/<int:document_id>/estado")
@require_auth
def estado(document_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get("estado") != "verificado":
        return error("estado debe ser 'verificado'.", 400)
    doc = db.session.get(Documento, document_id)
    if not doc:
        return error("Documento no encontrado.", 404)
    doc.estado = "verificado"
    db.session.commit()
    return jsonify(document_json(doc))


@bp.get("/estudiantes/<int:student_id>/documentos")
@require_auth
def estudiante(student_id):
    if not db.session.get(Estudiante, student_id):
        return error("Estudiante no encontrado.", 404)
    rows = db.session.query(Documento).filter_by(estudiante_id=student_id).order_by(Documento.id).all()
    return jsonify([document_json(d) for d in rows])
