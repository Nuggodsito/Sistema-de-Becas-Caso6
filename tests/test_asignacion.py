"""Reglas de asignación del Sprint 10: la revisión no depende del centro."""
import tempfile
import unittest

from werkzeug.security import generate_password_hash

from api import issue_token
from app import create_app
from extensions import db
from models import (Administrador, AusenciaAdministrador, CentroAtencion, CuentaEstudiante, Documento,
                    Estudiante, HistorialAsignacionSolicitud, SolicitudBeca, TipoBeca, TipoDocumento)
from review_workflow import bogota_now


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    TOKEN_TTL_SECONDS = 3600
    FRONTEND_ORIGIN = "http://localhost:8000"


class AsignacionSinCentroTest(unittest.TestCase):
    def setUp(self):
        self.uploads = tempfile.TemporaryDirectory()
        TestConfig.UPLOAD_FOLDER = self.uploads.name
        self.app = create_app(TestConfig)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()
        # Dos centros de provincias distintas: nadie comparte sede con el estudiante.
        self.centro_estudiante = CentroAtencion(codigo="guna", nombre="Guna Yala", provincia="guna_yala",
                                                tipo="direccion_comarcal")
        self.centro_admin = CentroAtencion(codigo="central", nombre="Planta Central", provincia="panama",
                                           tipo="sede_central")
        self.otro_centro = CentroAtencion(codigo="david", nombre="David", provincia="chiriqui",
                                          tipo="direccion_provincial")
        db.session.add_all([self.centro_estudiante, self.centro_admin, self.otro_centro,
                            TipoBeca(nombre="Concurso General — Primaria"),
                            TipoDocumento(nombre="Identificación del estudiante")])
        db.session.flush()
        self.senior_a = self._admin("senior-a", "senior", self.centro_admin)
        self.senior_b = self._admin("senior-b", "senior", self.otro_centro)
        self.junior_1 = self._admin("junior-1", "junior", self.centro_admin)
        self.junior_2 = self._admin("junior-2", "junior", self.otro_centro)
        self.estudiante = Estudiante(cedula="8-1-1", nombre="Ana", apellido="Prueba", correo="ana@example.test",
                                     telefono="60000000", provincia="guna_yala",
                                     centro_atencion_id=self.centro_estudiante.id)
        db.session.add(self.estudiante)
        db.session.flush()
        self.cuenta = CuentaEstudiante(estudiante_id=self.estudiante.id, correo="ana@example.test",
                                       contrasena_hash="x")
        db.session.add(self.cuenta)
        self.solicitud = SolicitudBeca(estudiante_id=self.estudiante.id, programa_solicitado="concurso_primaria",
                                       convocatoria="2026", estado="en_revision", datos={})
        db.session.add(self.solicitud)
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()
        self.uploads.cleanup()

    def _admin(self, usuario, rol, centro, activo=True):
        admin = Administrador(usuario=usuario, contrasena_hash=generate_password_hash("clave-de-prueba"),
                              nombre_completo=usuario.title(), rol=rol, centro_atencion_id=centro.id,
                              alcance="centro", activo=activo)
        db.session.add(admin)
        db.session.flush()
        return admin

    def headers(self, admin):
        return {"Authorization": f"Bearer {issue_token(admin)}"}

    def asignar(self, senior, junior):
        return self.client.patch(f"/solicitudes/{self.solicitud.id}/junior", json={"junior_id": junior.id},
                                 headers=self.headers(senior))

    def test_todos_los_seniors_ven_la_solicitud_sin_asignar_de_cualquier_centro(self):
        for senior in (self.senior_a, self.senior_b):
            listado = self.client.get("/solicitudes", headers=self.headers(senior))
            self.assertEqual(listado.status_code, 200, listado.json)
            self.assertIn(self.solicitud.id, [row["id"] for row in listado.json])
            trabajo = self.client.get("/solicitudes/en-revision", headers=self.headers(senior))
            fila = next(row for row in trabajo.json if row["id"] == self.solicitud.id)
            self.assertIsNone(fila["junior_asignado"])
            self.assertEqual({r["id"] for r in fila["revisores_disponibles"]},
                             {self.junior_1.id, self.junior_2.id})
        # Un Junior no ve solicitudes en revisión que no le asignaron.
        junior_view = self.client.get("/solicitudes", headers=self.headers(self.junior_1))
        self.assertNotIn(self.solicitud.id, [row["id"] for row in junior_view.json])

    def test_senior_asigna_a_cualquier_junior_y_el_junior_la_ve(self):
        respuesta = self.asignar(self.senior_b, self.junior_1)
        self.assertEqual(respuesta.status_code, 200, respuesta.json)
        self.assertIn("asignada", respuesta.json["mensaje"])
        historial = db.session.query(HistorialAsignacionSolicitud).filter_by(solicitud_id=self.solicitud.id).one()
        self.assertEqual((historial.accion, historial.revisor_nuevo_id), ("asignacion", self.junior_1.id))
        resumen = self.client.get("/solicitudes/resumen-junior", headers=self.headers(self.junior_1))
        self.assertEqual([row["id"] for row in resumen.json["solicitudes"]], [self.solicitud.id])

    def test_no_se_puede_asignar_a_un_junior_de_vacaciones(self):
        hoy = bogota_now().date()
        db.session.add(AusenciaAdministrador(administrador_id=self.junior_2.id, fecha_inicio=hoy,
                                             fecha_fin=hoy, creado_por_id=self.senior_a.id))
        db.session.commit()
        respuesta = self.asignar(self.senior_a, self.junior_2)
        self.assertEqual(respuesta.status_code, 409)
        self.assertIn("vacaciones", respuesta.json["error"])
        trabajo = self.client.get("/solicitudes/en-revision", headers=self.headers(self.senior_a))
        disponibles = {r["id"] for r in trabajo.json[0]["revisores_disponibles"]}
        self.assertEqual(disponibles, {self.junior_1.id})

    def test_un_junior_sin_sesion_ni_marca_de_activo_igual_recibe_trabajo(self):
        dormido = self._admin("junior-sin-sesion", "junior", self.otro_centro, activo=False)
        db.session.commit()
        self.assertEqual(self.asignar(self.senior_a, dormido).status_code, 200)

    def test_cualquier_senior_aprueba_lo_que_remitio_el_junior(self):
        self.solicitud.estado = "pendiente_aprobacion"
        self.solicitud.junior_asignado_id = self.junior_1.id
        db.session.commit()
        aprobada = self.client.patch(f"/solicitudes/{self.solicitud.id}", json={"estado": "aprobada"},
                                     headers=self.headers(self.senior_b))
        self.assertEqual(aprobada.status_code, 200, aprobada.json)
        db.session.refresh(self.solicitud)
        self.assertEqual(self.solicitud.senior_asignado_id, self.senior_b.id)

    def test_vacaciones_reasignan_a_un_junior_de_otro_centro(self):
        self.asignar(self.senior_a, self.junior_1)
        hoy = bogota_now().date().isoformat()
        respuesta = self.client.post(f"/administradores/{self.junior_1.id}/vacaciones",
                                     json={"fecha_inicio": hoy, "fecha_fin": hoy},
                                     headers=self.headers(self.senior_b))
        self.assertEqual(respuesta.status_code, 201, respuesta.json)
        db.session.refresh(self.solicitud)
        self.assertEqual(self.solicitud.junior_asignado_id, self.junior_2.id)

    def test_el_junior_revisa_y_remite_sin_senior_de_su_region(self):
        self.asignar(self.senior_a, self.junior_2)
        tipo = db.session.query(TipoDocumento).one()
        db.session.add(Documento(estudiante_id=self.estudiante.id, solicitud_id=self.solicitud.id,
                                 tipo_documento_id=tipo.id, ruta_archivo="x.pdf", estado="verificado"))
        db.session.commit()
        respuesta = self.client.patch(f"/solicitudes/{self.solicitud.id}", json={"estado": "requiere_cambios"},
                                      headers=self.headers(self.junior_2))
        self.assertEqual(respuesta.status_code, 200, respuesta.json)


if __name__ == "__main__":
    unittest.main()
