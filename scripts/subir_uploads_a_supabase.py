"""Copia los archivos de UPLOAD_FOLDER al bucket de Supabase Storage.

Úsalo una sola vez si ya tienes documentos guardados en disco local antes de
pasar a STORAGE_BACKEND=supabase. Los nombres se conservan, así que las rutas
guardadas en la base de datos siguen siendo válidas. Los archivos que ya
existen en el bucket se omiten.

    python scripts/subir_uploads_a_supabase.py
"""
import mimetypes
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import Config  # noqa: E402
from storage import SupabaseStorage  # noqa: E402


class _Upload:
    def __init__(self, path):
        self.stream = path.open("rb")
        self.mimetype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def main():
    if not (Config.SUPABASE_URL and Config.SUPABASE_SERVICE_ROLE_KEY):
        raise SystemExit("Define SUPABASE_URL y SUPABASE_SERVICE_ROLE_KEY en .env.")
    root = Path(Config.UPLOAD_FOLDER).resolve()
    if not root.is_dir():
        raise SystemExit(f"No existe la carpeta {root}.")
    storage = SupabaseStorage(Config.SUPABASE_URL, Config.SUPABASE_SERVICE_ROLE_KEY, Config.SUPABASE_BUCKET)
    uploaded = skipped = 0
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        name = path.relative_to(root).as_posix()
        upload = _Upload(path)
        try:
            storage.save(name, upload, upload.mimetype)
            uploaded += 1
            print(f"subido   {name}")
        except requests.HTTPError as exc:
            response = exc.response
            # Supabase responde 400 con {"statusCode":"409","error":"Duplicate"}.
            if response is not None and (response.status_code == 409 or "Duplicate" in response.text):
                skipped += 1
                print(f"omitido  {name} (ya existe)")
            else:
                raise
        finally:
            upload.stream.close()
    print(f"Listo: {uploaded} subidos, {skipped} omitidos.")


if __name__ == "__main__":
    main()
