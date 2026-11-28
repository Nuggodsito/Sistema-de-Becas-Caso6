"""Sprint 10: HU-45 (certificación migratoria), HU-48 (bloqueo) y HU-49 (respaldo)."""
import io
import tempfile
import unittest
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

from api import issue_token
from app import create_app
from extensions import db
from models import (Administrador, CentroAtencion, CuentaEstudiante, Documento, Estudiante, IntentoLogin,
                    RegistroAuditoria, SolicitudBeca, TipoDocumento)
from respaldo import generar_respaldo, literal

PDF = b"%PDF-1.4 certificado de prueba"


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    TOKEN_TTL_SECONDS = 3600
    FRONTEND_ORIGIN = "http://localhost:8000"
    LOGIN_MAX_INTENTOS = 5
    LOGIN_BLOQUEO_MINUTOS = 15


class Sprint10Base(unittest.TestCase):
    def setUp(self):
        self.uploads = tempfile.TemporaryDirectory()
        TestConfig.UPLOAD_FOLDER = self.uploads.name
        self.app = create_app(TestConfig)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()
        self.centro = CentroAtencion(codigo="central", nombre="Planta Central", provincia="panama",
                                     tipo="sede_central")
        self.tipo_cert = TipoDocumento(nombre="Certificación migratoria")
        db.session.add_all([self.centro, self.tipo_cert])
        db.session.flush()
        self.senior = self._admin("senior-s10", "senior")
        self.junior = self._admin("junior-s10", "junior", correo="junior.s10@example.test")
        self.estudiante = Estudiante(cedula="E-8-211273", nombre="Ana", apellido="O'Neil",
                                     correo="ana@example.test", telefono="60000000", provincia="panama",
                                     centro_atencion_id=self.centro.id, es_extranjero=True, anios_residencia=12)
        db.session.add(self.estudiante)
        db.session.flush()
        self.cuenta = CuentaEstudiante(estudiante_id=self.estudiante.id, correo="ana@example.test",
                                       contrasena_hash=generate_password_hash("clave-estudiante"))
        db.session.add(self.cuenta)
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()
        self.uploads.cleanup()

    def _admin(self, usuario, rol, correo=None):
        admin = Administrador(usuario=usuario, correo=correo, contrasena_hash=generate_password_hash("clave-correcta"),
                              nombre_completo=usuario.title(), rol=rol, centro_atencion_id=self.centro.id,
                              alcance="centro")
        db.session.add(admin)
        db.session.flush()
        return admin

    def headers(self, cuenta, rol="admin"):
        return {"Authorization": f"Bearer {issue_token(cuenta, rol)}"}

    def login(self, usuario, clave):
        return self.client.post("/auth/login", json={"usuario": usuario, "contrasena": clave})


class BloqueoLoginTest(Sprint10Base):
    """HU-48: bloquear el inicio de sesión 15 minutos tras 5 intentos fallidos."""

    def test_quinto_fallo_bloquea_y_el_sexto_recibe_el_aviso(self):
        for quedan in (4, 3, 2, 1):
            respuesta = self.login("junior-s10", "mala")
            self.assertEqual(respuesta.status_code, 401)
            self.assertIn(f"Te quedan {quedan}", respuesta.json["error"])
        quinto = self.login("junior-s10", "mala")
        self.assertEqual(quinto.status_code, 429)
        self.assertIn("bloqueada", quinto.json["error"])
        # Sexto intento, aun con la contraseña correcta: aviso de bloqueo.
        sexto = self.login("junior-s10", "clave-correcta")
        self.assertEqual(sexto.status_code, 429)
        self.assertIn("15 minutos", sexto.json["error"])
        registro = db.session.query(RegistroAuditoria).filter_by(accion="bloqueo_sesion").one()
        self.assertEqual((registro.administrador_id, registro.administrador_rol), (self.junior.id, "junior"))

    def test_el_bloqueo_es_por_usuario_aunque_cambie_usuario_por_correo(self):
        for identificador in ("junior-s10", "JUNIOR.S10@example.test", "junior-s10", "junior.s10@example.test"):
            self.login(identificador, "mala")
        self.assertEqual(self.login("junior.s10@example.test", "mala").status_code, 429)
        # Otra cuenta no se ve afectada.
        self.assertEqual(self.login("senior-s10", "clave-correcta").status_code, 200)

    def test_un_inicio_correcto_reinicia_el_conteo(self):
        for _ in range(3):
            self.login("senior-s10", "mala")
        self.assertEqual(self.login("senior-s10", "clave-correcta").status_code, 200)
        self.assertIn("Te quedan 4", self.login("senior-s10", "mala").json["error"])

    def test_al_vencer_el_bloqueo_se_puede_entrar(self):
        for _ in range(5):
            self.login("senior-s10", "mala")
        fila = db.session.query(IntentoLogin).one()
        fila.bloqueado_hasta = datetime.utcnow() - timedelta(minutes=1)
        db.session.commit()
        self.assertEqual(self.login("senior-s10", "clave-correcta").status_code, 200)

    def test_tambien_bloquea_estudiantes_y_cuentas_inexistentes(self):
        for _ in range(5):
            self.login("ana@example.test", "mala")
            self.login("nadie@example.test", "mala")
        self.assertEqual(self.login("E-8-211273", "clave-estudiante").status_code, 429)  # misma cuenta por cédula
        roles = {row.administrador_rol for row in db.session.query(RegistroAuditoria)
                 .filter_by(accion="bloqueo_sesion")}
        self.assertEqual(roles, {"estudiante", "desconocido"})


class CertificacionMigratoriaTest(Sprint10Base):
    """HU-45: el Junior aprueba o rechaza con motivo la certificación migratoria."""

    def setUp(self):
        super().setUp()
        self.cert = Documento(estudiante_id=self.estudiante.id, tipo_documento_id=self.tipo_cert.id,
                              ruta_archivo="cert.pdf")
        db.session.add(self.cert)
        db.session.commit()

    def revisar(self, cuerpo, cuenta=None):
        return self.client.patch(f"/certificaciones-migratorias/{self.cert.id}", json=cuerpo,
                                 headers=self.headers(cuenta or self.junior))

    def test_el_junior_ve_la_pendiente_y_la_aprueba_con_auditoria(self):
        pendientes = self.client.get("/certificaciones-migratorias", headers=self.headers(self.junior))
        self.assertEqual([row["id"] for row in pendientes.json], [self.cert.id])
        self.assertEqual(pendientes.json[0]["estudiante"]["cedula"], "E-8-211273")
        aprobada = self.revisar({"decision": "aprobar"})
        self.assertEqual(aprobada.status_code, 200, aprobada.json)
        self.assertEqual(aprobada.json["certificacion"]["estado"], "verificado")
        registro = db.session.query(RegistroAuditoria).filter_by(modulo="Documentos").one()
        self.assertEqual((registro.accion, registro.administrador_id), ("aprobacion", self.junior.id))
        self.assertEqual(self.revisar({"decision": "rechazar", "motivo": "otra vez"}).status_code, 409)

    def test_rechazar_exige_motivo_y_el_estudiante_lo_ve(self):
        self.assertEqual(self.revisar({"decision": "rechazar"}).status_code, 400)
        rechazada = self.revisar({"decision": "rechazar", "motivo": "El documento está vencido."})
        self.assertEqual(rechazada.status_code, 200, rechazada.json)
        registro = db.session.query(RegistroAuditoria).filter_by(modulo="Documentos").one()
        self.assertEqual(registro.accion, "rechazo")
        portal = self.client.get("/estudiante/certificacion-migratoria",
                                 headers=self.headers(self.cuenta, "student"))
        self.assertEqual(portal.json["certificacion"]["estado"], "rechazado")
        self.assertEqual(portal.json["certificacion"]["observacion"], "El documento está vencido.")

    def test_tras_el_rechazo_el_estudiante_sube_otra(self):
        self.revisar({"decision": "rechazar", "motivo": "Ilegible, súbela de nuevo."})
        subir = lambda: self.client.post(  # noqa: E731
            "/estudiante/certificacion-migratoria", data={"archivo": (io.BytesIO(PDF), "nueva.pdf")},
            headers=self.headers(self.cuenta, "student"), content_type="multipart/form-data")
        primera = subir()
        self.assertEqual(primera.status_code, 201, primera.json)
        self.assertEqual(primera.json["certificacion"]["estado"], "pendiente")
        self.assertEqual(subir().status_code, 409)  # ya hay una pendiente

    def test_solo_el_junior_decide(self):
        self.assertEqual(self.revisar({"decision": "aprobar"}, cuenta=self.senior).status_code, 403)


class RespaldoTest(Sprint10Base):
    """HU-49: respaldo descargable con fecha."""

    def test_literales_seguros(self):
        self.assertEqual(literal("O'Neil"), "'O''Neil'")
        self.assertEqual(literal(None), "NULL")
        self.assertEqual(literal(True), "TRUE")
        self.assertEqual(literal({"a": "x'y"}), "'{\"a\": \"x''y\"}'")

    def test_respaldo_con_fecha_incluye_todas_las_tablas(self):
        db.session.add(SolicitudBeca(estudiante_id=self.estudiante.id, programa_solicitado="concurso_primaria",
                                     convocatoria="2026", estado="en_revision", datos={"nota": "hola"}))
        db.session.commit()
        nombre, sql, filas = generar_respaldo(fecha=datetime(2026, 11, 27, 9, 30, 0))
        self.assertEqual(nombre, "respaldo_20261127_093000.sql")
        self.assertEqual(len(filas), len(db.metadata.tables))
        self.assertEqual(filas["administradores"], 2)
        self.assertIn("'O''Neil'", sql)
        self.assertIn('INSERT INTO "solicitudes_beca"', sql)
        self.assertIn("pg_get_serial_sequence('estudiantes', 'id')", sql)
        # Los padres van antes que los hijos (centros antes que estudiantes).
        self.assertLess(sql.index('INSERT INTO "centros_atencion"'), sql.index('INSERT INTO "estudiantes"'))

    def test_el_senior_lo_descarga_y_queda_en_auditoria(self):
        descarga = self.client.get("/administradores/respaldo", headers=self.headers(self.senior))
        self.assertEqual(descarga.status_code, 200)
        self.assertIn("attachment; filename=\"respaldo_", descarga.headers["Content-Disposition"])
        self.assertIn(b"INSERT INTO", descarga.data)
        self.assertEqual(db.session.query(RegistroAuditoria).filter_by(modulo="Respaldo").count(), 1)
        self.assertEqual(self.client.get("/administradores/respaldo",
                                         headers=self.headers(self.junior)).status_code, 403)


if __name__ == "__main__":
    unittest.main()
