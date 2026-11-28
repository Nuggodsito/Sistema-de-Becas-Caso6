import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

ON_VERCEL = bool(os.getenv("VERCEL"))


def _database_url():
    url = os.getenv("DATABASE_URL")
    # SQLAlchemy 2 no acepta el esquema antiguo "postgres://", y desde 2.1 el
    # driver por defecto de "postgresql://" es psycopg 3. Se fija psycopg2,
    # que es el que instala requirements.txt.
    for scheme in ("postgres://", "postgresql://"):
        if url and url.startswith(scheme):
            return "postgresql+psycopg2://" + url[len(scheme):]
    return url


class Config:
    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Conexiones a la base: se reutilizan mientras la función de Vercel siga
    # encendida (antes se abría una nueva en cada petición: +60-80 ms). Un pool
    # pequeño basta porque el pooler de Supabase (puerto 6543) reparte las
    # conexiones reales; pre_ping descarta las que el pooler ya cerró.
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 240,
        **({"pool_size": 2, "max_overflow": 3} if ON_VERCEL else {}),
    }
    SECRET_KEY = os.getenv("SECRET_KEY", "")
    TOKEN_TTL_SECONDS = int(os.getenv("TOKEN_TTL_SECONDS", "3600"))

    # Archivos: "local" (disco) o "supabase" (Supabase Storage). Ver storage.py.
    STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "")
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", str(BASE_DIR / "uploads"))
    SUPABASE_URL = os.getenv("SUPABASE_URL", "")
    SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    SUPABASE_BUCKET = os.getenv("SUPABASE_BUCKET", "documentos")

    # Vercel rechaza peticiones de más de 4.5 MB, por eso el límite es 4 MB.
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "4"))
    # Archivo más el sobre multipart/form-data.
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024 + 512 * 1024

    # HU-48: bloqueo del inicio de sesión tras intentos fallidos seguidos.
    LOGIN_MAX_INTENTOS = int(os.getenv("LOGIN_MAX_INTENTOS", "5"))
    LOGIN_BLOQUEO_MINUTOS = int(os.getenv("LOGIN_BLOQUEO_MINUTOS", "15"))

    # Uno o varios orígenes separados por comas.
    FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:8000")
