from extensions import db
from sqlalchemy import BigInteger


class SolicitudBeca(db.Model):
    __tablename__ = "solicitudes_beca"
    id = db.Column(BigInteger().with_variant(db.Integer, "sqlite"), primary_key=True)
    estudiante_id = db.Column(db.Integer, db.ForeignKey("estudiantes.id", ondelete="CASCADE"), nullable=False, index=True)
    programa_solicitado = db.Column(db.String(40), nullable=False)
    convocatoria = db.Column(db.String(80), nullable=False)
    estado = db.Column(db.String(20), nullable=False, server_default="en_revision")
    datos = db.Column(db.JSON, nullable=False, default=dict)
    observaciones_admin = db.Column(db.Text)
    fecha_solicitud = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    fecha_actualizacion = db.Column(db.DateTime, nullable=False, server_default=db.func.now(), onupdate=db.func.now())
    estudiante = db.relationship("Estudiante", back_populates="solicitudes")
    documentos = db.relationship("Documento", back_populates="solicitud")
