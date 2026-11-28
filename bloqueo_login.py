"""Bloqueo del inicio de sesión tras intentos fallidos seguidos (HU-48).

Reglas (configurables en config.py para probar más rápido):
- Al llegar a LOGIN_MAX_INTENTOS fallos seguidos (5), la cuenta queda
  bloqueada LOGIN_BLOQUEO_MINUTOS (15). Desde ahí, cada intento recibe el
  aviso de bloqueo, aunque la contraseña sea correcta.
- El conteo es por cuenta: entrar con el usuario, el correo o la cédula suma
  al mismo contador. Un inicio de sesión correcto lo reinicia.
- El bloqueo queda en la auditoría (acción "bloqueo_sesion").
"""
import math
from datetime import datetime, timedelta, timezone

from flask import current_app

from extensions import db
from models import IntentoLogin


def _ahora():
    # Se guarda en UTC sin zona, igual en SQLite (pruebas) y en PostgreSQL.
    return datetime.now(timezone.utc).replace(tzinfo=None)


def clave_cuenta(admin=None, cuenta_estudiante=None, identificador=""):
    if admin is not None:
        return f"admin:{admin.id}"
    if cuenta_estudiante is not None:
        return f"estudiante:{cuenta_estudiante.estudiante_id}"
    return f"desconocido:{identificador.strip().lower()[:180]}"


def minutos_restantes(clave):
    """Minutos que faltan de bloqueo (0 si la cuenta no está bloqueada)."""
    fila = db.session.get(IntentoLogin, clave)
    if not fila or not fila.bloqueado_hasta:
        return 0
    falta = (fila.bloqueado_hasta - _ahora()).total_seconds()
    return math.ceil(falta / 60) if falta > 0 else 0


def registrar_fallo(clave):
    """Suma un fallo. Devuelve (se_bloqueo_ahora, intentos_que_quedan)."""
    maximo = current_app.config.get("LOGIN_MAX_INTENTOS", 5)
    fila = db.session.get(IntentoLogin, clave)
    if fila is None:
        fila = IntentoLogin(identificador=clave, intentos_fallidos=0)
        db.session.add(fila)
    if fila.bloqueado_hasta and fila.bloqueado_hasta <= _ahora():
        # El bloqueo anterior ya venció: se empieza a contar de nuevo.
        fila.bloqueado_hasta = None
        fila.intentos_fallidos = 0
    fila.intentos_fallidos = (fila.intentos_fallidos or 0) + 1
    fila.ultimo_intento = _ahora()
    if fila.intentos_fallidos >= maximo:
        fila.bloqueado_hasta = _ahora() + timedelta(minutes=current_app.config.get("LOGIN_BLOQUEO_MINUTOS", 15))
        fila.intentos_fallidos = 0
        return True, 0
    return False, maximo - fila.intentos_fallidos


def limpiar(clave):
    fila = db.session.get(IntentoLogin, clave)
    if fila is not None:
        db.session.delete(fila)


def mensaje_bloqueo(minutos):
    unidad = "minuto" if minutos == 1 else "minutos"
    return (f"Por seguridad, la cuenta está bloqueada por demasiados intentos fallidos. "
            f"Vuelve a intentarlo en {minutos} {unidad}.")
