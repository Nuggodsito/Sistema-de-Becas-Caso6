from extensions import db


class Estudiante(db.Model):
    __tablename__ = "estudiantes"
    id = db.Column(db.Integer, primary_key=True)
    cedula = db.Column(db.String(20), nullable=False, unique=True)
    nombre = db.Column(db.String(100), nullable=False)
    apellido = db.Column(db.String(100), nullable=False)
    universidad_id = db.Column(db.Integer, db.ForeignKey("centros_educativos.id"))
    correo = db.Column(db.String(150))
    telefono = db.Column(db.String(20))
    fecha_registro = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    universidad = db.relationship("Universidad")
    becas = db.relationship("Beca", back_populates="estudiante")
    documentos = db.relationship("Documento", back_populates="estudiante")