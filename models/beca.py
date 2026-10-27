from extensions import db


class Beca(db.Model):
    __tablename__ = "becas"
    __table_args__ = (db.Index("uq_becas_solicitud_id", "solicitud_id", unique=True),)
    id = db.Column(db.Integer, primary_key=True)
    estudiante_id = db.Column(db.Integer, db.ForeignKey("estudiantes.id"), nullable=False)
    tipo_beca_id = db.Column(db.Integer, db.ForeignKey("tipos_beca.id"), nullable=False)
    fecha_otorgamiento = db.Column(db.Date, nullable=False)
    estado = db.Column(db.String(10), nullable=False, server_default="activa")
    solicitud_id = db.Column(db.BigInteger, db.ForeignKey("solicitudes_beca.id", ondelete="SET NULL"))
    estudiante = db.relationship("Estudiante", back_populates="becas")
    tipo_beca = db.relationship("TipoBeca")
    solicitud = db.relationship("SolicitudBeca")
    pagos = db.relationship("Pago", back_populates="beca")
