import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import create_app
from api import issue_token
from extensions import db
from models import Administrador, CentroAtencion, Documento, Estudiante, TipoDocumento
from storage import is_valid_name

PDF = b"%PDF-1.4 contenido de prueba"
PNG = b"\x89PNG\r\n\x1a\n imagen de prueba"


class FakeResponse:
    def __init__(self, status_code, content=b""):
        self.status_code = status_code
        self.content = content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeSupabase:
    """Imita los endpoints de objetos de Supabase Storage que usa storage.py."""
    prefix = "https://proyecto.supabase.co/storage/v1/object/documentos"

    def __init__(self):
        self.objects = {}
        self.content_types = {}

    def _check_auth(self, headers):
        assert headers["Authorization"] == "Bearer service-key"
        assert headers["apikey"] == "service-key"

    def post(self, url, data, headers, timeout):
        self._check_auth(headers)
        name = url.removeprefix(self.prefix + "/")
        if name in self.objects:
            return FakeResponse(409)
        self.objects[name] = data
        self.content_types[name] = headers["Content-Type"]
        return FakeResponse(200)

    def get(self, url, headers, timeout):
        self._check_auth(headers)
        name = url.removeprefix(self.prefix + "/")
        if name not in self.objects:
            return FakeResponse(400)
        return FakeResponse(200, self.objects[name])

    def delete(self, url, json, headers, timeout):
        self._check_auth(headers)
        assert url == self.prefix
        for name in json["prefixes"]:
            self.objects.pop(name, None)
        return FakeResponse(200)


class BaseConfig:
    TESTING = True
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    TOKEN_TTL_SECONDS = 3600
    FRONTEND_ORIGIN = "http://localhost:8000"
    MAX_UPLOAD_MB = 1


class StorageRoutesMixin:
    config_overrides = {}

    def setUp(self):
        self.uploads = tempfile.TemporaryDirectory()
        config = type("Config", (BaseConfig,), {"UPLOAD_FOLDER": self.uploads.name, **self.config_overrides})
        self.app = create_app(config)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()
        center = CentroAtencion(codigo="c1", nombre="Centro", provincia="panama", tipo="agencia_regional")
        db.session.add(center)
        db.session.flush()
        self.student = Estudiante(cedula="8-1-1", nombre="Ana", apellido="Pérez", correo="ana@example.test",
                                  telefono="60000000", centro_atencion_id=center.id, provincia="panama")
        self.doc_type = TipoDocumento(nombre="Identificación del estudiante")
        admin = Administrador(usuario="junior", contrasena_hash="x", nombre_completo="Junior",
                              rol="junior", centro_atencion_id=center.id, alcance="centro")
        db.session.add_all([self.student, self.doc_type, admin])
        db.session.commit()
        self.headers = {"Authorization": f"Bearer {issue_token(admin)}"}

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()
        self.uploads.cleanup()

    def upload(self, content=PDF, filename="cedula.pdf"):
        return self.client.post("/documentos", data={
            "estudiante_id": str(self.student.id),
            "tipo_documento_id": str(self.doc_type.id),
            "archivo": (io.BytesIO(content), filename),
        }, headers=self.headers, content_type="multipart/form-data")

    def stored_names(self):
        raise NotImplementedError

    def test_upload_download_replace_and_delete(self):
        created = self.upload()
        self.assertEqual(created.status_code, 201, created.json)
        first_name = created.json["ruta_archivo"]
        self.assertEqual(self.stored_names(), {first_name})

        downloaded = self.client.get(f"/documentos/{created.json['id']}/archivo", headers=self.headers)
        self.assertEqual(downloaded.status_code, 200)
        self.assertEqual(downloaded.data, PDF)
        self.assertEqual(downloaded.mimetype, "application/pdf")

        replaced = self.client.put(f"/documentos/{created.json['id']}", data={
            "archivo": (io.BytesIO(PNG), "foto.png"),
        }, headers=self.headers, content_type="multipart/form-data")
        self.assertEqual(replaced.status_code, 200, replaced.json)
        second_name = replaced.json["ruta_archivo"]
        self.assertTrue(second_name.endswith(".png"))
        self.assertEqual(self.stored_names(), {second_name})

        deleted = self.client.delete(f"/documentos/{created.json['id']}", headers=self.headers)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.stored_names(), set())

    def test_missing_file_returns_404(self):
        doc = Documento(estudiante_id=self.student.id, tipo_documento_id=self.doc_type.id,
                        ruta_archivo="no-existe.pdf")
        db.session.add(doc)
        db.session.commit()
        response = self.client.get(f"/documentos/{doc.id}/archivo", headers=self.headers)
        self.assertEqual(response.status_code, 404)

    def test_upload_over_limit_is_rejected(self):
        response = self.upload(PDF + b"0" * (1024 * 1024))
        self.assertEqual(response.status_code, 413)
        self.assertIn("1 MB", response.json["error"])
        self.assertEqual(self.stored_names(), set())


class LocalStorageRoutesTest(StorageRoutesMixin, unittest.TestCase):
    def stored_names(self):
        return {path.name for path in Path(self.uploads.name).iterdir()}


class SupabaseStorageRoutesTest(StorageRoutesMixin, unittest.TestCase):
    config_overrides = {
        "SUPABASE_URL": "https://proyecto.supabase.co/",
        "SUPABASE_SERVICE_ROLE_KEY": "service-key",
        "SUPABASE_BUCKET": "documentos",
    }

    def setUp(self):
        super().setUp()
        self.fake = FakeSupabase()
        patcher = mock.patch("storage.requests", self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def stored_names(self):
        self.assertEqual(list(Path(self.uploads.name).iterdir()), [], "No debe escribir en disco local")
        return set(self.fake.objects)

    def test_content_type_is_sent(self):
        created = self.upload(PNG, "foto.png")
        self.assertEqual(self.fake.content_types[created.json["ruta_archivo"]], "image/png")


class ValidNameTest(unittest.TestCase):
    def test_rejects_traversal_and_absolute_names(self):
        for name in ("abc.pdf", "sub/abc.pdf"):
            self.assertTrue(is_valid_name(name), name)
        for name in ("", None, "../x.pdf", "a/../../x.pdf", "/etc/passwd", "..\\x.pdf", "./x.pdf"):
            self.assertFalse(is_valid_name(name), name)


if __name__ == "__main__":
    unittest.main()
