"""Create an isolated SQLite database for the local Robot API suite."""
import os

from werkzeug.security import generate_password_hash


database_url = os.environ.get("DATABASE_URL", "")
if not database_url.startswith("sqlite:") or "robot-test" not in database_url:
    raise SystemExit("Refusing to create tables: set DATABASE_URL to an isolated robot-test SQLite database.")

username = os.environ.get("ROBOT_ADMIN_USER", "robot-test")
password = os.environ.get("ROBOT_ADMIN_PASSWORD", "robot-test-password")
if not username or not password:
    raise SystemExit("ROBOT_ADMIN_USER and ROBOT_ADMIN_PASSWORD must be non-empty.")

from app import app  # noqa: E402
from extensions import db  # noqa: E402
from models import Administrador, TipoBeca, TipoDocumento, Universidad  # noqa: E402

with app.app_context():
    db.create_all()
    if not db.session.query(Administrador).filter_by(usuario=username).first():
        db.session.add(Administrador(
            usuario=username,
            contrasena_hash=generate_password_hash(password),
            nombre_completo="Robot Test",
        ))
    if not db.session.query(Universidad).first():
        db.session.add(Universidad(nombre="Universidad de prueba", tipo="publica"))
    if not db.session.query(TipoBeca).first():
        db.session.add(TipoBeca(nombre="Beca de prueba"))
    if not db.session.query(TipoDocumento).first():
        db.session.add(TipoDocumento(nombre="Documento de prueba"))
    db.session.commit()
print("Robot test database is ready.")
