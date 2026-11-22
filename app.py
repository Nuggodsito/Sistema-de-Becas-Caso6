from flask import Flask, current_app, jsonify
from flask_cors import CORS
from sqlalchemy.exc import IntegrityError

from config import Config
from extensions import db
from routes.auth import bp as auth_bp
from routes.estudiantes import bp as estudiantes_bp
from routes.becas import bp as becas_bp
from routes.pagos import bp as pagos_bp
from routes.documento import bp as documentos_bp
from routes.solicitudes import bp as solicitudes_bp
from routes.administradores import bp as administradores_bp
from routes.auditoria import bp as auditoria_bp
from audit_log import register_audit_listeners


def create_app(config_object=Config):
    app = Flask(__name__)
    app.config.from_object(config_object)
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError("Falta DATABASE_URL en el entorno o en .env")
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("Falta SECRET_KEY en el entorno o en .env")

    db.init_app(app)
    register_audit_listeners()
    allowed_origins = {
        *(origin.strip().rstrip("/") for origin in app.config["FRONTEND_ORIGIN"].split(",") if origin.strip()),
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    }
    CORS(app, resources={r"/*": {"origins": list(allowed_origins)}},
         allow_headers=["Content-Type", "Authorization"], methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
    for blueprint in (auth_bp, estudiantes_bp, becas_bp, pagos_bp, documentos_bp, solicitudes_bp, administradores_bp, auditoria_bp):
        app.register_blueprint(blueprint)

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify(error="Ruta no encontrada."), 404

    @app.errorhandler(405)
    def method_not_allowed(_error):
        return jsonify(error="Método HTTP no permitido."), 405

    @app.errorhandler(413)
    def too_large(_error):
        limit = current_app.config.get("MAX_UPLOAD_MB", 4)
        return jsonify(error=f"El archivo supera el límite de {limit} MB."), 413

    @app.errorhandler(500)
    def internal_error(_error):
        db.session.rollback()
        return jsonify(error="Error interno del servidor."), 500

    @app.errorhandler(IntegrityError)
    def integrity_error(_error):
        db.session.rollback()
        return jsonify(error="La operación entra en conflicto con datos existentes."), 409

    return app


app = create_app()

if __name__ == "__main__":
    app.run()
