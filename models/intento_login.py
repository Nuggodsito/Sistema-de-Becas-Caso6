from extensions import db


class IntentoLogin(db.Model):
    """Intentos fallidos seguidos de inicio de sesión por cuenta (HU-48).

    ``identificador`` es ``admin:<id>`` o ``estudiante:<id>`` si la cuenta existe
    (así el bloqueo es por usuario, entre con usuario, correo o cédula) y
    ``desconocido:<texto>`` si no existe, para no revelar qué cuentas hay.
    """
    __tablename__ = "intentos_login"
    identificador = db.Column(db.String(200), primary_key=True)
    intentos_fallidos = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    bloqueado_hasta = db.Column(db.DateTime)
    ultimo_intento = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
