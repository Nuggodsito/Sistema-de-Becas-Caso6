import unittest

from werkzeug.security import generate_password_hash

from api import issue_token
from app import create_app
from extensions import db
from models import Administrador, CentroAtencion, RegistroAuditoria


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    TOKEN_TTL_SECONDS = 3600
    FRONTEND_ORIGIN = "http://localhost:8000"


class AuditRoutesTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()
        self.office = CentroAtencion(
            codigo="audit-office", nombre="Oficina auditoria", provincia="panama",
            tipo="agencia_regional",
        )
        self.other_office = CentroAtencion(
            codigo="other-office", nombre="Otra oficina", provincia="chiriqui",
            tipo="agencia_regional",
        )
        db.session.add_all([self.office, self.other_office])
        db.session.flush()
        self.senior = self._admin("audit-senior", "senior", self.office)
        self.junior = self._admin("audit-junior", "junior", self.office)
        self.other_senior = self._admin("other-senior", "senior", self.other_office)
        db.session.commit()
        self.senior_headers = self._headers(self.senior)
        self.junior_headers = self._headers(self.junior)
        self.other_senior_headers = self._headers(self.other_senior)

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def _admin(self, username, role, office):
        admin = Administrador(
            usuario=username,
            correo=f"{username}@example.test",
            contrasena_hash=generate_password_hash("test-password"),
            nombre_completo=username.title(),
            rol=role,
            centro_atencion=office,
            alcance="centro",
        )
        db.session.add(admin)
        db.session.flush()
        return admin

    @staticmethod
    def _headers(admin):
        return {"Authorization": f"Bearer {issue_token(admin)}"}

    def test_senior_reads_audit_records_from_every_office_including_self(self):
        self.client.post("/auth/login", json={
            "usuario": "audit-senior", "contrasena": "test-password",
        }, headers={"User-Agent": "Audit test browser"})
        junior_login = self.client.post("/auth/login", json={
            "usuario": "audit-junior", "contrasena": "test-password",
        })
        self.assertEqual(junior_login.status_code, 200)
        changed = self.client.patch(
            f"/administradores/{self.junior.id}/activo",
            json={"activo": False},
            headers={**self.senior_headers, "User-Agent": "Audit test browser"},
        )
        self.assertEqual(changed.status_code, 200, changed.json)

        other_login = self.client.post("/auth/login", json={
            "usuario": "other-senior", "contrasena": "test-password",
        })
        self.assertEqual(other_login.status_code, 200)

        response = self.client.get("/auditoria", headers=self.senior_headers)

        self.assertEqual(response.status_code, 200, response.json)
        # Sprint 10: la auditoría ya no se separa por oficina (incluye al Senior de otra).
        self.assertEqual(response.json["total"], 4)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertCountEqual(
            [admin["id"] for admin in response.json["administradores"]],
            [self.senior.id, self.junior.id, self.other_senior.id],
        )
        records = response.json["registros"]
        login_record = next(row for row in records if row["administrador"]["id"] == self.senior.id
                            and row["accion"] == "inicio_sesion")
        junior_record = next(row for row in records if row["administrador"]["id"] == self.junior.id)
        edit_record = next(row for row in records if row["accion"] == "edicion")
        self.assertEqual(login_record["administrador"]["id"], self.senior.id)
        self.assertEqual(login_record["accion"], "inicio_sesion")
        self.assertEqual(junior_record["accion"], "inicio_sesion")
        self.assertEqual(edit_record["accion"], "edicion")
        self.assertEqual(edit_record["registro"]["id"], str(self.junior.id))
        self.assertEqual(edit_record["valores_anteriores"]["activo"], True)
        self.assertEqual(edit_record["valores_nuevos"]["activo"], False)
        self.assertEqual(edit_record["direccion_ip"], "127.0.0.1")
        self.assertEqual(edit_record["navegador"], "Audit test browser")
        self.assertNotIn("contrasena_hash", str(response.json))

    def test_audit_records_cannot_be_updated_or_deleted(self):
        self.client.post("/auth/login", json={
            "usuario": "audit-senior", "contrasena": "test-password",
        })
        record = db.session.query(RegistroAuditoria).one()

        with self.app.test_request_context("/auditoria", method="DELETE"):
            record.accion = "eliminacion"
            with self.assertRaisesRegex(RuntimeError, "solo lectura"):
                db.session.flush()
            db.session.rollback()

    def test_audit_filters_by_admin_action_date_and_beneficiary(self):
        self.client.post("/auth/login", json={
            "usuario": "audit-senior", "contrasena": "test-password",
        })
        db.session.add(RegistroAuditoria(
            administrador_id=self.junior.id,
            administrador_usuario=self.junior.usuario,
            administrador_nombre=self.junior.nombre_completo,
            administrador_rol=self.junior.rol,
            centro_atencion_id=self.office.id,
            accion="edicion",
            modulo="Estudiantes",
            registro_tipo="Estudiante",
            beneficiario_id=24,
            beneficiario="Ana Ejemplo · 8-123-1234",
            ruta="/estudiantes/24",
            metodo_http="PUT",
        ))
        db.session.commit()

        response = self.client.get(
            "/auditoria?administrador_id={}&accion=edicion&beneficiario=Ana&desde=2026-01-01"
            .format(self.junior.id),
            headers=self.senior_headers,
        )

        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(response.json["total"], 1)
        self.assertEqual(response.json["registros"][0]["beneficiario"]["id"], 24)

    def test_senior_can_export_filtered_pdf_and_export_is_audited(self):
        db.session.add(RegistroAuditoria(
            administrador_id=self.junior.id,
            administrador_usuario=self.junior.usuario,
            administrador_nombre=self.junior.nombre_completo,
            administrador_rol=self.junior.rol,
            centro_atencion_id=self.office.id,
            accion="edicion",
            modulo="Estudiantes",
            registro_tipo="Estudiante",
            registro_id="24",
            beneficiario_id=24,
            beneficiario="Ana Ejemplo",
            valores_anteriores={
                "activo": True,
                "contrasena_hash": "must-not-appear-in-pdf",
                "numero_cuenta": "123456789",
            },
            valores_nuevos={"activo": False},
            direccion_ip="127.0.0.1",
            navegador="Audit PDF test",
            ruta="/estudiantes/24",
            metodo_http="PATCH",
        ))
        db.session.commit()

        view_response = self.client.get(
            "/auditoria?accion=edicion&beneficiario=Ana",
            headers=self.senior_headers,
        )
        self.assertEqual(view_response.status_code, 200)
        safe_values = view_response.json["registros"][0]["valores_anteriores"]
        self.assertEqual(safe_values, {"activo": True})

        response = self.client.get(
            "/auditoria/exportar?accion=edicion&beneficiario=Ana",
            headers=self.senior_headers,
        )

        self.assertEqual(response.status_code, 200, response.data[:300])
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertIn("attachment", response.headers["Content-Disposition"])
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertTrue(response.data.startswith(b"%PDF"))
        self.assertNotIn(b"must-not-appear-in-pdf", response.data)
        export_record = RegistroAuditoria.query.filter_by(accion="exportacion").one()
        self.assertEqual(export_record.administrador_id, self.senior.id)
        self.assertEqual(export_record.centro_atencion_id, self.office.id)
        self.assertEqual(export_record.valores_nuevos, {
            "filtros": {"accion": "edicion", "beneficiario": "Ana"},
            "total_registros": 1,
        })

    def test_pdf_export_rejects_more_than_the_record_limit(self):
        for index in range(501):
            db.session.add(RegistroAuditoria(
                administrador_usuario=self.junior.usuario,
                administrador_rol=self.junior.rol,
                centro_atencion_id=self.office.id,
                accion="edicion",
                modulo="Estudiantes",
                registro_tipo="Estudiante",
                registro_id=str(index),
                ruta="/estudiantes",
                metodo_http="PATCH",
            ))
        db.session.commit()

        response = self.client.get("/auditoria/exportar", headers=self.senior_headers)

        self.assertEqual(response.status_code, 413)
        self.assertIn("500 registros", response.json["error"])
        self.assertEqual(RegistroAuditoria.query.filter_by(accion="exportacion").count(), 0)

    def test_junior_cannot_read_or_change_audit_records(self):
        response = self.client.get("/auditoria", headers=self.junior_headers)
        self.assertEqual(response.status_code, 403)
        export_response = self.client.get(
            "/auditoria/exportar", headers=self.junior_headers,
        )
        self.assertEqual(export_response.status_code, 403)

        for method in (self.client.post, self.client.put, self.client.patch, self.client.delete):
            with self.subTest(method=method.__name__):
                response = method("/auditoria", headers=self.senior_headers)
                self.assertEqual(response.status_code, 405)

    def test_invalid_date_filter_is_rejected(self):
        response = self.client.get(
            "/auditoria?desde=no-es-fecha",
            headers=self.senior_headers,
        )
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
