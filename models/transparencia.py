"""Modelos de políticas versionadas, trazabilidad, alertas y notificaciones."""
from extensions import db

JSON = db.JSON


class Politica(db.Model):
    """Una versión de las reglas configurables (montos, residencia, documentos...).

    Nunca se edita una versión: cada cambio crea la siguiente. La vigente es la
    de mayor número. ``cambios`` guarda, por regla, el valor anterior y el nuevo.
    """
    __tablename__ = "politicas"
    id = db.Column(db.Integer, primary_key=True)
    version = db.Column(db.Integer, nullable=False, unique=True)
    valores = db.Column(JSON, nullable=False)
    cambios = db.Column(JSON)
    motivo = db.Column(db.String(500))
    creado_por_id = db.Column(db.Integer, db.ForeignKey("administradores.id", ondelete="SET NULL"))
    creado_en = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    creado_por = db.relationship("Administrador")


class EventoSolicitud(db.Model):
    """Paso en la vida de una solicitud: alimenta la línea de tiempo del estudiante,
    los indicadores (tiempo de revisión) y las notificaciones."""
    __tablename__ = "eventos_solicitud"
    __table_args__ = (db.Index("ix_eventos_solicitud_solicitud_fecha", "solicitud_id", "fecha"),)
    id = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"), primary_key=True)
    solicitud_id = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"),
                             db.ForeignKey("solicitudes_beca.id", ondelete="CASCADE"), nullable=False)
    tipo = db.Column(db.String(30), nullable=False)
    estado = db.Column(db.String(30))
    actor_rol = db.Column(db.String(20))
    actor_id = db.Column(db.Integer)
    actor_nombre = db.Column(db.String(150))
    motivo = db.Column(db.String(2000))
    politica_version = db.Column(db.Integer)
    fecha = db.Column(db.DateTime, nullable=False, server_default=db.func.now())


class Notificacion(db.Model):
    __tablename__ = "notificaciones"
    __table_args__ = (db.Index("ix_notificaciones_destino", "destinatario_tipo", "destinatario_id", "leida"),)
    id = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"), primary_key=True)
    destinatario_tipo = db.Column(db.String(15), nullable=False)  # "admin" o "estudiante"
    destinatario_id = db.Column(db.Integer, nullable=False)
    titulo = db.Column(db.String(150), nullable=False)
    mensaje = db.Column(db.String(500), nullable=False)
    enlace = db.Column(db.String(100))
    leida = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    creada_en = db.Column(db.DateTime, nullable=False, server_default=db.func.now())


class PagoRechazado(db.Model):
    """Intento de pago bloqueado por la validación automática, con sus motivos."""
    __tablename__ = "pagos_rechazados"
    id = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"), primary_key=True)
    beca_id = db.Column(db.Integer, db.ForeignKey("becas.id", ondelete="SET NULL"))
    estudiante_id = db.Column(db.Integer, db.ForeignKey("estudiantes.id", ondelete="SET NULL"))
    monto = db.Column(db.Numeric(10, 2))
    periodo = db.Column(db.String(40))
    fecha_pago = db.Column(db.Date)
    motivos = db.Column(JSON, nullable=False)
    politica_version = db.Column(db.Integer)
    creado_por_id = db.Column(db.Integer, db.ForeignKey("administradores.id", ondelete="SET NULL"))
    creado_en = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    beca = db.relationship("Beca")
    estudiante = db.relationship("Estudiante")


class AlertaDuplicado(db.Model):
    """Posible registro duplicado detectado automáticamente.

    ``tipo``: cuenta_bancaria, telefono o nombre_fecha. ``clave`` es el dato
    normalizado que se repite; ``estudiantes`` la lista de ids involucrados.
    """
    __tablename__ = "alertas_duplicado"
    __table_args__ = (db.UniqueConstraint("tipo", "clave", name="uq_alertas_duplicado_tipo_clave"),)
    id = db.Column(db.Integer, primary_key=True)
    tipo = db.Column(db.String(20), nullable=False)
    clave = db.Column(db.String(300), nullable=False)
    estudiantes = db.Column(JSON, nullable=False)
    estado = db.Column(db.String(15), nullable=False, default="pendiente", server_default="pendiente")
    nota = db.Column(db.String(500))
    detectada_en = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    actualizada_en = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    revisado_por_id = db.Column(db.Integer, db.ForeignKey("administradores.id", ondelete="SET NULL"))
    revisado_en = db.Column(db.DateTime)
    revisado_por = db.relationship("Administrador")
