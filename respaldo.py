"""Respaldo de la base de datos en un archivo .sql (HU-49).

El respaldo contiene solo los DATOS (INSERT de cada tabla, en orden de llaves
foráneas) y el ajuste de los contadores de id. La ESTRUCTURA sale de
db/esquema_completo.sql. Para recuperar la información:

    python scripts/restaurar_respaldo.py respaldos/respaldo_AAAAMMDD_HHMMSS.sql

que crea las tablas en una base vacía y luego carga los datos.

Los archivos de documentos (Supabase Storage) no están en la base: se
respaldan aparte desde el panel de Supabase si hace falta.
"""
import json
from datetime import date, datetime, time, timezone
from decimal import Decimal

from sqlalchemy import Integer, select

from extensions import db


def literal(value):
    """Convierte un valor de Python en un literal SQL de PostgreSQL."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float, Decimal)):
        return str(value)
    if isinstance(value, (datetime, date, time)):
        value = value.isoformat()
    elif isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    else:
        value = str(value)
    # Con standard_conforming_strings activo, solo hay que duplicar la comilla.
    return "'" + value.replace("'", "''") + "'"


def _quote(name):
    return '"' + name.replace('"', '""') + '"'


def _serial_id(table):
    column = table.columns.get("id")
    return column is not None and column.primary_key and isinstance(column.type, Integer)


def generar_respaldo(session=None, fecha=None):
    """Devuelve (nombre_de_archivo, contenido_sql, filas_por_tabla)."""
    session = session or db.session
    fecha = fecha or datetime.now(timezone.utc)
    lines = [
        "-- Respaldo de datos del Sistema de Becas",
        f"-- Generado: {fecha.isoformat(timespec='seconds')}",
        "-- Estructura: db/esquema_completo.sql. Restaurar con scripts/restaurar_respaldo.py",
        "SET standard_conforming_strings = on;",
        "SET client_encoding = 'UTF8';",
        "",
    ]
    counts = {}
    for table in db.metadata.sorted_tables:
        columns = [column.name for column in table.columns]
        order = list(table.primary_key.columns) or list(table.columns)
        rows = session.execute(select(table).order_by(*order)).all()
        counts[table.name] = len(rows)
        lines.append(f"-- {table.name}: {len(rows)} filas")
        column_list = ", ".join(_quote(name) for name in columns)
        for row in rows:
            values = ", ".join(literal(value) for value in row)
            lines.append(f"INSERT INTO {_quote(table.name)} ({column_list}) VALUES ({values});")
        lines.append("")
    lines.append("-- Contadores de id: que los registros nuevos no choquen con los restaurados.")
    for table in db.metadata.sorted_tables:
        if _serial_id(table):
            name = _quote(table.name)
            lines.append(
                f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {name}), 1), (SELECT MAX(id) FROM {name}) IS NOT NULL);"
            )
    filename = f"respaldo_{fecha.strftime('%Y%m%d_%H%M%S')}.sql"
    return filename, "\n".join(lines) + "\n", counts
