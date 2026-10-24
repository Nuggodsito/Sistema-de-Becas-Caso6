from extensions import db
from sqlalchemy import BigInteger


class AusenciaAdministrador(db.Model):
    __tablename__ = "ausencias_administrador"

    id = db.Column(db.Integer, primary_key=True)
    administrador_id = db.Column(
        db.Integer,
        db.ForeignKey("administradores.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    fecha_inicio = db.Column(db.Date, nullable=False)
    fecha_fin = db.Column(db.Date, nullable=False)
    estado = db.Column(db.String(20), nullable=False, default="programada", server_default="programada")
    motivo = db.Column(db.String(500))
    creado_por_id = db.Column(db.Integer, db.ForeignKey("administradores.id", ondelete="RESTRICT"))
    fecha_creacion = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    fecha_cancelacion = db.Column(db.DateTime)
    cancelado_por_id = db.Column(db.Integer, db.ForeignKey("administradores.id", ondelete="RESTRICT"))
    procesada_inicio_at = db.Column(db.DateTime)

    administrador = db.relationship("Administrador", foreign_keys=[administrador_id])
    creado_por = db.relationship("Administrador", foreign_keys=[creado_por_id])
    cancelado_por = db.relationship("Administrador", foreign_keys=[cancelado_por_id])


class HistorialAsignacionSolicitud(db.Model):
    __tablename__ = "historial_asignaciones_solicitud"

    id = db.Column(BigInteger().with_variant(db.Integer, "sqlite"), primary_key=True)
    solicitud_id = db.Column(
        db.BigInteger,
        db.ForeignKey("solicitudes_beca.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    rol_revisor = db.Column(db.String(20), nullable=False)
    accion = db.Column(db.String(20), nullable=False)
    revisor_anterior_id = db.Column(db.Integer, db.ForeignKey("administradores.id", ondelete="RESTRICT"))
    revisor_nuevo_id = db.Column(db.Integer, db.ForeignKey("administradores.id", ondelete="RESTRICT"))
    realizado_por_id = db.Column(db.Integer, db.ForeignKey("administradores.id", ondelete="RESTRICT"))
    motivo = db.Column(db.String(500))
    fecha_evento = db.Column(db.DateTime, nullable=False, server_default=db.func.now())

    solicitud = db.relationship("SolicitudBeca")
    revisor_anterior = db.relationship("Administrador", foreign_keys=[revisor_anterior_id])
    revisor_nuevo = db.relationship("Administrador", foreign_keys=[revisor_nuevo_id])
    realizado_por = db.relationship("Administrador", foreign_keys=[realizado_por_id])
