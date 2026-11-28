from extensions import db


class Pago(db.Model):
    __tablename__ = "pagos"
    id = db.Column(db.Integer, primary_key=True)
    beca_id = db.Column(db.Integer, db.ForeignKey("becas.id"), nullable=False)
    monto = db.Column(db.Numeric(10, 2), nullable=False)
    fecha_pago = db.Column(db.Date, nullable=False)
    estado = db.Column(db.String(24), nullable=False, server_default="pendiente")
    cuenta_bancaria_id = db.Column(db.BigInteger, db.ForeignKey("cuentas_bancarias_estudiante.id", ondelete="RESTRICT"))
    periodo = db.Column(db.String(40))
    politica_version = db.Column(db.Integer)
    referencia_simulacion = db.Column(db.String(40), unique=True)
    fecha_ejecucion_simulada = db.Column(db.DateTime)
    creado_por_id = db.Column(db.Integer, db.ForeignKey("administradores.id", ondelete="RESTRICT"))
    simulado_por_id = db.Column(db.Integer, db.ForeignKey("administradores.id", ondelete="RESTRICT"))
    beca = db.relationship("Beca", back_populates="pagos")
    cuenta_bancaria = db.relationship("CuentaBancariaEstudiante")
    historial = db.relationship(
        "HistorialPago",
        back_populates="pago",
        order_by="HistorialPago.fecha_evento.desc(), HistorialPago.id.desc()",
    )
