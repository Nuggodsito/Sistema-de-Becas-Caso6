from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from functools import wraps

from flask import jsonify, request, current_app, g
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer


def error(message, status):
    return jsonify(error=message), status


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def parse_date(value):
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def signed_serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="admin-api-token")


def issue_token(user, role="admin"):
    if role == "admin":
        return signed_serializer().dumps({"role": role, "admin_id": user.id, "usuario": user.usuario})
    return signed_serializer().dumps({"role": role, "student_id": user.estudiante_id, "correo": user.correo})


def _require_role(role):
    def decorator(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            header = request.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                return error("Se requiere un token Bearer válido.", 401)
            try:
                claims = signed_serializer().loads(header[7:], max_age=current_app.config["TOKEN_TTL_SECONDS"])
            except (BadSignature, SignatureExpired):
                return error("Token inválido o expirado.", 401)
            # Tokens anteriores al portal solo contenían admin_id.
            actual_role = claims.get("role", "admin" if claims.get("admin_id") else None)
            if actual_role != role:
                return error("No tienes permisos para realizar esta acción.", 403)
            g.auth_claims = claims
            return fn(*args, **kwargs)
        return wrapped
    return decorator


def require_auth(fn):
    return _require_role("admin")(fn)


def require_student(fn):
    return _require_role("student")(fn)


def iso(value):
    return value.isoformat() if value is not None else None


def student_json(s, include_profile=False):
    result = {"id": s.id, "cedula": s.cedula, "nombre": s.nombre, "apellido": s.apellido,
              "universidad_id": s.universidad_id, "universidad": s.universidad.nombre if s.universidad else None,
              "centro_educativo": s.centro_educativo, "correo": s.correo,
              "telefono": s.telefono, "provincia": s.provincia,
              "fecha_registro": iso(s.fecha_registro)}
    if include_profile:
        result.update({
            "fecha_nacimiento": iso(s.fecha_nacimiento), "sexo": s.sexo,
            "tipo_identificacion": s.tipo_identificacion, "nacionalidad": s.nacionalidad,
            "pais_origen": s.pais_origen,
            "es_extranjero": s.es_extranjero, "anios_residencia": s.anios_residencia,
            "representante_nombre": s.representante_nombre,
            "representante_cedula": s.representante_cedula,
            "representante_parentesco": s.representante_parentesco,
            "representante_telefono": s.representante_telefono,
            "provincia": s.provincia,
            "tipo_centro": s.tipo_centro,
            "nivel_educativo": s.nivel_educativo, "programa_solicitado": s.programa_solicitado,
            "carrera": s.carrera, "tipo_carrera": s.tipo_carrera,
            "promedio_academico": str(s.promedio_academico) if s.promedio_academico is not None else None,
            "indice_academico": str(s.indice_academico) if s.indice_academico is not None else None,
            "ingreso_familiar": str(s.ingreso_familiar) if s.ingreso_familiar is not None else None,
            "personas_hogar": s.personas_hogar, "tiene_discapacidad": s.tiene_discapacidad,
            "detalle_discapacidad": s.detalle_discapacidad, "banco": s.banco,
            "tipo_cuenta_bancaria": s.tipo_cuenta_bancaria,
            "numero_cuenta": s.numero_cuenta, "titular_cuenta": s.titular_cuenta,
        })
    return result


def scholarship_json(b):
    return {"id": b.id, "estudiante_id": b.estudiante_id, "tipo_beca_id": b.tipo_beca_id,
            "tipo_beca": b.tipo_beca.nombre, "fecha_otorgamiento": iso(b.fecha_otorgamiento), "estado": b.estado}


def payment_json(p):
    return {"id": p.id, "beca_id": p.beca_id, "monto": str(p.monto), "fecha_pago": iso(p.fecha_pago), "estado": p.estado}


def document_json(d):
    return {"id": d.id, "estudiante_id": d.estudiante_id, "tipo_documento_id": d.tipo_documento_id,
            "tipo_documento": d.tipo_documento.nombre, "ruta_archivo": d.ruta_archivo,
            "fecha_carga": iso(d.fecha_carga), "estado": d.estado}
