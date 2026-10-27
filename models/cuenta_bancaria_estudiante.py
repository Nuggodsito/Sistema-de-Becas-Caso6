from extensions import db


class CuentaBancariaEstudiante(db.Model):
    __tablename__ = "cuentas_bancarias_estudiante"
    id = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"), primary_key=True)
    estudiante_id = db.Column(db.Integer, db.ForeignKey("estudiantes.id", ondelete="RESTRICT"), nullable=False)
    banco = db.Column(db.String(100), nullable=False)
    tipo_cuenta = db.Column(db.String(30), nullable=False)
    numero_cuenta = db.Column(db.String(50), nullable=False)
    titular = db.Column(db.String(150), nullable=False)
    estado = db.Column(db.String(20), nullable=False, server_default="activa")
    titular_unico_confirmado = db.Column(db.Boolean, nullable=False, server_default=db.false())
    certificacion_ruta = db.Column(db.String(255))
    certificacion_nombre_archivo = db.Column(db.String(255))
    certificacion_estado = db.Column(db.String(30), nullable=False, server_default="faltante")
    certificacion_fecha_revision = db.Column(db.DateTime)
    certificacion_revisada_por_id = db.Column(
        db.Integer, db.ForeignKey("administradores.id", ondelete="SET NULL"),
    )
    certificacion_observacion = db.Column(db.String(1000))
    fecha_creacion = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    fecha_actualizacion = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    estudiante = db.relationship("Estudiante", backref=db.backref("cuentas_bancarias", lazy=True))
    certificacion_revisada_por = db.relationship("Administrador")
