from extensions import db


class Pago(db.Model):
    __tablename__ = "pagos"
    id = db.Column(db.Integer, primary_key=True)
    beca_id = db.Column(db.Integer, db.ForeignKey("becas.id"), nullable=False)
    monto = db.Column(db.Numeric(10, 2), nullable=False)
    fecha_pago = db.Column(db.Date, nullable=False)
    estado = db.Column(db.String(10), nullable=False, server_default="pendiente")
    beca = db.relationship("Beca", back_populates="pagos")
