import io
import tempfile
import unittest
from datetime import date, datetime, timedelta
from werkzeug.security import generate_password_hash

from app import create_app
from extensions import db
from models import (Administrador, AusenciaAdministrador, Beca, CentroAtencion,
                    CuentaEstudiante, Documento, Estudiante, HistorialAsignacionSolicitud,
                    RegistroAuditoria, SolicitudBeca, TipoBeca, TipoDocumento)
from api import issue_token
from review_workflow import bogota_now, process_due_absences


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    TOKEN_TTL_SECONDS = 3600
    FRONTEND_ORIGIN = "http://localhost:8000"


class SolicitudRoutesTest(unittest.TestCase):
    def setUp(self):
        self.uploads = tempfile.TemporaryDirectory()
        TestConfig.UPLOAD_FOLDER = self.uploads.name
        self.app = create_app(TestConfig)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()
        self.center = CentroAtencion(
            codigo="test-centre", nombre="Centro de prueba", provincia="panama",
            tipo="agencia_regional",
        )
        db.session.add(self.center)
        db.session.commit()
        self.scholarship_type = TipoBeca(nombre="Beca de prueba")
        self.identification_type = TipoDocumento(nombre="Identificación del estudiante")
        db.session.add_all([
            self.scholarship_type,
            self.identification_type,
            TipoDocumento(nombre="Foto carné"),
            TipoDocumento(nombre="Boletín de calificaciones"),
        ])
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()
        self.uploads.cleanup()

    def create_student(self, suffix):
        email = f"student-{suffix}@example.test"
        student = Estudiante(
            cedula=f"TEST-{suffix}",
            nombre="Estudiante",
            apellido="Prueba",
            correo=email,
            telefono="60000000",
            centro_atencion_id=self.center.id,
            provincia="panama",
        )
        db.session.add(student)
        db.session.flush()
        account = CuentaEstudiante(
            estudiante_id=student.id,
            correo=email,
            contrasena_hash="not-used",
        )
        db.session.add(account)
        db.session.commit()
        token = issue_token(account, "student")
        return student.id, {"Authorization": f"Bearer {token}"}

    def create_admin_headers(self, role="junior", suffix="test-admin"):
        admin = Administrador(
            usuario=suffix,
            contrasena_hash="not-used",
            nombre_completo="Administrador de prueba",
            rol=role,
            centro_atencion_id=self.center.id,
            alcance="centro",
        )
        db.session.add(admin)
        db.session.commit()
        return {"Authorization": f"Bearer {issue_token(admin)}"}

    def create_draft(self, headers, program="concurso_primaria", extra=None):
        payload = {
            "estudiante": {
                "programa_solicitado": program,
                "programa_campos": extra or {},
            }
        }
        return self.client.post(
            "/estudiante/solicitudes/borradores",
            json=payload,
            headers=headers,
        )

    def test_partial_draft_can_be_resumed_without_losing_program_fields(self):
        _, headers = self.create_student("draft")
        created = self.create_draft(
            headers,
            extra={"detalle_logro": "Olimpiada escolar", "campo_especifico": "conservar"},
        )
        self.assertEqual(created.status_code, 201)
        application_id = created.json["id"]

        updated = self.client.put(
            f"/estudiante/solicitudes/{application_id}",
            json={
                "parcial": True,
                "estudiante": {
                    "programa_campos": {"detalle_convocatoria": "Convocatoria 2026"},
                },
            },
            headers=headers,
        )
        self.assertEqual(updated.status_code, 200, updated.json)
        self.assertEqual(updated.json["estado"], "borrador")
        self.assertEqual(updated.json["datos"]["programa_campos"]["detalle_logro"], "Olimpiada escolar")
        self.assertEqual(updated.json["datos"]["programa_campos"]["detalle_convocatoria"], "Convocatoria 2026")
        self.assertEqual(updated.json["datos"]["programa_campos"]["campo_especifico"], "conservar")

        incomplete_final_update = self.client.put(
            f"/estudiante/solicitudes/{application_id}",
            json={"parcial": False, "estudiante": {}},
            headers=headers,
        )
        self.assertEqual(incomplete_final_update.status_code, 400)

        history = self.client.get("/estudiante/solicitudes", headers=headers)
        self.assertEqual([row["id"] for row in history.json], [application_id])

    def test_rejected_application_allows_a_new_request(self):
        student_id, headers = self.create_student("reapply")
        created = self.create_draft(headers)
        self.assertEqual(created.status_code, 201)
        row = db.session.get(SolicitudBeca, created.json["id"])
        admin_headers = self.create_admin_headers(role="senior")
        admin = db.session.query(Administrador).filter_by(usuario="test-admin").one()
        row.estado = "pendiente_aprobacion"
        row.senior_asignado_id = admin.id
        db.session.commit()
        rejected = self.client.patch(
            f"/solicitudes/{row.id}",
            json={"estado": "rechazada", "observaciones_admin": "No cumple los requisitos."},
            headers=admin_headers,
        )
        self.assertEqual(rejected.status_code, 200, rejected.json)
        new_request = self.create_draft(headers, program="pase_u")
        self.assertEqual(new_request.status_code, 201, new_request.json)
        self.assertEqual(new_request.json["estudiante_id"], student_id)

    def test_any_non_rejected_request_blocks_another(self):
        _, headers = self.create_student("blocked")
        self.assertEqual(self.create_draft(headers).status_code, 201)
        duplicate = self.create_draft(headers, program="pase_u")
        self.assertEqual(duplicate.status_code, 409)
        self.assertIn("solicitud", duplicate.json["error"])

    def test_active_scholarship_blocks_creation_and_submission_and_is_in_profile(self):
        student_id, headers = self.create_student("active")
        draft = self.create_draft(headers)
        self.assertEqual(draft.status_code, 201)
        db.session.add(Beca(
            estudiante_id=student_id,
            tipo_beca_id=self.scholarship_type.id,
            fecha_otorgamiento=date.today(),
            estado="activa",
        ))
        db.session.commit()

        profile = self.client.get("/estudiante/perfil", headers=headers)
        self.assertEqual(profile.status_code, 200)
        self.assertTrue(profile.json["beca_activa"])
        send = self.client.post(
            f"/estudiante/solicitudes/{draft.json['id']}/enviar",
            json={},
            headers=headers,
        )
        self.assertEqual(send.status_code, 409)

        another_id, another_headers = self.create_student("active-create")
        db.session.add(Beca(
            estudiante_id=another_id,
            tipo_beca_id=self.scholarship_type.id,
            fecha_otorgamiento=date.today(),
            estado="activa",
        ))
        db.session.commit()
        creation = self.create_draft(another_headers)
        self.assertEqual(creation.status_code, 409)

    def test_student_cannot_edit_or_remove_another_students_application_documents(self):
        _, owner_headers = self.create_student("owner")
        _, other_headers = self.create_student("other")
        created = self.create_draft(owner_headers)
        application_id = created.json["id"]
        document = Documento(
            estudiante_id=created.json["estudiante_id"],
            solicitud_id=application_id,
            tipo_documento_id=self.identification_type.id,
            ruta_archivo="existing-upload.pdf",
        )
        db.session.add(document)
        db.session.commit()

        other_history = self.client.get("/estudiante/solicitudes", headers=other_headers)
        self.assertEqual(other_history.json, [])
        edit = self.client.put(
            f"/estudiante/solicitudes/{application_id}",
            json={"parcial": True, "estudiante": {"programa_campos": {}}},
            headers=other_headers,
        )
        self.assertEqual(edit.status_code, 404)
        upload = self.client.post(
            f"/estudiante/solicitudes/{application_id}/documentos",
            headers=other_headers,
        )
        self.assertEqual(upload.status_code, 404)
        delete = self.client.delete(
            f"/estudiante/solicitudes/{application_id}/documentos/{document.id}",
            headers=other_headers,
        )
        self.assertEqual(delete.status_code, 404)
        self.assertIsNotNone(db.session.get(Documento, document.id))

    def test_send_requires_complete_profile_and_required_documents(self):
        _, headers = self.create_student("send")
        created = self.create_draft(headers, program="concurso_primaria")
        application_id = created.json["id"]
        form = {
            "cedula": "8-123-4567",
            "nombre": "Estudiante",
            "apellido": "Prueba",
            "correo": "student-send@example.test",
            "telefono": "60000000",
            "fecha_nacimiento": "2000-01-01",
            "sexo": "femenino",
            "tipo_identificacion": "cedula",
            "nacionalidad": "panamena",
            "nivel_educativo": "primaria",
            "programa_solicitado": "concurso_primaria",
            "provincia": "panama",
            "centro_atencion_id": self.center.id,
            "centro_educativo": "Escuela de prueba",
            "tipo_centro": "publica",
            "promedio_academico": "4.5",
            "tiene_discapacidad": False,
            "es_extranjero": False,
        }
        saved = self.client.put(
            f"/estudiante/solicitudes/{application_id}",
            json={"parcial": False, "estudiante": form},
            headers=headers,
        )
        self.assertEqual(saved.status_code, 200, saved.json)

        missing_documents = self.client.post(
            f"/estudiante/solicitudes/{application_id}/enviar",
            json={},
            headers=headers,
        )
        self.assertEqual(missing_documents.status_code, 400)
        self.assertIn("documentos", missing_documents.json["error"])

        for name in (
            "Identificación del estudiante",
            "Foto carné",
            "Boletín de calificaciones",
        ):
            document_type = db.session.query(TipoDocumento).filter_by(nombre=name).one()
            response = self.client.post(
                f"/estudiante/solicitudes/{application_id}/documentos",
                data={
                    "tipo_documento_id": str(document_type.id),
                    "archivo": (io.BytesIO(b"%PDF-1.4 test file"), "../../upload.pdf"),
                },
                headers=headers,
                content_type="multipart/form-data",
            )
            self.assertEqual(response.status_code, 201, response.json)
            self.assertNotIn("..", response.json["ruta_archivo"])

        sent = self.client.post(
            f"/estudiante/solicitudes/{application_id}/enviar",
            json={},
            headers=headers,
        )
        self.assertEqual(sent.status_code, 200, sent.json)
        self.assertEqual(sent.json["estado"], "en_revision")
        # Sprint 10: una solicitud nueva no se asigna sola; la asigna un Senior.
        self.assertIsNone(db.session.get(SolicitudBeca, application_id).junior_asignado_id)

    def test_senior_approval_creates_active_scholarship_for_payments(self):
        student_id, _ = self.create_student("approved-scholarship")
        senior_headers = self.create_admin_headers(role="senior", suffix="senior-approves")
        senior_id = db.session.query(Administrador).filter_by(usuario="senior-approves").one().id
        application = SolicitudBeca(
            estudiante_id=student_id,
            senior_asignado_id=senior_id,
            programa_solicitado="concurso_primaria",
            convocatoria="convocatoria-aprobada",
            estado="pendiente_aprobacion",
            datos={},
        )
        db.session.add(application)
        db.session.commit()

        approved = self.client.patch(
            f"/solicitudes/{application.id}",
            json={"estado": "aprobada"},
            headers=senior_headers,
        )

        self.assertEqual(approved.status_code, 200, approved.json)
        scholarship = db.session.query(Beca).filter_by(solicitud_id=application.id).one()
        self.assertEqual(scholarship.estado, "activa")
        self.assertEqual(scholarship.estudiante_id, student_id)
        self.assertEqual(scholarship.tipo_beca.nombre, "Concurso General — Primaria")
        self.assertEqual(approved.json["beca"]["id"], scholarship.id)

        payments = self.client.get("/pagos/gestion", headers=senior_headers)
        self.assertEqual(payments.status_code, 200, payments.json)
        visible = [row for row in payments.json["becas_activas"]
                   if row["estudiante"]["id"] == student_id]
        self.assertEqual(len(visible), 1)
        self.assertEqual(visible[0]["beca"]["id"], scholarship.id)

    def test_senior_cannot_approve_if_student_already_has_active_scholarship(self):
        student_id, _ = self.create_student("already-awarded")
        senior_headers = self.create_admin_headers(role="senior", suffix="senior-duplicate-award")
        senior_id = db.session.query(Administrador).filter_by(usuario="senior-duplicate-award").one().id
        db.session.add(Beca(
            estudiante_id=student_id,
            tipo_beca_id=self.scholarship_type.id,
            fecha_otorgamiento=bogota_now().date(),
            estado="activa",
        ))
        application = SolicitudBeca(
            estudiante_id=student_id,
            senior_asignado_id=senior_id,
            programa_solicitado="concurso_primaria",
            convocatoria="convocatoria-duplicate",
            estado="pendiente_aprobacion",
            datos={},
        )
        db.session.add(application)
        db.session.commit()

        rejected = self.client.patch(
            f"/solicitudes/{application.id}",
            json={"estado": "aprobada"},
            headers=senior_headers,
        )

        self.assertEqual(rejected.status_code, 409)
        db.session.refresh(application)
        self.assertEqual(application.estado, "pendiente_aprobacion")
        self.assertEqual(db.session.query(Beca).filter_by(estudiante_id=student_id, estado="activa").count(), 1)

    def test_vacation_reassigns_open_work_and_keeps_reviewer_read_only(self):
        absent_junior = Administrador(
            usuario="junior-away", contrasena_hash=generate_password_hash("test-password"), rol="junior",
            centro_atencion_id=self.center.id, alcance="centro",
        )
        replacement = Administrador(
            usuario="junior-cover", contrasena_hash="not-used", rol="junior",
            centro_atencion_id=self.center.id, alcance="centro",
        )
        senior = Administrador(
            usuario="senior-manager", contrasena_hash="not-used", rol="senior",
            centro_atencion_id=self.center.id, alcance="centro",
        )
        student_id, junior_headers = self.create_student("vacation")
        db.session.add_all([absent_junior, replacement, senior])
        db.session.flush()
        application = SolicitudBeca(
            estudiante_id=student_id,
            programa_solicitado="concurso_primaria",
            convocatoria="vigente",
            estado="en_revision",
            junior_asignado_id=absent_junior.id,
        )
        db.session.add(application)
        db.session.commit()
        junior_headers = {"Authorization": f"Bearer {issue_token(absent_junior)}"}
        senior_headers = {"Authorization": f"Bearer {issue_token(senior)}"}

        today = bogota_now().date().isoformat()
        response = self.client.post(
            f"/administradores/{absent_junior.id}/vacaciones",
            json={"fecha_inicio": today, "fecha_fin": today},
            headers=senior_headers,
        )

        self.assertEqual(response.status_code, 201, response.json)
        db.session.refresh(application)
        self.assertEqual(application.junior_asignado_id, replacement.id)
        self.assertEqual(
            db.session.query(HistorialAsignacionSolicitud).filter_by(
                solicitud_id=application.id, rol_revisor="junior", accion="reasignacion",
            ).count(),
            1,
        )
        login = self.client.post("/auth/login", json={
            "usuario": "junior-away", "contrasena": "test-password",
        })
        self.assertEqual(login.status_code, 200)
        self.assertTrue(login.json["usuario"]["acceso_limitado"])

        blocked = self.client.patch(
            f"/solicitudes/{application.id}",
            json={"estado": "en_revision"},
            headers=junior_headers,
        )
        self.assertEqual(blocked.status_code, 403)
        self.assertIn("vacaciones", blocked.json["error"])

    def test_vacation_is_processed_even_if_api_was_unused_until_after_it_ended(self):
        absent_junior = Administrador(
            usuario="junior-overdue", contrasena_hash="not-used", rol="junior",
            centro_atencion_id=self.center.id, alcance="centro",
        )
        replacement = Administrador(
            usuario="junior-overdue-cover", contrasena_hash="not-used", rol="junior",
            centro_atencion_id=self.center.id, alcance="centro",
        )
        senior = Administrador(
            usuario="senior-overdue", contrasena_hash="not-used", rol="senior",
            centro_atencion_id=self.center.id, alcance="centro",
        )
        student_id, _ = self.create_student("overdue-vacation")
        db.session.add_all([absent_junior, replacement, senior])
        db.session.flush()
        application = SolicitudBeca(
            estudiante_id=student_id,
            programa_solicitado="concurso_primaria",
            convocatoria="ausencia-vencida",
            estado="en_revision",
            junior_asignado_id=absent_junior.id,
        )
        today = bogota_now().date()
        absence = AusenciaAdministrador(
            administrador=absent_junior,
            creado_por=senior,
            fecha_inicio=today - timedelta(days=2),
            fecha_fin=today - timedelta(days=1),
        )
        db.session.add_all([application, absence])
        db.session.commit()

        process_due_absences()

        db.session.refresh(application)
        db.session.refresh(absence)
        self.assertEqual(application.junior_asignado_id, replacement.id)
        self.assertIsNotNone(absence.procesada_inicio_at)
        self.assertEqual(
            db.session.query(HistorialAsignacionSolicitud).filter_by(
                solicitud_id=application.id, rol_revisor="junior", accion="reasignacion",
            ).count(),
            1,
        )

    def test_inactive_administrator_cannot_log_in(self):
        admin = Administrador(
            usuario="inactive-admin", contrasena_hash=generate_password_hash("test-password"), activo=False,
            rol="junior", centro_atencion_id=self.center.id,
        )
        db.session.add(admin)
        db.session.commit()

        response = self.client.post("/auth/login", json={
            "usuario": "inactive-admin", "contrasena": "test-password",
        })

        self.assertEqual(response.status_code, 403)

    def test_junior_dashboard_shows_own_active_work_from_any_center(self):
        junior_headers = self.create_admin_headers(suffix="dashboard-junior")
        junior = db.session.query(Administrador).filter_by(usuario="dashboard-junior").one()
        self.create_admin_headers(suffix="dashboard-other")
        other_junior = db.session.query(Administrador).filter_by(usuario="dashboard-other").one()

        students = [
            db.session.get(Estudiante, self.create_student(f"summary-{index}")[0])
            for index in range(5)
        ]
        other_center = CentroAtencion(
            codigo="other-dashboard-centre",
            nombre="Otro centro",
            provincia="chiriqui",
            tipo="agencia_regional",
        )
        db.session.add(other_center)
        db.session.flush()
        foreign_student = Estudiante(
            cedula="TEST-FOREIGN",
            nombre="Otro",
            apellido="Centro",
            correo="foreign-dashboard@example.test",
            telefono="60000000",
            centro_atencion_id=other_center.id,
            provincia="chiriqui",
        )
        db.session.add(foreign_student)
        db.session.flush()

        cases = [
            SolicitudBeca(
                estudiante_id=students[0].id, junior_asignado_id=junior.id,
                programa_solicitado="concurso_primaria", convocatoria="2026",
                estado="en_revision", fecha_solicitud=datetime(2026, 1, 1),
            ),
            SolicitudBeca(
                estudiante_id=students[1].id, junior_asignado_id=junior.id,
                programa_solicitado="concurso_primaria", convocatoria="2026",
                estado="requiere_cambios", fecha_solicitud=datetime(2026, 1, 2),
            ),
            SolicitudBeca(
                estudiante_id=students[2].id, junior_asignado_id=junior.id,
                programa_solicitado="concurso_primaria", convocatoria="2026",
                estado="pendiente_aprobacion", fecha_solicitud=datetime(2026, 1, 3),
            ),
            SolicitudBeca(
                estudiante_id=students[3].id, junior_asignado_id=other_junior.id,
                programa_solicitado="concurso_primaria", convocatoria="2026",
                estado="en_revision", fecha_solicitud=datetime(2026, 1, 4),
            ),
            SolicitudBeca(
                estudiante_id=students[4].id, junior_asignado_id=junior.id,
                programa_solicitado="concurso_primaria", convocatoria="2026",
                estado="aprobada", fecha_solicitud=datetime(2026, 1, 5),
            ),
            SolicitudBeca(
                estudiante_id=foreign_student.id, junior_asignado_id=junior.id,
                programa_solicitado="concurso_primaria", convocatoria="2026",
                estado="en_revision", fecha_solicitud=datetime(2026, 1, 6),
            ),
        ]
        db.session.add_all(cases)
        db.session.flush()
        db.session.add(HistorialAsignacionSolicitud(
            solicitud_id=cases[0].id,
            rol_revisor="junior",
            accion="reasignacion",
            revisor_nuevo_id=junior.id,
            motivo="Vacaciones programadas: ausencia #1",
        ))
        db.session.add_all([
            RegistroAuditoria(
                administrador_id=junior.id,
                administrador_usuario=junior.usuario,
                administrador_rol="junior",
                centro_atencion_id=self.center.id,
                accion="edicion",
                modulo="Solicitudes",
                registro_tipo="SolicitudBeca",
                registro_id=str(cases[0].id),
                beneficiario="Estudiante Prueba",
                ruta="/solicitudes/1",
                metodo_http="PATCH",
            ),
            RegistroAuditoria(
                administrador_id=other_junior.id,
                administrador_usuario=other_junior.usuario,
                administrador_rol="junior",
                centro_atencion_id=self.center.id,
                accion="edicion",
                modulo="Solicitudes",
                registro_tipo="SolicitudBeca",
                registro_id=str(cases[3].id),
                beneficiario="Otro estudiante",
                ruta="/solicitudes/4",
                metodo_http="PATCH",
            ),
        ])
        db.session.commit()

        response = self.client.get("/solicitudes/resumen-junior", headers=junior_headers)

        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(response.json["conteos"], {
            # Sprint 10: el centro ya no limita; cuenta también la del otro centro.
            "pendientes_revision": 2,
            "devueltas_estudiante": 1,
            "enviadas_senior": 1,
            "reasignadas_vacaciones": 1,
        })
        self.assertEqual(
            [row["id"] for row in response.json["solicitudes"]],
            [cases[0].id, cases[1].id, cases[2].id, cases[5].id],
        )
        self.assertEqual(
            [row["registro_id"] for row in response.json["actividad"]],
            [str(cases[0].id)],
        )

        senior_headers = self.create_admin_headers(role="senior", suffix="dashboard-senior")
        forbidden = self.client.get("/solicitudes/resumen-junior", headers=senior_headers)
        self.assertEqual(forbidden.status_code, 403)


if __name__ == "__main__":
    unittest.main()
