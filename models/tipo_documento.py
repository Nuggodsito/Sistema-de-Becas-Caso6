from extensions import db


class TipoDocumento(db.Model):
    __tablename__ = "tipos_documento"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
