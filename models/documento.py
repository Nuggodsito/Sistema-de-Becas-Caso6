from extensions import db
from sqlalchemy import BigInteger


class Documento(db.Model):
    __tablename__ = "documentos"
    id = db.Column(db.Integer, primary_key=True)
    estudiante_id = db.Column(db.Integer, db.ForeignKey("estudiantes.id"), nullable=False)
    solicitud_id = db.Column(BigInteger().with_variant(db.Integer, "sqlite"),
                             db.ForeignKey("solicitudes_beca.id", ondelete="CASCADE"))
    tipo_documento_id = db.Column(db.Integer, db.ForeignKey("tipos_documento.id"), nullable=False)
    ruta_archivo = db.Column(db.String(255), nullable=False)
    fecha_carga = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    estado = db.Column(db.String(15), nullable=False, server_default="pendiente")
    # Revisión (HU-45): motivo obligatorio al rechazar, quién revisó y cuándo.
    observacion = db.Column(db.String(500))
    revisado_por_id = db.Column(db.Integer, db.ForeignKey("administradores.id", ondelete="SET NULL"))
    fecha_revision = db.Column(db.DateTime)
    estudiante = db.relationship("Estudiante", back_populates="documentos")
    tipo_documento = db.relationship("TipoDocumento")
    solicitud = db.relationship("SolicitudBeca", back_populates="documentos")
