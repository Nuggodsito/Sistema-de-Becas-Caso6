from extensions import db


class Universidad(db.Model):
    __tablename__ = "universidades"
    __tablename__ = "centros_educativos"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(150), nullable=False)
    tipo = db.Column(db.String(10), nullable=False)