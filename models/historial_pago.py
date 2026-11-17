from extensions import db


class HistorialPago(db.Model):
    __tablename__ = "historial_pagos"
    id = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"), primary_key=True)
    pago_id = db.Column(db.Integer, db.ForeignKey("pagos.id", ondelete="RESTRICT"), nullable=False)
    estado_anterior = db.Column(db.String(24))
    estado_nuevo = db.Column(db.String(24), nullable=False)
    realizado_por_id = db.Column(db.Integer, db.ForeignKey("administradores.id", ondelete="RESTRICT"))
    nota = db.Column(db.String(500))
    fecha_evento = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    pago = db.relationship("Pago", back_populates="historial")
