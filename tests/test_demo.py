"""El script de demostración crea datos coherentes y se puede repetir."""
import csv
import tempfile
import unittest
from pathlib import Path

from werkzeug.security import generate_password_hash

from app import create_app
from extensions import db
from models import (AlertaDuplicado, Administrador, Beca, CentroAtencion, CuentaEstudiante, Estudiante,
                    EventoSolicitud, Pago, PagoRechazado, Politica, SolicitudBeca, TipoDocumento, Universidad)
from scripts.demo import CENTROS, reiniciar

RAIZ = Path(__file__).resolve().parents[2]


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    TOKEN_TTL_SECONDS = 3600
    FRONTEND_ORIGIN = "http://localhost:8000"


class DemoTest(unittest.TestCase):
    def setUp(self):
        self.uploads = tempfile.TemporaryDirectory()
        TestConfig.UPLOAD_FOLDER = self.uploads.name
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        for i, codigo in enumerate(CENTROS):
            db.session.add(CentroAtencion(codigo=codigo, nombre=f"Centro {codigo}", provincia="panama", tipo="x"))
        db.session.add_all([Universidad(nombre=f"Universidad {n}", tipo="publica") for n in ("A", "B", "C")])
        nombres = ["Identificación del estudiante", "Foto carné", "Créditos académicos", "Comprobante de matrícula",
                   "Declaración jurada socioeconómica", "Certificación migratoria", "Otro documento"]
        db.session.add_all([TipoDocumento(nombre=n) for n in nombres])
        db.session.flush()
        centro = db.session.query(CentroAtencion).first()
        for usuario, rol in (("senior_prueba", "senior"), ("senior_prueba2", "senior"), ("junior_prueba", "junior"),
                             ("junior_prueba2", "junior"), ("junior_prueba3", "junior")):
            db.session.add(Administrador(usuario=usuario, contrasena_hash="x", nombre_completo=usuario, rol=rol,
                                         centro_atencion_id=centro.id, alcance="centro"))
        for i, correo in enumerate(("estudiante.prueba@becas.test", "estudiante2.prueba@becas.test")):
            e = Estudiante(cedula=f"8-888-{i}", nombre="Prueba", apellido=("Uno", "Dos")[i], correo=correo,
                           centro_atencion_id=centro.id)
            db.session.add(e)
            db.session.flush()
            db.session.add(CuentaEstudiante(estudiante_id=e.id, correo=correo, contrasena_hash=generate_password_hash("x")))
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()
        self.uploads.cleanup()

    def test_demo_completa_y_repetible(self):
        for _ in range(2):  # reiniciar dos veces deja exactamente lo mismo
            resumen = reiniciar()
            db.session.commit()
        estados = dict(db.session.query(SolicitudBeca.estado, db.func.count()).group_by(SolicitudBeca.estado).all())
        self.assertEqual(set(estados), {"en_revision", "requiere_cambios", "pendiente_aprobacion", "aprobada", "rechazada"})
        self.assertEqual(db.session.query(Estudiante).filter(Estudiante.correo.like("%@demo.becas.pa")).count(), 27)
        self.assertEqual(db.session.query(Politica).count(), 2)
        self.assertEqual(db.session.query(PagoRechazado).count(), 3)
        self.assertEqual({a.tipo for a in db.session.query(AlertaDuplicado)}, {"telefono", "cuenta_bancaria", "nombre_fecha"})
        self.assertEqual(db.session.query(Beca).count(), estados["aprobada"])
        self.assertGreaterEqual(db.session.query(Pago).count(), 6)
        # Nunca dos pagos de la misma beca en el mismo periodo.
        pares = [(p.beca_id, p.periodo) for p in db.session.query(Pago)]
        self.assertEqual(len(pares), len(set(pares)))
        # Cada solicitud enviada tiene su evento "enviada".
        enviadas = {s for (s,) in db.session.query(EventoSolicitud.solicitud_id).filter_by(tipo="enviada")}
        self.assertEqual(enviadas, {s for (s,) in db.session.query(SolicitudBeca.id)})
        self.assertTrue(resumen["clave_demo"])


if __name__ == "__main__":
    unittest.main()
