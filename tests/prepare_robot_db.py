"""Rebuild the disposable PostgreSQL database used by the CI Robot suite.

This deliberately refuses remote hosts and any database other than robot-test.
It must never be pointed at Supabase or another shared environment.
"""
import os
from pathlib import Path
import sys
from urllib.parse import unquote, urlparse

# Running this file by path puts tests/ on sys.path; add the backend root so app/models resolve.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

raw_url = os.environ.get("DATABASE_URL", "")
parsed = urlparse(raw_url)
database_name = unquote(parsed.path.lstrip("/"))
allowed_hosts = {"localhost", "127.0.0.1"}
if parsed.scheme not in {"postgres", "postgresql", "postgresql+psycopg2"}:
    raise SystemExit("Refusing database reset: CI requires a local PostgreSQL URL.")
if parsed.hostname not in allowed_hosts or database_name != "robot-test":
    raise SystemExit("Refusing database reset: host must be localhost and database must be robot-test.")

from werkzeug.security import generate_password_hash
from app import app
from extensions import db
from models import (Administrador, Beca, CentroAtencion, CuentaBancariaEstudiante,
                    CuentaEstudiante, Documento, Estudiante, SolicitudBeca, TipoBeca, TipoDocumento)
from datetime import date

admin_password = os.environ.get("ROBOT_ADMIN_PASSWORD", "robot-ci-admin-password")
student_password = os.environ.get("ROBOT_STUDENT_PASSWORD", "robot-ci-student-password")
with app.app_context():
    db.drop_all()
    db.create_all()

    center = CentroAtencion(codigo="robot-ci", nombre="Oficina Robot CI",
                            provincia="Panamá", tipo="direccion_provincial")
    db.session.add(center)
    db.session.flush()

    senior = Administrador(usuario="robot-senior", correo="robot-senior@example.test",
        nombre_completo="Robot Senior", contrasena_hash=generate_password_hash(admin_password),
        rol="senior", centro_atencion_id=center.id, alcance="centro")
    juniors = [Administrador(usuario=f"robot-junior-{letter}",
        correo=f"robot-junior-{letter}@example.test", nombre_completo=f"Robot Junior {letter.upper()}",
        contrasena_hash=generate_password_hash("robot-ci-junior-password"), rol="junior",
        centro_atencion_id=center.id, alcance="centro") for letter in ("a", "b", "c")]
    students = [Estudiante(cedula=f"8-999-100{i}", nombre="Robot", apellido=f"Student {i}",
        correo=f"robot-student-{i}@example.test", provincia="Panamá", centro_atencion_id=center.id)
        for i in (1, 2, 3)]
    scholarship_type = TipoBeca(nombre="Beca CI")
    db.session.add_all([senior, *juniors, *students, scholarship_type])
    db.session.flush()

    # Sprint 10: la revisión no depende de la sede. Senior, Junior y estudiante
    # en tres sedes distintas deben poder trabajar juntos.
    other_centers = [CentroAtencion(codigo=f"robot-ci-{name}", nombre=f"Oficina Robot {name}",
                                    provincia=name, tipo="agencia_regional") for name in ("chiriqui", "darien")]
    db.session.add_all(other_centers)
    db.session.flush()
    db.session.add_all([
        Administrador(usuario="robot-senior-b", correo="robot-senior-b@example.test", nombre_completo="Robot Senior B",
                      contrasena_hash=generate_password_hash(admin_password), rol="senior",
                      centro_atencion_id=other_centers[0].id, alcance="centro"),
        Administrador(usuario="robot-junior-d", correo="robot-junior-d@example.test", nombre_completo="Robot Junior D",
                      contrasena_hash=generate_password_hash("robot-ci-junior-password"), rol="junior",
                      centro_atencion_id=other_centers[1].id, alcance="centro"),
    ])
    lejano = Estudiante(cedula="8-999-1005", nombre="Robot", apellido="Student 5",
                        correo="robot-student-5@example.test", provincia="darien",
                        centro_atencion_id=other_centers[1].id)
    extranjero = Estudiante(cedula="E-8-1004", nombre="Robot", apellido="Extranjero",
                            correo="robot-student-4@example.test", provincia="Panamá",
                            centro_atencion_id=center.id, es_extranjero=True, anios_residencia=12)
    cert_type = TipoDocumento(nombre="Certificación migratoria")
    db.session.add_all([lejano, extranjero, cert_type])
    db.session.flush()
    db.session.add(SolicitudBeca(estudiante_id=lejano.id, programa_solicitado="deporte",
                                 convocatoria="robot-sin-asignar", estado="en_revision", datos={}))
    db.session.add(CuentaEstudiante(estudiante_id=extranjero.id, correo="robot-student-4@example.test",
                                    contrasena_hash=generate_password_hash(student_password)))
    db.session.add(Documento(estudiante_id=extranjero.id, tipo_documento_id=cert_type.id,
                             ruta_archivo="robot-certificado.pdf"))

    for student, convocatoria in zip(students[:2], ("robot-vacation", "robot-manual-reassignment")):
        db.session.add(SolicitudBeca(estudiante_id=student.id, senior_asignado_id=senior.id,
            junior_asignado_id=juniors[0].id, programa_solicitado="deporte",
            convocatoria=convocatoria, estado="en_revision", datos={}))

    scholarship = Beca(estudiante_id=students[2].id, tipo_beca_id=scholarship_type.id,
                       fecha_otorgamiento=date.today(), estado="activa")
    db.session.add(scholarship)
    db.session.add(CuentaEstudiante(estudiante_id=students[2].id,
        correo="robot-student-3@example.test", contrasena_hash=generate_password_hash(student_password)))
    db.session.commit()

print("Disposable robot-test PostgreSQL database rebuilt and seeded.")
