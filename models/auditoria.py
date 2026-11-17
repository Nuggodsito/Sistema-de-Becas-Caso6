from extensions import db


class RegistroAuditoria(db.Model):
    __tablename__ = "registros_auditoria"
    __table_args__ = (
        db.Index("ix_registros_auditoria_centro_fecha", "centro_atencion_id", "fecha_evento"),
        db.Index("ix_registros_auditoria_admin_fecha", "administrador_id", "fecha_evento"),
        db.Index("ix_registros_auditoria_accion_fecha", "accion", "fecha_evento"),
        db.Index("ix_registros_auditoria_beneficiario_fecha", "beneficiario_id", "fecha_evento"),
    )

    id = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"), primary_key=True)
    administrador_id = db.Column(
        db.Integer, db.ForeignKey("administradores.id", ondelete="SET NULL"),
    )
    administrador_usuario = db.Column(db.String(50), nullable=False)
    administrador_nombre = db.Column(db.String(150))
    administrador_rol = db.Column(db.String(20), nullable=False)
    centro_atencion_id = db.Column(db.Integer, nullable=False)
    accion = db.Column(db.String(30), nullable=False)
    modulo = db.Column(db.String(80), nullable=False)
    registro_tipo = db.Column(db.String(80), nullable=False)
    registro_id = db.Column(db.String(100))
    beneficiario_id = db.Column(db.Integer)
    beneficiario = db.Column(db.String(250))
    valores_anteriores = db.Column(db.JSON)
    valores_nuevos = db.Column(db.JSON)
    direccion_ip = db.Column(db.String(64))
    navegador = db.Column(db.String(500))
    ruta = db.Column(db.String(300), nullable=False)
    metodo_http = db.Column(db.String(10), nullable=False)
    fecha_evento = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
