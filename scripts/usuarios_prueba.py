"""Crea o renueva los usuarios de prueba (2 Seniors, 3 Juniors, 3 estudiantes).

    python scripts/usuarios_prueba.py --usuarios ..\\usuarios-prueba.txt

Se puede correr varias veces: crea lo que falte y genera contraseñas nuevas
para estas cuentas (no toca otras cuentas). Además deja datos para probar:
- estudiante2 con una solicitud enviada y SIN asignar (para que un Senior la asigne);
- estudiante3 con prefijo E y su certificación migratoria pendiente (HU-45).
Los administradores están en sedes distintas a propósito: la sede ya no importa.
"""
import argparse
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from werkzeug.datastructures import FileStorage  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

from app import create_app  # noqa: E402
from extensions import db  # noqa: E402
from models import (Administrador, CentroAtencion, CuentaEstudiante, Documento, Estudiante,  # noqa: E402
                    IntentoLogin, SolicitudBeca, TipoDocumento)
from scripts.crear_base_nueva import generar_contrasena  # noqa: E402
from storage import save_upload  # noqa: E402

ADMINS = [
    # usuario, nombre, rol, código de centro
    ("senior_prueba", "Senior de Prueba", "senior", "planta_central"),
    ("senior_prueba2", "Senior de Prueba 2", "senior", "penonome"),
    ("junior_prueba", "Junior de Prueba", "junior", "planta_central"),
    ("junior_prueba2", "Junior de Prueba 2", "junior", "david"),
    ("junior_prueba3", "Junior de Prueba 3", "junior", "colon"),
]
ESTUDIANTES = [
    # correo, cédula, nombre, apellido, código de centro, extranjero
    ("estudiante.prueba@becas.test", "8-888-8888", "Estudiante", "De Prueba", "planta_central", False),
    ("estudiante2.prueba@becas.test", "8-777-1234", "Estudiante", "Con Solicitud", "chitre", False),
    ("estudiante3.prueba@becas.test", "E-8-777777", "Estudiante", "Extranjero", "san_miguelito", True),
]
PDF_PRUEBA = b"%PDF-1.4\n% Certificacion migratoria de prueba\n"


def centro(codigo):
    return db.session.query(CentroAtencion).filter_by(codigo=codigo).one()


def preparar_admins(claves):
    for usuario, nombre, rol, codigo in ADMINS:
        admin = db.session.query(Administrador).filter_by(usuario=usuario).first()
        if admin is None:
            admin = Administrador(usuario=usuario, rol=rol, alcance="centro", contrasena_hash="")
            db.session.add(admin)
        admin.nombre_completo = nombre
        admin.correo = usuario.replace("_", ".") + "@becas.test"
        admin.centro_atencion_id = centro(codigo).id
        admin.activo = True
        admin.contrasena_hash = generate_password_hash(claves[usuario])


def preparar_estudiantes(claves):
    cuentas = {}
    for correo, cedula, nombre, apellido, codigo, extranjero in ESTUDIANTES:
        cuenta = db.session.query(CuentaEstudiante).filter_by(correo=correo).first()
        if cuenta is None:
            sede = centro(codigo)
            estudiante = Estudiante(cedula=cedula, nombre=nombre, apellido=apellido, correo=correo,
                                    telefono="60000000", provincia=sede.provincia, centro_atencion_id=sede.id,
                                    es_extranjero=extranjero, anios_residencia=12 if extranjero else None)
            db.session.add(estudiante)
            db.session.flush()
            cuenta = CuentaEstudiante(estudiante_id=estudiante.id, correo=correo, contrasena_hash="")
            db.session.add(cuenta)
        cuenta.contrasena_hash = generate_password_hash(claves[correo])
        cuentas[correo] = cuenta
    db.session.flush()
    return cuentas


def preparar_datos(cuentas):
    con_solicitud = cuentas["estudiante2.prueba@becas.test"].estudiante_id
    if not db.session.query(SolicitudBeca).filter_by(estudiante_id=con_solicitud).first():
        db.session.add(SolicitudBeca(estudiante_id=con_solicitud, programa_solicitado="socioeconomico",
                                     convocatoria="Prueba Sprint 10", estado="en_revision",
                                     datos={"nota": "Solicitud de prueba creada por scripts/usuarios_prueba.py"}))
    extranjero = cuentas["estudiante3.prueba@becas.test"].estudiante_id
    tipo = db.session.query(TipoDocumento).filter_by(nombre="Certificación migratoria").one()
    if not db.session.query(Documento).filter_by(estudiante_id=extranjero, tipo_documento_id=tipo.id).first():
        nombre = "certificado-prueba-estudiante3.pdf"
        save_upload(nombre, FileStorage(stream=io.BytesIO(PDF_PRUEBA), filename=nombre,
                                        content_type="application/pdf"), "application/pdf")
        db.session.add(Documento(estudiante_id=extranjero, tipo_documento_id=tipo.id, ruta_archivo=nombre))


def guardar(ruta, claves):
    lineas = ["USUARIOS DE PRUEBA - Sistema de Becas (NO subir a GitHub)",
              "Se entra por login.html; en 'usuario' va el usuario o el correo.",
              "Los administradores están en sedes distintas: la sede ya no limita la revisión.", ""]
    for usuario, nombre, rol, codigo in ADMINS:
        lineas += [f"Admin {rol.title()} - {nombre} (sede: {centro(codigo).nombre})",
                   f"  usuario:    {usuario}", f"  contraseña: {claves[usuario]}", ""]
    notas = {"estudiante2.prueba@becas.test": "tiene una solicitud enviada SIN asignar",
             "estudiante3.prueba@becas.test": "prefijo E, certificación migratoria pendiente"}
    for correo, cedula, *_ in ESTUDIANTES:
        lineas += [f"Estudiante - cédula {cedula}" + (f" ({notas[correo]})" if correo in notas else ""),
                   f"  usuario:    {correo}", f"  contraseña: {claves[correo]}", ""]
    ruta.write_text("\n".join(lineas), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--usuarios", type=Path, required=True, help="Archivo donde guardar usuarios y contraseñas")
    args = parser.parse_args()
    claves = {usuario: generar_contrasena() for usuario, *_ in ADMINS}
    claves.update({correo: generar_contrasena() for correo, *_ in ESTUDIANTES})
    app = create_app()
    with app.app_context():
        preparar_admins(claves)
        cuentas = preparar_estudiantes(claves)
        preparar_datos(cuentas)
        db.session.query(IntentoLogin).delete()  # sin bloqueos pendientes al empezar a probar
        db.session.commit()
        guardar(args.usuarios.resolve(), claves)
    print(f"Listo: {len(ADMINS)} administradores y {len(ESTUDIANTES)} estudiantes. Ver {args.usuarios.resolve()}")


if __name__ == "__main__":
    main()
