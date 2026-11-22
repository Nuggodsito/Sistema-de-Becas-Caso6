"""Almacenamiento de archivos subidos (documentos y certificaciones).

Dos backends con la misma interfaz:

- ``local``: guarda en ``UPLOAD_FOLDER`` (desarrollo y pruebas).
- ``supabase``: guarda en un bucket privado de Supabase Storage. Necesario en
  Vercel, donde el disco es de solo lectura y no persiste entre ejecuciones.

Se elige con ``STORAGE_BACKEND``; si no se define, se usa ``supabase`` cuando
existen ``SUPABASE_URL`` y ``SUPABASE_SERVICE_ROLE_KEY`` y ``local`` en otro caso.
La base de datos solo guarda el nombre del objeto (por ejemplo ``<uuid>.pdf``).
"""
import io
import logging
from pathlib import Path
from urllib.parse import quote

import requests
from flask import current_app, send_file

logger = logging.getLogger(__name__)
TIMEOUT_SECONDS = 30


def is_valid_name(name):
    """Rechaza rutas absolutas o que intenten salir del almacenamiento."""
    if not isinstance(name, str) or not name or "\\" in name:
        return False
    # Segmentos vacíos ("/x", "a//b"), "." o ".." no se admiten.
    return all(part not in ("", ".", "..") for part in name.split("/"))


class LocalStorage:
    def __init__(self, root):
        self.root = Path(root).resolve()

    def _path(self, name):
        if not is_valid_name(name):
            return None
        path = (self.root / name).resolve()
        return path if self.root in path.parents else None

    def save(self, name, upload, content_type=None):
        path = self._path(name)
        if path is None:
            raise ValueError("Nombre de archivo inválido.")
        path.parent.mkdir(parents=True, exist_ok=True)
        upload.stream.seek(0)
        upload.save(path)

    def read(self, name):
        path = self._path(name)
        if path is None or not path.is_file():
            return None
        return path.read_bytes()

    def delete(self, name):
        path = self._path(name)
        if path is not None:
            path.unlink(missing_ok=True)


class SupabaseStorage:
    def __init__(self, url, key, bucket):
        self.base = f"{url.rstrip('/')}/storage/v1/object"
        self.bucket = bucket
        self.headers = {"Authorization": f"Bearer {key}", "apikey": key}

    def _url(self, name):
        if not is_valid_name(name):
            raise ValueError("Nombre de archivo inválido.")
        return f"{self.base}/{quote(self.bucket)}/{quote(name)}"

    def save(self, name, upload, content_type=None):
        upload.stream.seek(0)
        response = requests.post(
            self._url(name),
            data=upload.stream.read(),
            headers={**self.headers,
                     "Content-Type": content_type or upload.mimetype or "application/octet-stream",
                     "x-upsert": "false"},
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()

    def read(self, name):
        if not is_valid_name(name):
            return None
        response = requests.get(self._url(name), headers=self.headers, timeout=TIMEOUT_SECONDS)
        # Supabase responde 400 u 404 cuando el objeto no existe.
        if response.status_code in (400, 404):
            return None
        response.raise_for_status()
        return response.content

    def delete(self, name):
        if not is_valid_name(name):
            return
        response = requests.delete(
            f"{self.base}/{quote(self.bucket)}",
            json={"prefixes": [name]},
            headers=self.headers,
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()


def get_storage():
    config = current_app.config
    backend = (config.get("STORAGE_BACKEND") or "").lower()
    if not backend:
        has_supabase = config.get("SUPABASE_URL") and config.get("SUPABASE_SERVICE_ROLE_KEY")
        backend = "supabase" if has_supabase else "local"
    if backend == "supabase":
        if not (config.get("SUPABASE_URL") and config.get("SUPABASE_SERVICE_ROLE_KEY")):
            raise RuntimeError("STORAGE_BACKEND=supabase requiere SUPABASE_URL y SUPABASE_SERVICE_ROLE_KEY.")
        return SupabaseStorage(config["SUPABASE_URL"], config["SUPABASE_SERVICE_ROLE_KEY"],
                               config.get("SUPABASE_BUCKET") or "documentos")
    return LocalStorage(config["UPLOAD_FOLDER"])


def save_upload(name, upload, content_type=None):
    get_storage().save(name, upload, content_type)


def delete_file(name):
    """Borrado de mejor esfuerzo: un fallo no debe deshacer una operación ya confirmada."""
    if not name:
        return
    try:
        get_storage().delete(name)
    except Exception:  # noqa: BLE001 - se registra y se continúa
        logger.exception("No se pudo eliminar el archivo %s del almacenamiento.", name)


def send_stored_file(name, mimetype, download_name, as_attachment):
    """Devuelve la respuesta con el archivo, o ``None`` si no existe."""
    data = get_storage().read(name)
    if data is None:
        return None
    response = send_file(io.BytesIO(data), mimetype=mimetype, as_attachment=as_attachment,
                         download_name=download_name)
    response.headers["Cache-Control"] = "private, no-store"
    return response
