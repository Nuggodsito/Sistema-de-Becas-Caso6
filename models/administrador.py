from extensions import db


class Administrador(db.Model):
    __tablename__ = "administradores"
    id = db.Column(db.Integer, primary_key=True)
    usuario = db.Column(db.String(50), nullable=False, unique=True)
    correo = db.Column(db.String(150))
    contrasena_hash = db.Column(db.String(255), nullable=False)
    nombre_completo = db.Column(db.String(150))
    rol = db.Column(db.String(20), nullable=False, default="junior", server_default="junior")
    centro_atencion_id = db.Column(db.Integer, db.ForeignKey("centros_atencion.id", ondelete="RESTRICT"))
    alcance = db.Column(db.String(20), nullable=False, default="centro", server_default="centro")
    activo = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    fecha_creacion = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    centro_atencion = db.relationship("CentroAtencion")
