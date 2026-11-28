"""Restaura un respaldo en una base de datos VACÍA (HU-49).

    python scripts/restaurar_respaldo.py respaldos/respaldo_AAAAMMDD_HHMMSS.sql

Usa DATABASE_URL (del .env o de la variable de entorno). Crea la estructura con
db/esquema_completo.sql y carga los datos, todo en una sola transacción: si
algo falla, la base queda vacía. Se niega a correr si la base ya tiene tablas,
para no mezclar ni pisar datos.
"""
import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import inspect, text  # noqa: E402

from app import create_app  # noqa: E402
from extensions import db  # noqa: E402


def restaurar(archivo):
    esquema = (BACKEND_DIR / "db" / "esquema_completo.sql").read_text(encoding="utf-8")
    datos = Path(archivo).read_text(encoding="utf-8")
    with db.engine.begin() as conn:
        existentes = set(inspect(conn).get_table_names(schema="public")) & set(db.metadata.tables)
        if existentes:
            raise SystemExit("La base no está vacía (ya existen: " + ", ".join(sorted(existentes))
                             + "). Restaura en una base nueva. No se cambió nada.")
        conn.exec_driver_sql(esquema)
        conn.exec_driver_sql(datos)
        return {name: conn.execute(text(f'SELECT COUNT(*) FROM "{name}"')).scalar()
                for name in db.metadata.tables}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archivo", type=Path)
    args = parser.parse_args()
    app = create_app()
    with app.app_context():
        filas = restaurar(args.archivo)
    print(f"Restaurado {args.archivo}: {sum(filas.values())} filas en {len(filas)} tablas.")
    for nombre, cantidad in sorted(filas.items()):
        print(f"  {nombre}: {cantidad}")


if __name__ == "__main__":
    main()
