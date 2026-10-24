import unittest

from werkzeug.security import generate_password_hash

from app import create_app
from extensions import db
from models import Administrador, CuentaEstudiante, Estudiante
from routes.estudiantes import validate_student_payload


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    TOKEN_TTL_SECONDS = 3600
    FRONTEND_ORIGIN = "http://localhost:8000"


class AuthAndProvinceTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def test_administrator_can_log_in_with_email(self):
        db.session.add(Administrador(
            usuario="becas-admin",
            correo="admin@example.test",
            contrasena_hash=generate_password_hash("test-password"),
        ))
        db.session.commit()

        response = self.client.post("/auth/login", json={
            "usuario": "ADMIN@example.test",
            "contrasena": "test-password",
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["rol"], "admin_junior")

    def test_student_can_log_in_with_email_or_cedula(self):
        student = Estudiante(
            cedula="8-123-1234",
            nombre="Ana",
            apellido="Prueba",
            correo="ana@example.test",
        )
        db.session.add(student)
        db.session.flush()
        db.session.add(CuentaEstudiante(
            estudiante_id=student.id,
            correo="ana@example.test",
            contrasena_hash=generate_password_hash("test-password"),
        ))
        db.session.commit()

        for identifier in ("ana@example.test", "8-123-1234"):
            with self.subTest(identifier=identifier):
                response = self.client.post("/auth/login", json={
                    "usuario": identifier,
                    "contrasena": "test-password",
                })
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json["rol"], "student")

    def test_student_province_must_be_a_supported_code(self):
        values, validation_error = validate_student_payload(
            {"provincia": "panama"},
            require_complete=False,
        )
        self.assertIsNone(validation_error)
        self.assertEqual(values["provincia"], "panama")

        values, validation_error = validate_student_payload(
            {"provincia": "panama_sur"},
            require_complete=False,
        )
        self.assertIsNone(values)
        self.assertIsNotNone(validation_error)
