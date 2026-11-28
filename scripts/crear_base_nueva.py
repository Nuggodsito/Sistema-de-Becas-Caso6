"""Prepara una base de Supabase NUEVA y VACÍA para el Sistema de Becas.

1. Crea las tablas con db/esquema_completo.sql (incluye RLS activado).
2. Carga los catálogos desde los CSV exportados de la base original.
3. Comprueba que cada columna de los modelos existe en la base.
4. Crea un admin Senior, un admin Junior y un estudiante de prueba, y guarda
   sus contraseñas en el archivo indicado (fuera de los repositorios).

Se niega a ejecutarse si alguna de las tablas ya existe, para no tocar datos.

    python scripts/crear_base_nueva.py --csv-dir .. --usuarios ..\\..\\usuarios-prueba.txt
"""
import argparse
import csv
import secrets
import string
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import inspect, text  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

from app import create_app  # noqa: E402
from extensions import db  # noqa: E402
from models import Administrador, CentroAtencion, CuentaEstudiante, Estudiante  # noqa: E402
from routes.auth import normalize_student_identifier, valid_student_identifier  # noqa: E402

CATALOGOS = [
    # (tabla, archivo CSV, columnas booleanas)
    ("centros_educativos", "centros_educativos_rows.csv", set()),
    ("centros_atencion", "centros_atencion_rows.csv", {"activo"}),
    ("tipos_beca", "tipos_beca_rows.csv", set()),
    ("tipos_documento", "tipos_documento_rows.csv", set()),
]
CENTRO_PRUEBA = "planta_central"


def generar_contrasena(longitud=14):
    alfabeto = string.ascii_letters + string.digits
    while True:
        valor = "".join(secrets.choice(alfabeto) for _ in range(longitud))
        if any(c.isdigit() for c in valor) and any(c.isupper() for c in valor) and any(c.islower() for c in valor):
            return valor


def crear_esquema(conn):
    existentes = set(inspect(conn).get_table_names(schema="public"))
    esperadas = set(db.metadata.tables)
    choque = existentes & esperadas
    if choque:
        raise SystemExit(f"La base no está vacía (ya existen: {', '.join(sorted(choque))}). No se cambió nada.")
    sql = (BACKEND_DIR / "db" / "esquema_completo.sql").read_text(encoding="utf-8")
    conn.exec_driver_sql(sql)
    print(f"Tablas creadas: {len(esperadas)}")


def cargar_catalogos(conn, csv_dir):
    faltan = [archivo for _, archivo, _ in CATALOGOS if not (csv_dir / archivo).is_file()]
    if faltan:
        raise SystemExit(f"Faltan CSV de catálogos en {csv_dir}: {', '.join(faltan)}")
    for tabla, archivo, booleanas in CATALOGOS:
        with (csv_dir / archivo).open(encoding="utf-8-sig", newline="") as fh:
            filas = list(csv.DictReader(fh))
        for fila in filas:
            for columna in booleanas:
                fila[columna] = fila[columna].strip().lower() == "true"
            fila["id"] = int(fila["id"])
        columnas = list(filas[0])
        conn.execute(
            text(f"INSERT INTO {tabla} ({', '.join(columnas)}) VALUES ({', '.join(':' + c for c in columnas)})"),
            filas,
        )
        # Los ids vienen del CSV: se mueve la secuencia para que los nuevos no choquen.
        conn.execute(text(f"SELECT setval(pg_get_serial_sequence('{tabla}', 'id'), (SELECT MAX(id) FROM {tabla}))"))
        print(f"{tabla}: {len(filas)} filas")


def verificar_modelos(conn):
    inspector = inspect(conn)
    problemas = []
    for nombre, tabla in db.metadata.tables.items():
        columnas_db = {c["name"] for c in inspector.get_columns(nombre)}
        problemas += [f"{nombre}.{c.name}" for c in tabla.columns if c.name not in columnas_db]
        rls = conn.execute(text("SELECT relrowsecurity FROM pg_class WHERE oid = to_regclass(:t)"),
                           {"t": f"public.{nombre}"}).scalar()
        if not rls:
            problemas.append(f"{nombre}: RLS desactivado")
    if problemas:
        raise SystemExit("La base no coincide con los modelos: " + ", ".join(problemas))
    print(f"Verificación: las {len(db.metadata.tables)} tablas coinciden con los modelos y tienen RLS activado.")


def crear_usuarios():
    centro = db.session.query(CentroAtencion).filter_by(codigo=CENTRO_PRUEBA).one()
    usuarios = {
        "senior": ("senior_prueba", generar_contrasena()),
        "junior": ("junior_prueba", generar_contrasena()),
        "estudiante": ("estudiante.prueba@becas.test", generar_contrasena()),
    }
    cedula = normalize_student_identifier("8-888-8888")
    existentes = {a.usuario: a for a in db.session.query(Administrador).filter(
        Administrador.usuario.in_([usuarios["senior"][0], usuarios["junior"][0]]))}
    cuenta = db.session.query(CuentaEstudiante).filter_by(correo=usuarios["estudiante"][0]).first()
    if existentes or cuenta:
        # Ya existen: solo se les asigna una contraseña nueva.
        if len(existentes) != 2 or not cuenta:
            raise SystemExit("Los usuarios de prueba existen solo en parte; revísalos a mano.")
        existentes[usuarios["senior"][0]].contrasena_hash = generate_password_hash(usuarios["senior"][1])
        existentes[usuarios["junior"][0]].contrasena_hash = generate_password_hash(usuarios["junior"][1])
        cuenta.contrasena_hash = generate_password_hash(usuarios["estudiante"][1])
        db.session.commit()
        print("Usuarios de prueba ya existían: se generaron contraseñas nuevas.")
        return centro, cedula, usuarios
    db.session.add_all([
        Administrador(usuario=usuarios["senior"][0], correo="senior.prueba@becas.test",
                      contrasena_hash=generate_password_hash(usuarios["senior"][1]),
                      nombre_completo="Senior de Prueba", rol="senior",
                      centro_atencion_id=centro.id, alcance="provincia"),
        Administrador(usuario=usuarios["junior"][0], correo="junior.prueba@becas.test",
                      contrasena_hash=generate_password_hash(usuarios["junior"][1]),
                      nombre_completo="Junior de Prueba", rol="junior",
                      centro_atencion_id=centro.id, alcance="centro"),
    ])
    assert valid_student_identifier(cedula)
    estudiante = Estudiante(cedula=cedula, nombre="Estudiante", apellido="De Prueba",
                            correo=usuarios["estudiante"][0], telefono="60000000",
                            provincia=centro.provincia, centro_atencion_id=centro.id)
    db.session.add(estudiante)
    db.session.flush()
    db.session.add(CuentaEstudiante(estudiante_id=estudiante.id, correo=usuarios["estudiante"][0],
                                    contrasena_hash=generate_password_hash(usuarios["estudiante"][1])))
    db.session.commit()
    return centro, cedula, usuarios


def guardar_usuarios(ruta, centro, cedula, usuarios):
    senior, junior, estudiante = usuarios["senior"], usuarios["junior"], usuarios["estudiante"]
    ruta.write_text(
        "USUARIOS DE PRUEBA - Sistema de Becas (NO subir a GitHub)\n"
        "Se entra por login.html; en 'usuario' va el usuario o el correo.\n\n"
        f"Admin Senior\n  usuario:    {senior[0]}\n  contraseña: {senior[1]}\n"
        f"  centro:     {centro.nombre} (alcance: provincia)\n\n"
        f"Admin Junior\n  usuario:    {junior[0]}\n  contraseña: {junior[1]}\n"
        f"  centro:     {centro.nombre} (alcance: centro)\n\n"
        f"Estudiante\n  usuario:    {estudiante[0]}\n  contraseña: {estudiante[1]}\n"
        f"  cédula:     {cedula}\n",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--csv-dir", type=Path, default=BACKEND_DIR / "db" / "catalogos", help="Carpeta con los CSV de catálogos")
    parser.add_argument("--usuarios", type=Path, required=True, help="Archivo donde guardar los usuarios de prueba")
    parser.add_argument("--solo-usuarios", action="store_true",
                        help="No crear tablas: solo crear o renovar las contraseñas de los usuarios de prueba")
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        if not args.solo_usuarios:
            with db.engine.begin() as conn:
                crear_esquema(conn)
                cargar_catalogos(conn, args.csv_dir.resolve())
                verificar_modelos(conn)
        centro, cedula, usuarios = crear_usuarios()
        guardar_usuarios(args.usuarios.resolve(), centro, cedula, usuarios)
    print(f"Usuarios de prueba guardados en {args.usuarios.resolve()}")


if __name__ == "__main__":
    main()
