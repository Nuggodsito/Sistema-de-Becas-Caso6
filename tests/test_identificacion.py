"""La regla de cédulas es la misma en el servidor y en el navegador."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from identificacion import cedula_canonica, cedula_valida, prefijo_cedula

JS_MODULE = Path(__file__).resolve().parent.parent / "public" / "frontend" / "js" / "identificacion.js"

VALIDAS = {
    "8-123-4567": "8", "13-12-345": "13", "10-1-1": "10", "8AV-123-456": "AV", "AV-123-456": "AV",
    "2PI-12-345": "PI", "PE-12-345": "PE", "E-8-211273": "E", "N-12-3456": "N", "81234567": "8",
    "PE-1234567": "PE", "pe7654321": "PE", "N-1234567": "N", "E8211273": "E", " e-8-211273 ": "E",
}
INVALIDAS = ["", "14-1-1", "0-1-1", "8-12345-1", "8-1-1234567", "X-1-1", "8-123", "PE12", "8AV12345",
             "9123456", "123456789", "8--1", "AB-1-1"]


class CedulaTest(unittest.TestCase):
    def test_formatos_validos_y_su_prefijo(self):
        for valor, prefijo in VALIDAS.items():
            with self.subTest(valor=valor):
                self.assertTrue(cedula_valida(valor))
                self.assertEqual(prefijo_cedula(valor), prefijo)

    def test_formatos_invalidos(self):
        for valor in INVALIDAS:
            with self.subTest(valor=valor):
                self.assertFalse(cedula_valida(valor))

    def test_forma_canonica_sin_ceros_ni_confusiones(self):
        self.assertEqual(cedula_canonica("8-0123-0456"), "8-123-456")
        self.assertNotEqual(cedula_canonica("8-12-345"), cedula_canonica("8-123-45"))
        self.assertEqual(cedula_canonica(" e-8-211273"), "E-8-211273")

    @unittest.skipUnless(shutil.which("node"), "Node.js no está instalado")
    def test_navegador_y_servidor_coinciden(self):
        casos = list(VALIDAS) + INVALIDAS
        script = (
            f"import {{ cedulaValida }} from {json.dumps(JS_MODULE.as_uri())};"
            f"console.log(JSON.stringify({json.dumps(casos)}.map(cedulaValida)));"
        )
        resultado = subprocess.run(["node", "--input-type=module", "-e", script],
                                   capture_output=True, text=True, check=True)
        en_navegador = json.loads(resultado.stdout)
        for valor, valida_js in zip(casos, en_navegador):
            with self.subTest(valor=valor):
                self.assertEqual(valida_js, cedula_valida(valor))


if __name__ == "__main__":
    unittest.main()
