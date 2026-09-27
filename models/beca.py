from extensions import db


class Beca(db.Model):
    __tablename__ = "becas"
    id = db.Column(db.Integer, primary_key=True)
    estudiante_id = db.Column(db.Integer, db.ForeignKey("estudiantes.id"), nullable=False)
    tipo_beca_id = db.Column(db.Integer, db.ForeignKey("tipos_beca.id"), nullable=False)
    fecha_otorgamiento = db.Column(db.Date, nullable=False)
    estado = db.Column(db.String(10), nullable=False, server_default="activa")
    estudiante = db.relationship("Estudiante", back_populates="becas")
    tipo_beca = db.relationship("TipoBeca")
    pagos = db.relationship("Pago", back_populates="beca")
