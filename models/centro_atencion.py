from extensions import db


class CentroAtencion(db.Model):
    __tablename__ = "centros_atencion"
    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(50), nullable=False, unique=True)
    nombre = db.Column(db.String(150), nullable=False)
    provincia = db.Column(db.String(30), nullable=False, index=True)
    tipo = db.Column(db.String(30), nullable=False)
    activo = db.Column(db.Boolean, nullable=False, server_default=db.true())

