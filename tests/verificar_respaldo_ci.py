"""HU-49 en el CI: genera un respaldo de robot-test, lo restaura en una base
vacía (robot-restore) y comprueba que cada tabla tenga las mismas filas.

Solo corre contra PostgreSQL local con esos dos nombres de base: nunca contra
Supabase ni otra base compartida.
"""
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

import psycopg2

BACKEND = Path(__file__).resolve().parents[1]
origen = os.environ.get("DATABASE_URL", "")
partes = urlparse(origen)
if partes.hostname not in {"localhost", "127.0.0.1"} or unquote(partes.path.lstrip("/")) != "robot-test":
    raise SystemExit("Solo se verifica contra robot-test en localhost.")
plano = origen.replace("postgresql+psycopg2://", "postgresql://")
destino = plano.rsplit("/", 1)[0] + "/robot-restore"

admin = psycopg2.connect(plano.rsplit("/", 1)[0] + "/postgres")
admin.autocommit = True
with admin.cursor() as cur:
    cur.execute('DROP DATABASE IF EXISTS "robot-restore"')
    cur.execute('CREATE DATABASE "robot-restore"')

carpeta = BACKEND / "results" / "respaldo"
subprocess.run([sys.executable, "scripts/respaldo_bd.py", "--carpeta", str(carpeta)], cwd=BACKEND, check=True)
archivo = max(carpeta.glob("respaldo_*.sql"), key=lambda p: p.stat().st_mtime)
subprocess.run([sys.executable, "scripts/restaurar_respaldo.py", str(archivo)], cwd=BACKEND, check=True,
               env={**os.environ, "DATABASE_URL": destino})


def conteos(url):
    with psycopg2.connect(url) as conn, conn.cursor() as cur:
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' "
                    "AND table_type = 'BASE TABLE' ORDER BY 1")
        tablas = [fila[0] for fila in cur.fetchall()]
        resultado = {}
        for tabla in tablas:
            cur.execute(f'SELECT COUNT(*) FROM "{tabla}"')
            resultado[tabla] = cur.fetchone()[0]
        return resultado


antes, despues = conteos(plano), conteos(destino)
diferencias = {t: (antes.get(t), despues.get(t)) for t in set(antes) | set(despues) if antes.get(t) != despues.get(t)}
if diferencias:
    raise SystemExit(f"La restauración no coincide: {diferencias}")
print(f"Respaldo {archivo.name} restaurado en una base vacía: {sum(antes.values())} filas en {len(antes)} tablas, idénticas.")
