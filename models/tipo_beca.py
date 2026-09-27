from extensions import db


class TipoBeca(db.Model):
    __tablename__ = "tipos_beca"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
