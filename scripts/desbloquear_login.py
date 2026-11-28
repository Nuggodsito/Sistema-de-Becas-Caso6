"""Quita los bloqueos de inicio de sesión (HU-48), útil al probar.

    python scripts/desbloquear_login.py            # todos los bloqueos
    python scripts/desbloquear_login.py --ver      # solo mostrarlos
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app  # noqa: E402
from extensions import db  # noqa: E402
from models import IntentoLogin  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ver", action="store_true", help="Solo listar, sin borrar")
    args = parser.parse_args()
    app = create_app()
    with app.app_context():
        filas = db.session.query(IntentoLogin).order_by(IntentoLogin.ultimo_intento.desc()).all()
        for fila in filas:
            print(f"{fila.identificador}: {fila.intentos_fallidos} fallos, bloqueado hasta {fila.bloqueado_hasta} (UTC)")
        if not args.ver:
            for fila in filas:
                db.session.delete(fila)
            db.session.commit()
            print(f"Se quitaron {len(filas)} registros de intentos.")


if __name__ == "__main__":
    main()
