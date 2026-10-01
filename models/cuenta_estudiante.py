from extensions import db


class CuentaEstudiante(db.Model):
    __tablename__ = "cuentas_estudiante"
    estudiante_id = db.Column(db.Integer, db.ForeignKey("estudiantes.id", ondelete="CASCADE"), primary_key=True)
    correo = db.Column(db.String(150), nullable=False, unique=True, index=True)
    contrasena_hash = db.Column(db.String(255), nullable=False)
    fecha_creacion = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    estudiante = db.relationship("Estudiante", back_populates="cuenta")
