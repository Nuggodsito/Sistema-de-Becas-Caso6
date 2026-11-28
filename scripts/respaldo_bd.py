"""Genera un respaldo con fecha de la base de datos (HU-49).

    python scripts/respaldo_bd.py                 # -> respaldos/respaldo_AAAAMMDD_HHMMSS.sql
    python scripts/respaldo_bd.py --carpeta D:/mis-respaldos

Usa DATABASE_URL del .env. El archivo tiene datos personales y hashes de
contraseñas: guárdalo en un lugar privado (respaldos/ está en .gitignore).
"""
import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from respaldo import generar_respaldo  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--carpeta", type=Path, default=BACKEND_DIR / "respaldos")
    args = parser.parse_args()
    app = create_app()
    with app.app_context():
        nombre, contenido, filas = generar_respaldo()
    args.carpeta.mkdir(parents=True, exist_ok=True)
    destino = args.carpeta / nombre
    destino.write_text(contenido, encoding="utf-8")
    print(f"Respaldo guardado en {destino}")
    print(f"{sum(filas.values())} filas en {len(filas)} tablas.")


if __name__ == "__main__":
    main()
