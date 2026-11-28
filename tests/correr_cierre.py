"""Corre la suite de cierre (tests/robot-demo/cierre.robot) sobre una base con la demo.

    python tests/correr_cierre.py <url> <archivo_usuarios> <carpeta_salida>

Lee las contraseñas del archivo de usuarios (el que escriben usuarios_prueba.py y
demo.py) y se las pasa a Robot por variables de entorno: no quedan en log.html.
Termina con error si alguna prueba falla (lo usa GitHub Actions).
"""
import os
import re
import subprocess
import sys

url, archivo, salida = sys.argv[1:4]
claves = dict(re.findall(r"usuario:\s+(\S+)\n\s+contrase\u00f1a:\s+(\S+)", open(archivo, encoding="utf-8").read()))
entorno = {**os.environ, "FRONTEND_BASE_URL": url,
           "DEMO_SENIOR_PASSWORD": claves["senior_prueba"], "DEMO_JUNIOR_PASSWORD": claves["junior_prueba"],
           "DEMO_ESTUDIANTE_PASSWORD": claves["estudiante.prueba@becas.test"]}
resultado = subprocess.run([sys.executable, "-m", "robot", "--outputdir", salida, "--name", "Cierre Sprint 10",
                            *sys.argv[4:], os.path.join(os.path.dirname(__file__), "robot-demo", "cierre.robot")],
                           env=entorno)
for nombre in ("log.html", "output.xml", "report.html"):
    ruta = os.path.join(salida, nombre)
    if os.path.exists(ruta) and any(v in open(ruta, encoding="utf-8", errors="replace").read() for v in claves.values()):
        sys.exit(f"{nombre} contiene una contraseña: no se puede guardar como evidencia.")
sys.exit(resultado.returncode)
