from extensions import db


class Administrador(db.Model):
    __tablename__ = "administradores"
    id = db.Column(db.Integer, primary_key=True)
    usuario = db.Column(db.String(50), nullable=False, unique=True)
    correo = db.Column(db.String(150))
    contrasena_hash = db.Column(db.String(255), nullable=False)
    nombre_completo = db.Column(db.String(150))
    fecha_creacion = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
