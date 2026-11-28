"""Políticas versionadas, validación de pagos, duplicados y transparencia."""
import io
import tempfile
import unittest
from datetime import date, timedelta

from werkzeug.security import generate_password_hash

from api import issue_token
from app import create_app
from extensions import db
from models import (AlertaDuplicado, Administrador, Beca, CentroAtencion, CuentaBancariaEstudiante,
                    CuentaEstudiante, Estudiante, EventoSolicitud, Notificacion, Pago, PagoRechazado,
                    Politica, RegistroAuditoria, SolicitudBeca, TipoBeca, TipoDocumento)
from politica import valores_iniciales

DOCUMENTOS = ["Identificación del estudiante", "Foto carné", "Declaración jurada socioeconómica",
              "Otro documento", "Comprobante de matrícula", "Certificación migratoria"]


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    TOKEN_TTL_SECONDS = 3600
    FRONTEND_ORIGIN = "http://localhost:8000"


class Base(unittest.TestCase):
    def setUp(self):
        self.uploads = tempfile.TemporaryDirectory()
        TestConfig.UPLOAD_FOLDER = self.uploads.name
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        self.client = self.app.test_client()
        self.centro = CentroAtencion(codigo="c", nombre="Centro", provincia="panama", tipo="sede_central")
        db.session.add(self.centro)
        db.session.add_all([TipoDocumento(nombre=n) for n in DOCUMENTOS])
        db.session.flush()
        self.senior = self.admin("senior-p", "senior")
        self.senior2 = self.admin("senior-q", "senior")
        self.junior = self.admin("junior-p", "junior")
        self.estudiante, self.cuenta = self.crear_estudiante("8-1-11", "ana@example.test", "Ana", "Pérez", "61112222")
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()
        self.uploads.cleanup()

    def admin(self, usuario, rol):
        a = Administrador(usuario=usuario, contrasena_hash="x", nombre_completo=usuario.title(), rol=rol,
                          centro_atencion_id=self.centro.id, alcance="centro")
        db.session.add(a)
        db.session.flush()
        return a

    def crear_estudiante(self, cedula, correo, nombre, apellido, telefono, nacimiento=None):
        e = Estudiante(cedula=cedula, nombre=nombre, apellido=apellido, correo=correo, telefono=telefono,
                       provincia="panama", centro_atencion_id=self.centro.id, fecha_nacimiento=nacimiento)
        db.session.add(e)
        db.session.flush()
        c = CuentaEstudiante(estudiante_id=e.id, correo=correo, contrasena_hash=generate_password_hash("x"))
        db.session.add(c)
        db.session.flush()
        return e, c

    def h(self, quien, rol="admin"):
        return {"Authorization": f"Bearer {issue_token(quien, rol)}"}

    def valores(self, **cambios):
        valores = valores_iniciales()
        valores.update(cambios)
        return valores


class PoliticaTest(Base):
    def test_vigente_es_publica_y_empieza_en_v1(self):
        r = self.client.get("/api/politica/vigente")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json["version"], 1)
        self.assertEqual(r.json["valores"]["anios_residencia_minimos"], 11)
        self.assertEqual(len(r.json["programas"]), 18)

    def test_cambio_crea_version_con_anterior_y_nuevo_y_queda_en_auditoria(self):
        montos = dict(valores_iniciales()["montos"], pase_u="25.00")
        r = self.client.post("/politicas", headers=self.h(self.senior),
                             json={"valores": self.valores(montos=montos, periodicidad_pago="trimestral"),
                                   "motivo": "Resolución 123 de 2026"})
        self.assertEqual(r.status_code, 201, r.json)
        self.assertEqual(r.json["politica"]["version"], 2)
        cambios = {c["regla"]: c for c in r.json["politica"]["cambios"]}
        self.assertEqual((cambios["montos.pase_u"]["anterior"], cambios["montos.pase_u"]["nuevo"]),
                         ("B/. 20.00", "B/. 25.00"))
        self.assertEqual(cambios["periodicidad_pago"]["nuevo"], "Trimestral")
        self.assertEqual(db.session.query(RegistroAuditoria).filter_by(accion="cambio_politica").count(), 1)
        historial = self.client.get("/politicas", headers=self.h(self.senior)).json
        self.assertEqual([v["version"] for v in historial], [2, 1])
        self.assertEqual(historial[0]["creada_por"], "Senior-P")
        # Los demás administradores reciben un aviso.
        self.assertTrue(db.session.query(Notificacion).filter_by(destinatario_id=self.junior.id).count())

    def test_validaciones_del_cambio(self):
        casos = [
            ({"valores": self.valores(), "motivo": "Sin cambios"}, "No hay cambios"),
            ({"valores": self.valores(max_archivo_mb=5), "motivo": "Más grande"}, "entre 1 y 4"),
            ({"valores": self.valores(anios_residencia_minimos=5), "motivo": ""}, "motivo"),
        ]
        for cuerpo, texto in casos:
            r = self.client.post("/politicas", headers=self.h(self.senior), json=cuerpo)
            self.assertEqual(r.status_code, 400)
            self.assertIn(texto, r.json["error"])
        self.assertEqual(self.client.post("/politicas", headers=self.h(self.junior), json={}).status_code, 403)

    def cambiar(self, **cambios):
        r = self.client.post("/politicas", headers=self.h(self.senior),
                             json={"valores": self.valores(**cambios), "motivo": "Cambio de prueba"})
        self.assertEqual(r.status_code, 201, r.json)

    def test_las_validaciones_leen_la_politica(self):
        datos = {"cedula": "E-8-555555", "nombre": "Luz", "apellido": "Mora", "correo": "luz@example.test",
                 "telefono": "62223333", "contrasena": "clave-segura", "centro_atencion_id": self.centro.id,
                 "anios_residencia": 6}
        r = self.client.post("/auth/registro-estudiante", json=datos)
        self.assertIn("al menos 11", r.json["error"])
        self.cambiar(anios_residencia_minimos=5)
        r = self.client.post("/auth/registro-estudiante", json=datos)
        self.assertNotIn("años", r.json["error"])  # ahora el problema es solo la certificación faltante
        self.assertIn("certificación migratoria", r.json["error"])

    def test_limite_de_archivo_y_documentos_desde_la_politica(self):
        from routes.solicitudes import _required_documents

        documentos = dict(valores_iniciales()["documentos_por_programa"])
        documentos["concurso_primaria"] = ["Identificación del estudiante", "Comprobante de matrícula"]
        self.cambiar(max_archivo_mb=1, documentos_por_programa=documentos)
        requeridos = _required_documents({}, "concurso_primaria")
        self.assertIn("Comprobante de matrícula", requeridos)
        self.assertNotIn("Foto carné", requeridos)
        grande = b"%PDF-1.4 " + b"0" * (1024 * 1024 + 10)
        r = self.client.post("/documentos", headers=self.h(self.junior), content_type="multipart/form-data",
                             data={"estudiante_id": str(self.estudiante.id), "tipo_documento_id": "1",
                                   "archivo": (io.BytesIO(grande), "x.pdf")})
        self.assertEqual(r.status_code, 413)
        self.assertIn("1 MB", r.json["error"])


class PagosTest(Base):
    def setUp(self):
        super().setUp()
        tipo = TipoBeca(nombre="Asistencia socioeconómica")
        db.session.add(tipo)
        db.session.flush()
        self.solicitud = SolicitudBeca(estudiante_id=self.estudiante.id, programa_solicitado="socioeconomico",
                                       convocatoria="2026", estado="aprobada", datos={})
        db.session.add(self.solicitud)
        db.session.flush()
        self.beca = Beca(estudiante_id=self.estudiante.id, tipo_beca_id=tipo.id, fecha_otorgamiento=date.today(),
                         estado="activa", solicitud_id=self.solicitud.id)
        self.cuenta_banco = CuentaBancariaEstudiante(estudiante_id=self.estudiante.id, banco="Banco", tipo_cuenta="ahorro",
                                                     numero_cuenta="0401000123456", titular="Ana Pérez",
                                                     titular_unico_confirmado=True, certificacion_estado="verificada")
        db.session.add_all([self.beca, self.cuenta_banco])
        db.session.commit()

    def pagar(self, monto="50.00", fecha=None):
        return self.client.post("/pagos", headers=self.h(self.senior),
                                json={"beca_id": self.beca.id, "monto": monto,
                                      "fecha_pago": (fecha or date(2026, 11, 15)).isoformat()})

    def codigos(self, respuesta):
        return {m["codigo"] for m in respuesta.json["motivos"]}

    def test_pago_valido_toma_periodo_y_version_de_la_politica(self):
        r = self.pagar()
        self.assertEqual(r.status_code, 201, r.json)
        pago = db.session.get(Pago, r.json["id"])
        self.assertEqual((pago.periodo, pago.politica_version), ("2026-11", 1))

    def test_bloquea_monto_distinto_y_lo_registra(self):
        r = self.pagar("75.00")
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.codigos(r), {"monto_distinto"})
        self.assertIn("B/. 50.00", r.json["error"])
        rechazo = db.session.query(PagoRechazado).one()
        self.assertEqual(rechazo.motivos[0]["codigo"], "monto_distinto")
        self.assertEqual(db.session.query(RegistroAuditoria).filter_by(accion="pago_bloqueado").count(), 1)

    def test_bloquea_periodo_repetido_cuenta_sin_verificar_y_beca_inactiva(self):
        self.assertEqual(self.pagar().status_code, 201)
        self.assertEqual(self.codigos(self.pagar(fecha=date(2026, 11, 28))), {"periodo_duplicado"})
        self.assertEqual(self.pagar(fecha=date(2026, 12, 1)).status_code, 201)  # otro mes sí
        self.cuenta_banco.certificacion_estado = "pendiente_revision"
        db.session.commit()
        self.assertEqual(self.codigos(self.pagar(fecha=date(2027, 1, 5))), {"cuenta_no_verificada"})
        self.beca.estado = "suspendida"
        db.session.commit()
        self.assertEqual(self.codigos(self.pagar(fecha=date(2027, 2, 5))), {"beca_inactiva"})
        self.assertEqual(db.session.query(PagoRechazado).count(), 3)

    def test_pago_simulado_queda_en_la_linea_de_tiempo_y_avisa(self):
        pago_id = self.pagar().json["id"]
        r = self.client.post(f"/pagos/{pago_id}/simular", headers=self.h(self.senior), json={"resultado": "exitoso"})
        self.assertEqual(r.status_code, 200, r.json)
        mis = self.client.get("/estudiante/solicitudes", headers=self.h(self.cuenta, "student")).json
        pasos = {p["clave"]: p for p in mis[0]["linea_tiempo"]["pasos"]}
        self.assertEqual(pasos["pagada"]["estado"], "completado")
        self.assertIn("B/. 50.00", pasos["pagada"]["detalle"])
        avisos = self.client.get("/notificaciones", headers=self.h(self.cuenta, "student")).json
        self.assertEqual(avisos["no_leidas"], 1)
        self.assertEqual(avisos["notificaciones"][0]["titulo"], "Recibiste un pago")


class DuplicadosTest(Base):
    def test_detecta_tres_tipos_y_el_senior_los_revisa(self):
        nacimiento = date(2003, 5, 10)
        self.estudiante.fecha_nacimiento = nacimiento
        otro, _ = self.crear_estudiante("8-2-22", "ana2@example.test", "ANA", "Perez", "6111-2222", nacimiento)
        for e in (self.estudiante, otro):
            db.session.add(CuentaBancariaEstudiante(estudiante_id=e.id, banco="B", tipo_cuenta="ahorro",
                                                    numero_cuenta="04-01-000999888", titular="X"))
        db.session.commit()
        r = self.client.post("/alertas-duplicado/analizar", headers=self.h(self.senior))
        self.assertEqual(r.json["nuevas"], 3)
        alertas = self.client.get("/alertas-duplicado", headers=self.h(self.senior)).json
        self.assertEqual({a["tipo"] for a in alertas}, {"cuenta_bancaria", "telefono", "nombre_fecha"})
        self.assertTrue(all(len(a["estudiantes"]) == 2 for a in alertas))
        # Analizar de nuevo no repite alertas.
        self.assertEqual(self.client.post("/alertas-duplicado/analizar", headers=self.h(self.senior)).json["nuevas"], 0)
        alerta = alertas[0]["id"]
        sin_nota = self.client.patch(f"/alertas-duplicado/{alerta}", headers=self.h(self.senior),
                                     json={"estado": "descartada"})
        self.assertEqual(sin_nota.status_code, 400)
        r = self.client.patch(f"/alertas-duplicado/{alerta}", headers=self.h(self.senior),
                              json={"estado": "descartada", "nota": "Son hermanas gemelas, no es duplicado."})
        self.assertEqual(r.status_code, 200, r.json)
        self.assertEqual(db.session.query(RegistroAuditoria).filter_by(accion="revision_duplicado").count(), 1)
        self.assertEqual(len(self.client.get("/alertas-duplicado", headers=self.h(self.senior)).json), 2)
        self.assertEqual(self.client.get("/alertas-duplicado", headers=self.h(self.junior)).status_code, 403)

    def test_un_tercer_estudiante_reabre_la_alerta(self):
        self.crear_estudiante("8-3-33", "b@example.test", "Beto", "Ruiz", "61112222")
        db.session.commit()
        self.client.post("/alertas-duplicado/analizar", headers=self.h(self.senior))
        alerta = db.session.query(AlertaDuplicado).one()
        alerta.estado = "revisada"
        db.session.commit()
        self.crear_estudiante("8-4-44", "c@example.test", "Caro", "Díaz", "61112222")
        db.session.commit()
        self.client.post("/alertas-duplicado/analizar", headers=self.h(self.senior))
        db.session.refresh(alerta)
        self.assertEqual((alerta.estado, len(alerta.estudiantes)), ("pendiente", 3))

    def test_el_registro_publico_dispara_la_deteccion(self):
        r = self.client.post("/auth/registro-estudiante", json={
            "cedula": "8-9-99", "nombre": "Otro", "apellido": "Nombre", "correo": "otro@example.test",
            "telefono": "6111-2222", "contrasena": "clave-segura", "centro_atencion_id": self.centro.id})
        self.assertEqual(r.status_code, 201, r.json)
        self.assertEqual(db.session.query(AlertaDuplicado).one().tipo, "telefono")
        self.assertTrue(db.session.query(Notificacion).filter_by(destinatario_id=self.senior.id,
                                                                 titulo="Posible registro duplicado").count())


class TransparenciaTest(Base):
    def test_linea_de_tiempo_con_devolucion_y_motivo(self):
        solicitud = SolicitudBeca(estudiante_id=self.estudiante.id, programa_solicitado="socioeconomico",
                                  convocatoria="2026", estado="en_revision", datos={})
        db.session.add(solicitud)
        db.session.flush()
        db.session.add(EventoSolicitud(solicitud_id=solicitud.id, tipo="enviada", estado="en_revision",
                                       actor_rol="estudiante", actor_nombre="Ana Pérez"))
        db.session.commit()
        mis = self.client.get("/estudiante/solicitudes", headers=self.h(self.cuenta, "student")).json
        pasos = [p["estado"] for p in mis[0]["linea_tiempo"]["pasos"]]
        self.assertEqual(pasos, ["completado", "actual", "pendiente", "pendiente", "pendiente"])
        self.assertIn("Senior", mis[0]["linea_tiempo"]["pasos"][1]["detalle"])
        r = self.client.patch(f"/solicitudes/{solicitud.id}/junior", headers=self.h(self.senior),
                              json={"junior_id": self.junior.id})
        self.assertEqual(r.status_code, 200)
        r = self.client.patch(f"/solicitudes/{solicitud.id}", headers=self.h(self.junior),
                              json={"estado": "requiere_cambios", "observaciones_admin": "Falta la foto carné."})
        self.assertEqual(r.status_code, 200, r.json)
        linea = self.client.get("/estudiante/solicitudes", headers=self.h(self.cuenta, "student")).json[0]["linea_tiempo"]
        self.assertEqual(linea["pasos"][1]["estado"], "devuelto")
        self.assertEqual(linea["pasos"][1]["motivo"], "Falta la foto carné.")
        self.assertEqual([e["tipo"] for e in linea["eventos"]], ["enviada", "asignada", "devuelta"])
        avisos = self.client.get("/notificaciones", headers=self.h(self.cuenta, "student")).json
        self.assertIn("correcciones", avisos["notificaciones"][0]["titulo"])
        self.client.post("/notificaciones/leidas", headers=self.h(self.cuenta, "student"), json={})
        self.assertEqual(self.client.get("/notificaciones", headers=self.h(self.cuenta, "student")).json["no_leidas"], 0)
        # El Junior asignado también recibió su aviso.
        junior = self.client.get("/notificaciones", headers=self.h(self.junior)).json
        self.assertEqual(junior["notificaciones"][0]["titulo"], "Te asignaron una solicitud")

    def test_transparencia_publica_sin_datos_personales(self):
        db.session.add(SolicitudBeca(estudiante_id=self.estudiante.id, programa_solicitado="pase_u",
                                     convocatoria="2026", estado="aprobada", datos={}))
        db.session.commit()
        r = self.client.get("/api/transparencia")
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.json["solicitudes_recibidas"], r.json["becas_aprobadas"]), (1, 1))
        texto = r.get_data(as_text=True)
        for dato_personal in ("Ana", "8-1-11", "ana@example.test", "61112222"):
            self.assertNotIn(dato_personal, texto)

    def test_indicadores_para_el_senior(self):
        r = self.client.get("/indicadores", headers=self.h(self.senior))
        self.assertEqual(r.status_code, 200)
        for clave in ("solicitudes_por_estado", "tiempo_promedio_decision_horas", "carga_junior", "pagos", "duplicados"):
            self.assertIn(clave, r.json)
        self.assertEqual(self.client.get("/indicadores", headers=self.h(self.junior)).status_code, 403)
        self.assertEqual(self.client.get("/notificaciones").status_code, 401)


class PoliticaSinFilasTest(Base):
    def test_sin_version_guardada_se_usan_los_valores_iniciales(self):
        self.assertEqual(db.session.query(Politica).count(), 0)
        self.assertEqual(self.client.get("/politica/vigente").json["valores"]["max_archivo_mb"], 4)


if __name__ == "__main__":
    unittest.main()
