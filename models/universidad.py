from extensions import db


class Universidad(db.Model):
    __tablename__ = "universidades"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(150), nullable=False)
    tipo = db.Column(db.String(10), nullable=False)
