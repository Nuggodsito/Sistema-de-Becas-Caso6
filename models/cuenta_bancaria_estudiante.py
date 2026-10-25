from extensions import db


class CuentaBancariaEstudiante(db.Model):
    __tablename__ = "cuentas_bancarias_estudiante"
    id = db.Column(db.BigInteger, primary_key=True)
    estudiante_id = db.Column(db.Integer, db.ForeignKey("estudiantes.id", ondelete="RESTRICT"), nullable=False)
    banco = db.Column(db.String(100), nullable=False)
    tipo_cuenta = db.Column(db.String(30), nullable=False)
    numero_cuenta = db.Column(db.String(50), nullable=False)
    titular = db.Column(db.String(150), nullable=False)
    estado = db.Column(db.String(20), nullable=False, server_default="activa")
    fecha_creacion = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    fecha_actualizacion = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    estudiante = db.relationship("Estudiante", backref=db.backref("cuentas_bancarias", lazy=True))
