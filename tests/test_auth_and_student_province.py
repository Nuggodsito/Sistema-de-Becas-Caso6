import io
import tempfile
import unittest

from werkzeug.security import generate_password_hash

from app import create_app
from extensions import db
from models import Administrador, CentroAtencion, CuentaEstudiante, Documento, Estudiante, TipoDocumento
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
        self.upload_directory = tempfile.TemporaryDirectory()
        self.app.config["UPLOAD_FOLDER"] = self.upload_directory.name
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()
        self.upload_directory.cleanup()

    def create_account_registration_center(self):
        center = CentroAtencion(
            codigo="TEST-CENTER",
            nombre="Centro de prueba",
            provincia="panama",
            tipo="regional",
        )
        db.session.add(center)
        db.session.commit()
        return center

    @staticmethod
    def account_registration_payload(cedula, center_id, **overrides):
        payload = {
            "cedula": cedula,
            "nombre": "Ana",
            "apellido": "Prueba",
            "correo": f"{cedula.replace('-', '').lower()}@example.test",
            "telefono": "61234567",
            "contrasena": "test-password",
            "centro_atencion_id": center_id,
        }
        payload.update(overrides)
        return payload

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

    def test_account_registration_accepts_allowed_document_prefixes(self):
        center = self.create_account_registration_center()
        for index, identifier in enumerate((
            "1-123-4567",
            "13-123-456",
            "PE-1234567",
            "pe7654321",
            "N-1234567",
            "AV-1234567",
        )):
            with self.subTest(identifier=identifier):
                payload = self.account_registration_payload(
                    identifier,
                    center.id,
                    correo=f"student-{index}@example.test",
                )
                response = self.client.post("/auth/registro-estudiante", json=payload)
                self.assertEqual(response.status_code, 201, response.json)

    def test_account_registration_rejects_unapproved_document_prefixes(self):
        center = self.create_account_registration_center()
        for identifier in ("14-123-4567", "X-1234567", "12345"):
            with self.subTest(identifier=identifier):
                payload = self.account_registration_payload(
                    identifier,
                    center.id,
                    correo=f"{identifier.replace('-', '')}@example.test",
                )
                response = self.client.post("/auth/registro-estudiante", json=payload)
                self.assertEqual(response.status_code, 400, response.json)

    def test_e_prefix_requires_more_than_ten_years_and_migration_certificate(self):
        center = self.create_account_registration_center()
        migration_type = TipoDocumento(nombre="Certificación migratoria")
        db.session.add(migration_type)
        db.session.commit()
        payload = self.account_registration_payload(
            "E-1234567",
            center.id,
            correo="e-resident@example.test",
            anios_residencia="10",
        )

        under_ten_years = self.client.post("/auth/registro-estudiante", json=payload)
        self.assertEqual(under_ten_years.status_code, 400, under_ten_years.json)

        payload["anios_residencia"] = "11"
        missing_certificate = self.client.post("/auth/registro-estudiante", json=payload)
        self.assertEqual(missing_certificate.status_code, 400, missing_certificate.json)

        payload["constancia_migratoria"] = (
            io.BytesIO(b"%PDF-1.4\nmigration certificate"),
            "certificacion.pdf",
        )
        with_certificate = self.client.post(
            "/auth/registro-estudiante",
            data=payload,
            content_type="multipart/form-data",
        )
        self.assertEqual(with_certificate.status_code, 201, with_certificate.json)
        student = db.session.get(Estudiante, with_certificate.json["estudiante_id"])
        self.assertEqual(student.anios_residencia, 11)
        self.assertTrue(student.es_extranjero)
        document = db.session.query(Documento).filter_by(estudiante_id=student.id).one()
        self.assertEqual(document.tipo_documento_id, migration_type.id)
        self.assertEqual(document.estado, "pendiente")

    def test_e_prefix_can_use_an_already_verified_migration_certificate(self):
        center = self.create_account_registration_center()
        migration_type = TipoDocumento(nombre="Certificación migratoria")
        student = Estudiante(
            cedula="E-1234567",
            nombre="Ana",
            apellido="Prueba",
            correo="verified-resident@example.test",
            centro_atencion_id=center.id,
            es_extranjero=True,
            nacionalidad="extranjera",
            anios_residencia=12,
        )
        db.session.add_all([migration_type, student])
        db.session.flush()
        db.session.add(Documento(
            estudiante_id=student.id,
            tipo_documento_id=migration_type.id,
            ruta_archivo="verified-migration.pdf",
            estado="verificado",
        ))
        db.session.commit()
        payload = self.account_registration_payload(
            "e-1234567",
            center.id,
            correo="verified-resident@example.test",
            anios_residencia="12",
        )

        response = self.client.post("/auth/registro-estudiante", json=payload)

        self.assertEqual(response.status_code, 201, response.json)
