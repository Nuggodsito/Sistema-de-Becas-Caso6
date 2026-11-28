import re

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from api import body, error, issue_token
from extensions import db
from models import Administrador, CentroAtencion, CuentaEstudiante, Documento, Estudiante, TipoDocumento
from routes.documento import store_upload, validate_upload
from storage import delete_file
from review_workflow import admin_availability, process_due_absences
from audit_log import register_admin_login, register_login_lockout
from politica import anios_residencia_minimos
from duplicados import detectar_y_avisar
from bloqueo_login import clave_cuenta, limpiar, mensaje_bloqueo, minutos_restantes, registrar_fallo
from identificacion import MENSAJE_CEDULA, cedula_canonica, cedula_valida, prefijo_cedula

bp = Blueprint("auth", __name__, url_prefix="/auth")


# La regla de cédulas vive en identificacion.py (y su copia en el navegador).
def normalize_student_identifier(value):
    return cedula_canonica(value)


def student_identifier_prefix(value):
    return prefijo_cedula(value)


def valid_student_identifier(value):
    return cedula_valida(value)


def student_identifier_column():
    return func.upper(func.replace(Estudiante.cedula, " ", ""))


def student_identifier_key(value):
    return cedula_canonica(value)


def valid_person_name(value):
    return bool(re.fullmatch(r"[^\W\d_]+(?:[ '\u2019.-][^\W\d_]+)*", value, re.UNICODE))


@bp.post("/login")
def login():
    data = body()
    identifier = data.get("usuario") or data.get("correo") if data else None
    password = data.get("contrasena") if data else None
    if not isinstance(identifier, str) or not isinstance(password, str):
        return error("Se requieren usuario o correo y contrasena como texto.", 400)
    identifier = identifier.strip()
    admin = db.session.query(Administrador).filter_by(usuario=identifier).first()
    if not admin and "@" in identifier:
        admin = db.session.query(Administrador).filter(
            func.lower(Administrador.correo) == identifier.lower()
        ).first()
    account = db.session.query(CuentaEstudiante).filter_by(correo=identifier.lower()).first()
    if not account and valid_student_identifier(identifier):
        account = db.session.query(CuentaEstudiante).join(Estudiante).filter(
            student_identifier_column() == student_identifier_key(identifier)
        ).first()

    # HU-48: una cuenta bloqueada no se revisa hasta que venza el bloqueo.
    lock_key = clave_cuenta(admin, account, identifier)
    blocked_minutes = minutos_restantes(lock_key)
    if blocked_minutes:
        return error(mensaje_bloqueo(blocked_minutes), 429)

    if admin and check_password_hash(admin.contrasena_hash, password):
        if not admin.activo:
            return error("Cuenta administrativa inactiva. Contacta a un administrador Senior.", 403)
        limpiar(lock_key)
        register_admin_login(admin)
        process_due_absences()
        availability = admin_availability(admin)
        return jsonify(token=issue_token(admin), token_type="Bearer", expires_in=current_app.config["TOKEN_TTL_SECONDS"],
                       rol=f"admin_{admin.rol}", usuario={"id": admin.id, "usuario": admin.usuario,
                                             "correo": admin.correo,
                                             "nombre_completo": admin.nombre_completo,
                                             "admin_role": admin.rol,
                                             "alcance": admin.alcance,
                                             "centro_atencion_id": admin.centro_atencion_id,
                                             "centro_atencion": admin.centro_atencion.nombre if admin.centro_atencion else None,
                                             "provincia": admin.centro_atencion.provincia if admin.centro_atencion else None,
                                             **availability}), 200
    if account and check_password_hash(account.contrasena_hash, password):
        limpiar(lock_key)
        db.session.commit()
        student = account.estudiante
        return jsonify(token=issue_token(account, "student"), token_type="Bearer",
                       expires_in=current_app.config["TOKEN_TTL_SECONDS"], rol="student",
                       usuario={"id": student.id, "nombre": student.nombre,
                                "apellido": student.apellido, "correo": account.correo}), 200

    locked_now, attempts_left = registrar_fallo(lock_key)
    if locked_now:
        register_login_lockout(lock_key, admin, account, identifier)
        db.session.commit()
        return error(mensaje_bloqueo(current_app.config.get("LOGIN_BLOQUEO_MINUTOS", 15)), 429)
    db.session.commit()
    plural = "intento" if attempts_left == 1 else "intentos"
    return error(f"Credenciales inválidas. Te quedan {attempts_left} {plural} antes de un bloqueo de "
                 f"{current_app.config.get('LOGIN_BLOQUEO_MINUTOS', 15)} minutos.", 401)


@bp.post("/registro-estudiante")
def registrar_cuenta_estudiante():
    data = request.form.to_dict() if request.mimetype == "multipart/form-data" else body()
    migration_certificate = request.files.get("constancia_migratoria")
    required = ("cedula", "nombre", "apellido", "correo", "telefono", "contrasena")
    if not data or any(not isinstance(data.get(field), str) or not data[field].strip() for field in required):
        return error("Complete cédula, nombre, apellido, correo y contraseña.", 400)
    center_id = data.get("centro_atencion_id")
    if isinstance(center_id, str) and center_id.isdecimal():
        center_id = int(center_id)
    if type(center_id) is not int:
        return error("Seleccione el centro de atención que le corresponde.", 400)
    center = db.session.get(CentroAtencion, center_id)
    if not center or not center.activo:
        return error("El centro de atención seleccionado no existe o está inactivo.", 400)
    cedula = normalize_student_identifier(data["cedula"])
    correo = data["correo"].strip().lower()
    password = data["contrasena"]
    if len(correo) > 150 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", correo):
        return error("Ingrese un correo válido.", 400)
    if len(password) < 8:
        return error("La contraseña debe tener al menos 8 caracteres.", 400)
    if not valid_student_identifier(cedula):
        return error(MENSAJE_CEDULA, 400)
    if len(cedula) > 20 or len(data["nombre"].strip()) > 100 or len(data["apellido"].strip()) > 100:
        return error("Revise la longitud de los datos ingresados.", 400)
    if not valid_person_name(data["nombre"].strip()) or not valid_person_name(data["apellido"].strip()):
        return error("Nombre y apellido solo pueden contener letras, espacios, apóstrofes y guiones.", 400)
    telefono_input = data["telefono"].strip()
    if not re.fullmatch(r"(?:\d{8}|\d{4}[- ]\d{4})", telefono_input):
        return error("El teléfono debe tener exactamente 8 dígitos.", 400)
    telefono = re.sub(r"[-\s]", "", telefono_input)

    prefix = student_identifier_prefix(cedula)
    years_of_residence = None
    if prefix == "E":
        raw_years = data.get("anios_residencia")
        # Llega como texto (formulario con archivo) o como número (JSON sin archivo).
        if type(raw_years) is int:
            raw_years = str(raw_years)
        if not isinstance(raw_years, str) or not re.fullmatch(r"\d+", raw_years):
            return error(f"Para el prefijo E, indique al menos {anios_residencia_minimos()} años de residencia en Panamá.", 400)
        years_of_residence = int(raw_years)
        if not anios_residencia_minimos() <= years_of_residence <= 120:
            return error(f"Para el prefijo E, la residencia debe ser de al menos {anios_residencia_minimos()} años "
                         "(política vigente).", 400)
    elif migration_certificate and migration_certificate.filename:
        return error("La certificación migratoria solo se requiere para documentos con prefijo E.", 400)

    if migration_certificate and not migration_certificate.filename:
        migration_certificate = None
    certificate_extension = None
    if migration_certificate:
        certificate_extension, upload_error = validate_upload(migration_certificate)
        if upload_error:
            return upload_error

    student = db.session.query(Estudiante).filter(
        student_identifier_column() == student_identifier_key(cedula)
    ).first()
    if student:
        # Reclamo de ficha previamente creada por un administrador: ambos datos deben coincidir.
        if not student.correo or student.correo.strip().lower() != correo:
            return error("La cédula existe, pero el correo no coincide con la ficha. Contacte al administrador para verificarla.", 409)
        if student.cuenta:
            return error("Esta ficha ya tiene una cuenta estudiantil.", 409)
        if student.centro_atencion_id and student.centro_atencion_id != center.id:
            return error("El centro de atención no coincide con la ficha existente. Contacte al administrador.", 409)
        if not student.centro_atencion_id:
            student.centro_atencion_id = center.id

    certificate_type = None
    verified_certificate_exists = False
    if prefix == "E":
        certificate_type = db.session.query(TipoDocumento).filter(
            func.lower(TipoDocumento.nombre) == "certificación migratoria".lower()
        ).first()
        if not certificate_type:
            return error("No está configurado el tipo de documento Certificación migratoria.", 400)
        if student:
            verified_certificate_exists = db.session.query(Documento.id).filter_by(
                estudiante_id=student.id,
                tipo_documento_id=certificate_type.id,
                estado="verificado",
            ).first() is not None
        if not verified_certificate_exists and not migration_certificate:
            return error(
                "Adjunte la certificación migratoria o use una ya verificada en su ficha.",
                400,
            )

    if not student:
        student = Estudiante(
            cedula=cedula,
            nombre=data["nombre"].strip(),
            apellido=data["apellido"].strip(),
            correo=correo,
            telefono=telefono,
            centro_atencion_id=center.id,
        )
        db.session.add(student)
        try:
            db.session.flush()
        except IntegrityError:
            db.session.rollback()
            return error("No se pudo crear la ficha; verifica que la cédula no esté duplicada.", 409)

    # El correo de acceso siempre queda sincronizado con el perfil vinculado.
    student.correo = correo
    if prefix == "E":
        student.es_extranjero = True
        student.nacionalidad = "extranjera"
        student.anios_residencia = years_of_residence
    account = CuentaEstudiante(estudiante_id=student.id, correo=correo,
                               contrasena_hash=generate_password_hash(password))
    db.session.add(account)
    stored_name = None
    if prefix == "E" and migration_certificate and not verified_certificate_exists:
        stored_name = store_upload(migration_certificate, certificate_extension)
        db.session.add(Documento(
            estudiante_id=student.id,
            tipo_documento_id=certificate_type.id,
            ruta_archivo=stored_name,
        ))
    db.session.flush()
    detectar_y_avisar()
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if stored_name:
            delete_file(stored_name)
        return error("No se pudo crear la cuenta; verifica si la cédula o el correo ya están registrados.", 409)
    except Exception:
        db.session.rollback()
        if stored_name:
            delete_file(stored_name)
        raise
    message = "Cuenta creada. Inicia sesión para completar tu solicitud."
    if prefix == "E" and not verified_certificate_exists:
        message = "Cuenta creada. La certificación migratoria quedó pendiente de verificación. Inicia sesión para completar tu solicitud."
    elif prefix == "E":
        message = "Cuenta creada; la certificación migratoria de tu ficha ya está verificada. Inicia sesión para completar tu solicitud."
    return jsonify(mensaje=message,
                   estudiante_id=student.id), 201
