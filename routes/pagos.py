from datetime import datetime
from decimal import Decimal, InvalidOperation

from flask import Blueprint, g, jsonify, request

from api import (admin_can_access_student, body, error, mask_account_number,
                 parse_date, payment_json, require_admin_role, require_auth,
                 require_student)
from extensions import db
from models import (Administrador, Beca, CuentaBancariaEstudiante, Estudiante,
                    HistorialPago, Pago)

from audit_log import registrar_accion
from duplicados import detectar_y_avisar
from models import PagoRechazado
from politica import NOMBRE_PROGRAMA, monto_programa, periodo_de, politica_vigente
from review_workflow import bogota_now
from trazabilidad import notificar, registrar_evento
from routes.documento import store_upload, validate_upload
from storage import delete_file, is_valid_name, send_stored_file
from werkzeug.utils import secure_filename

bp = Blueprint("pagos", __name__)


def _money(value):
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent < -2 or amount >= Decimal("100000000"):
            raise InvalidOperation
        return amount
    except (InvalidOperation, ValueError, TypeError):
        return None


def _record(pago, old_state, new_state, note=None):
    db.session.add(HistorialPago(
        pago=pago, estado_anterior=old_state, estado_nuevo=new_state,
        realizado_por_id=g.auth_claims.get("admin_id"), nota=note,
    ))


def _student_account(account):
    if not account:
        return None
    return {
        "id": account.id,
        "banco": account.banco,
        "tipo_cuenta": account.tipo_cuenta,
        "titular": account.titular,
        "numero_mascara": mask_account_number(account.numero_cuenta),
        "titular_unico_confirmado": account.titular_unico_confirmado,
        "certificacion_estado": account.certificacion_estado,
        "certificacion_nombre_archivo": account.certificacion_nombre_archivo,
        "certificacion_disponible": bool(account.certificacion_ruta),
        "certificacion_fecha_revision": account.certificacion_fecha_revision.isoformat()
            if account.certificacion_fecha_revision else None,
        "certificacion_observacion": account.certificacion_observacion,
    }

@bp.get("/pagos/gestion")
@require_admin_role("senior")
def gestion():
    rows = (db.session.query(Beca).filter(Beca.estado == "activa")
            .order_by(Beca.id.desc()).all())
    scholarships = []
    for scholarship in rows:
        student = scholarship.estudiante
        if not admin_can_access_student(student):
            continue
        account = (db.session.query(CuentaBancariaEstudiante)
                   .filter_by(estudiante_id=student.id, estado="activa").first())
        programa = programa_de_beca(scholarship)
        monto = monto_programa(programa) if programa else None
        scholarships.append({
            "beca": {"id": scholarship.id, "tipo_beca": scholarship.tipo_beca.nombre,
                     "estado": scholarship.estado, "programa": programa,
                     "monto_politica": f"{monto:.2f}" if monto is not None else None},
            "estudiante": {"id": student.id, "nombre": student.nombre, "apellido": student.apellido,
                           "cedula": student.cedula},
            "cuenta_bancaria": _student_account(account),
        })
    payments = (db.session.query(Pago).join(Beca).order_by(Pago.fecha_pago.desc(), Pago.id.desc()).all())
    from routes.gobierno import pago_rechazado_json

    rechazados = db.session.query(PagoRechazado).order_by(PagoRechazado.creado_en.desc()).limit(50).all()
    vigente = politica_vigente()
    return jsonify({"becas_activas": scholarships,
                    "pagos": [payment_json(p) for p in payments if admin_can_access_student(p.beca.estudiante)],
                    "intentos_rechazados": [pago_rechazado_json(r) for r in rechazados],
                    "politica": {"version": vigente.version, "periodicidad": vigente.valores.get("periodicidad_pago"),
                                 "periodo_actual": periodo_de(bogota_now().date())}})


def programa_de_beca(scholarship):
    """Programa de la beca: el de la solicitud que la originó o, si no hay, el del tipo de beca."""
    if scholarship.solicitud is not None:
        return scholarship.solicitud.programa_solicitado
    nombre = (scholarship.tipo_beca.nombre if scholarship.tipo_beca else "").casefold()
    return next((programa for programa, etiqueta in NOMBRE_PROGRAMA.items() if etiqueta.casefold() == nombre), None)


def validar_pago(scholarship, amount, period):
    """Validación automática de pagos. Devuelve la lista de motivos de bloqueo."""
    motivos = []
    if scholarship is None or scholarship.estado != "activa":
        motivos.append({"codigo": "beca_inactiva",
                        "mensaje": "La beca no está activa (o no existe); solo se paga a becas activas."})
        return motivos
    repetido = (db.session.query(Pago.id).filter(Pago.beca_id == scholarship.id, Pago.periodo == period,
                                                  Pago.estado.notin_(("cancelado", "fallido_simulado"))).first())
    if repetido:
        motivos.append({"codigo": "periodo_duplicado",
                        "mensaje": f"Ya existe un pago de esta beca para el periodo {period}."})
    programa = programa_de_beca(scholarship)
    esperado = monto_programa(programa) if programa else None
    if esperado is not None and amount != esperado:
        motivos.append({"codigo": "monto_distinto",
                        "mensaje": f"El monto B/. {amount:.2f} no coincide con el de la política vigente "
                                   f"(v{politica_vigente().version}): B/. {esperado:.2f} para {NOMBRE_PROGRAMA[programa]}."})
    account = (db.session.query(CuentaBancariaEstudiante)
               .filter_by(estudiante_id=scholarship.estudiante_id, estado="activa").first())
    if not account or not account.titular_unico_confirmado or account.certificacion_estado != "verificada":
        motivos.append({"codigo": "cuenta_no_verificada",
                        "mensaje": "La cuenta bancaria del estudiante no está verificada por un Senior."})
    return motivos


@bp.post("/pagos")
@require_admin_role("senior")
def crear():
    data = body()
    if not data or type(data.get("beca_id")) is not int:
        return error("beca_id es requerido y debe ser entero.", 400)
    amount = _money(data.get("monto"))
    if amount is None:
        return error("monto debe ser un numero positivo con maximo dos decimales.", 400)
    pay_date = parse_date(data.get("fecha_pago"))
    if not pay_date:
        return error("fecha_pago debe tener formato YYYY-MM-DD.", 400)
    # El periodo lo define la periodicidad de la política vigente, no quien registra el pago.
    period = periodo_de(pay_date)
    scholarship = db.session.get(Beca, data["beca_id"])
    version = politica_vigente().version
    motivos = validar_pago(scholarship, amount, period)
    if motivos:
        rechazo = PagoRechazado(beca_id=scholarship.id if scholarship else None,
                                estudiante_id=scholarship.estudiante_id if scholarship else None,
                                monto=amount, periodo=period, fecha_pago=pay_date, motivos=motivos,
                                politica_version=version, creado_por_id=g.auth_claims["admin_id"])
        db.session.add(rechazo)
        db.session.flush()
        registrar_accion("pago_bloqueado", "Pagos", "Intento de pago rechazado", rechazo.id,
                         despues={"monto": f"{amount:.2f}", "periodo": period,
                                  "motivos": [m["mensaje"] for m in motivos], "politica": f"v{version}"},
                         estudiante=scholarship.estudiante if scholarship else None)
        db.session.commit()
        return jsonify(error="Pago bloqueado: " + " ".join(m["mensaje"] for m in motivos),
                       motivos=motivos, intento_rechazado_id=rechazo.id), 422
    account = (db.session.query(CuentaBancariaEstudiante)
               .filter_by(estudiante_id=scholarship.estudiante_id, estado="activa").first())
    p = Pago(beca_id=scholarship.id, cuenta_bancaria_id=account.id, monto=amount,
             fecha_pago=pay_date, periodo=period, politica_version=version,
             estado="pendiente", creado_por_id=g.auth_claims["admin_id"])
    db.session.add(p)
    db.session.flush()
    _record(p, None, p.estado, f"Pago simulado programado (política v{version})")
    db.session.commit()
    return jsonify(payment_json(p)), 201


@bp.post("/pagos/<int:payment_id>/simular")
@require_admin_role("senior")
def simular(payment_id):
    data = body()
    if not data or data.get("resultado") not in {"exitoso", "fallido"}:
        return error("resultado debe ser 'exitoso' o 'fallido'.", 400)
    p = db.session.get(Pago, payment_id)
    if not p:
        return error("Pago no encontrado.", 404)
    if not admin_can_access_student(p.beca.estudiante):
        return error("No tienes acceso a pagos de otro centro o provincia.", 403)
    if p.estado != "pendiente":
        return error("Solo se puede simular un pago pendiente.", 409)
    old = p.estado
    p.estado = "pagado_simulado" if data["resultado"] == "exitoso" else "fallido_simulado"
    p.fecha_ejecucion_simulada = datetime.now()
    p.simulado_por_id = g.auth_claims["admin_id"]
    p.referencia_simulacion = f"SIM-{p.fecha_ejecucion_simulada:%Y}-{p.id:06d}"
    _record(p, old, p.estado, "Resultado academico simulado; no hubo transferencia bancaria")
    if p.estado == "pagado_simulado":
        detalle = f"Pago de B/. {p.monto:.2f} del periodo {p.periodo} (referencia {p.referencia_simulacion})."
        if p.beca.solicitud is not None:
            registrar_evento(p.beca.solicitud, "pagada", actor_id=g.auth_claims["admin_id"], motivo=detalle)
        else:
            notificar("estudiante", p.beca.estudiante_id, "Recibiste un pago", detalle, "#perfil-estudiante")
    db.session.commit()
    return jsonify(payment_json(p))


@bp.post("/pagos/<int:payment_id>/cancelar")
@require_admin_role("senior")
def cancelar(payment_id):
    p = db.session.get(Pago, payment_id)
    if not p:
        return error("Pago no encontrado.", 404)
    if not admin_can_access_student(p.beca.estudiante):
        return error("No tienes acceso a pagos de otro centro o provincia.", 403)
    if p.estado != "pendiente":
        return error("Solo se pueden cancelar pagos pendientes.", 409)
    old = p.estado
    p.estado = "cancelado"
    _record(p, old, p.estado, "Pago cancelado por un Senior")
    db.session.commit()
    return jsonify(payment_json(p))


@bp.patch("/pagos/<int:payment_id>/estado")
@require_auth
def estado(payment_id):
    return error("El estado se cambia mediante las acciones de simulacion o cancelacion disponibles para Senior.", 410)


@bp.get("/estudiantes/<int:student_id>/pagos")
@require_auth
def historial(student_id):
    student = db.session.get(Estudiante, student_id)
    if not student:
        return error("Estudiante no encontrado.", 404)
    if not admin_can_access_student(student):
        return error("No tienes acceso a pagos de otro centro o provincia.", 403)
    rows = (db.session.query(Pago).join(Beca).filter(Beca.estudiante_id == student_id)
            .order_by(Pago.fecha_pago.desc(), Pago.id.desc()).all())
    return jsonify([payment_json(p) for p in rows])


@bp.get("/estudiante/pagos")
@require_student
def historial_estudiante():
    student_id = g.auth_claims.get("student_id")
    rows = (db.session.query(Pago).join(Beca).filter(Beca.estudiante_id == student_id)
            .order_by(Pago.fecha_pago.desc(), Pago.id.desc()).all())
    return jsonify([payment_json(p) for p in rows])


@bp.get("/estudiante/cuenta-bancaria")
@require_student
def obtener_cuenta_estudiante():
    student_id = g.auth_claims.get("student_id")
    account = (db.session.query(CuentaBancariaEstudiante)
               .filter_by(estudiante_id=student_id, estado="activa").first())
    return jsonify(_student_account(account))


@bp.post("/estudiante/cuenta-bancaria")
@require_student
def guardar_cuenta_con_certificacion():
    data = request.form
    keys = ("banco", "tipo_cuenta", "numero_cuenta", "titular")
    if any(not isinstance(data.get(key), str) or not data[key].strip() for key in keys):
        return error("Complete banco, tipo, numero de cuenta y titular.", 400)
    limits = dict(zip(keys, (100, 30, 50, 150)))
    if any(len(data[key].strip()) > limits[key] for key in keys):
        return error("Uno o mas datos de la cuenta superan el limite permitido.", 400)
    if data["tipo_cuenta"].strip() not in {"ahorro", "corriente", "otro"}:
        return error("tipo_cuenta debe ser ahorro, corriente u otro.", 400)
    if data.get("titular_unico_confirmado") != "true":
        return error("Confirme que usted es el unico titular de la cuenta.", 400)

    upload = request.files.get("certificacion")
    if not upload or not upload.filename:
        return error("Adjunta la certificacion bancaria original en PDF.", 400)
    extension, upload_error = validate_upload(upload)
    if upload_error:
        return upload_error
    if extension != "pdf":
        return error("La certificacion bancaria debe ser un archivo PDF original.", 400)
    original_name = secure_filename(upload.filename or "")[:255]
    if not original_name:
        return error("El nombre del archivo PDF no es valido.", 400)

    student_id = g.auth_claims.get("student_id")
    old = (db.session.query(CuentaBancariaEstudiante)
           .filter_by(estudiante_id=student_id, estado="activa").first())
    same_account = bool(old and all(getattr(old, key) == data[key].strip() for key in keys))
    replaced_file = old.certificacion_ruta if same_account and old.certificacion_ruta else None
    if replaced_file and not is_valid_name(replaced_file):
        return error("La ruta de la certificacion guardada no es valida.", 400)

    stored_name = store_upload(upload, "pdf")

    if same_account:
        account = old
    else:
        if old:
            old.estado = "inactiva"
            old.fecha_actualizacion = datetime.now()
        account = CuentaBancariaEstudiante(
            estudiante_id=student_id,
            banco=data["banco"].strip(),
            tipo_cuenta=data["tipo_cuenta"].strip(),
            numero_cuenta=data["numero_cuenta"].strip(),
            titular=data["titular"].strip(),
            estado="activa",
        )
        db.session.add(account)
    account.titular_unico_confirmado = True
    account.certificacion_ruta = stored_name
    account.certificacion_nombre_archivo = original_name
    account.certificacion_estado = "pendiente_revision"
    account.certificacion_fecha_revision = None
    account.certificacion_revisada_por_id = None
    account.certificacion_observacion = None
    account.fecha_actualizacion = datetime.now()
    detectar_y_avisar()
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        delete_file(stored_name)
        raise
    if replaced_file:
        delete_file(replaced_file)
    return jsonify(_student_account(account)), 201


@bp.put("/estudiante/cuenta-bancaria")
@require_student
def actualizar_cuenta_estudiante():
    data = body()
    keys = ("banco", "tipo_cuenta", "numero_cuenta", "titular")
    if not data or any(not isinstance(data.get(key), str) or not data[key].strip() for key in keys):
        return error("Indica banco, tipo de cuenta, numero de cuenta y titular.", 400)
    if data.get("titular_unico_confirmado") is not True:
        return error("Confirme que usted es el unico titular de la cuenta.", 400)
    limits = dict(zip(keys, (100, 30, 50, 150)))
    if any(len(data[key].strip()) > limits[key] for key in keys):
        return error("Uno o mas datos de la cuenta superan el limite permitido.", 400)
    if data["tipo_cuenta"].strip() not in {"ahorro", "corriente", "otro"}:
        return error("tipo_cuenta debe ser ahorro, corriente u otro.", 400)
    student_id = g.auth_claims.get("student_id")
    old = (db.session.query(CuentaBancariaEstudiante)
           .filter_by(estudiante_id=student_id, estado="activa").first())
    if old and all(getattr(old, key) == data[key].strip() for key in keys):
        if not old.titular_unico_confirmado:
            old.titular_unico_confirmado = True
            db.session.commit()
        return jsonify(_student_account(old))
    if old:
        old.estado = "inactiva"
        old.fecha_actualizacion = datetime.now()
    account = CuentaBancariaEstudiante(
        estudiante_id=student_id,
        banco=data["banco"].strip(), tipo_cuenta=data["tipo_cuenta"].strip(),
        numero_cuenta=data["numero_cuenta"].strip(), titular=data["titular"].strip(), estado="activa",
        titular_unico_confirmado=True, certificacion_estado="faltante",
    )
    db.session.add(account)
    db.session.flush()
    detectar_y_avisar()
    db.session.commit()
    return jsonify(_student_account(account)), 201


@bp.delete("/estudiante/cuenta-bancaria/certificacion")
@require_student
def eliminar_certificacion_estudiante():
    student_id = g.auth_claims.get("student_id")
    account = (db.session.query(CuentaBancariaEstudiante)
               .filter_by(estudiante_id=student_id, estado="activa").first())
    if not account or not account.certificacion_ruta:
        return error("No hay una certificacion bancaria cargada.", 404)
    stored_name = account.certificacion_ruta
    if not is_valid_name(stored_name):
        return error("La ruta de la certificacion guardada no es valida.", 400)
    account.certificacion_ruta = None
    account.certificacion_nombre_archivo = None
    account.certificacion_estado = "faltante"
    account.certificacion_fecha_revision = None
    account.certificacion_revisada_por_id = None
    account.certificacion_observacion = None
    account.fecha_actualizacion = datetime.now()
    db.session.commit()
    delete_file(stored_name)
    return jsonify(_student_account(account))


@bp.get("/estudiante/cuenta-bancaria/certificacion")
@require_student
def descargar_certificacion_estudiante():
    student_id = g.auth_claims.get("student_id")
    account = (db.session.query(CuentaBancariaEstudiante)
               .filter_by(estudiante_id=student_id, estado="activa").first())
    return _send_bank_certificate(account)


def _send_bank_certificate(account):
    if not account or not account.certificacion_ruta:
        return error("No hay una certificacion bancaria cargada.", 404)
    response = None
    if is_valid_name(account.certificacion_ruta):
        response = send_stored_file(account.certificacion_ruta, "application/pdf",
                                    account.certificacion_nombre_archivo or "certificacion_bancaria.pdf",
                                    as_attachment=True)
    if response is None:
        return error("No se encontro el archivo de certificacion bancaria.", 404)
    return response


@bp.get("/estudiantes/<int:student_id>/cuenta-bancaria/certificacion")
@require_admin_role("senior")
def descargar_certificacion_para_senior(student_id):
    student = db.session.get(Estudiante, student_id)
    if not student:
        return error("Estudiante no encontrado.", 404)
    if not admin_can_access_student(student):
        return error("No tienes acceso a cuentas de otro centro o provincia.", 403)
    account = (db.session.query(CuentaBancariaEstudiante)
               .filter_by(estudiante_id=student_id, estado="activa").first())
    return _send_bank_certificate(account)


@bp.patch("/estudiantes/<int:student_id>/cuenta-bancaria/revision")
@require_admin_role("senior")
def revisar_certificacion_bancaria(student_id):
    student = db.session.get(Estudiante, student_id)
    if not student:
        return error("Estudiante no encontrado.", 404)
    if not admin_can_access_student(student):
        return error("No tienes acceso a cuentas de otro centro o provincia.", 403)
    account = (db.session.query(CuentaBancariaEstudiante)
               .filter_by(estudiante_id=student_id, estado="activa").first())
    if not account or not account.certificacion_ruta or not account.titular_unico_confirmado:
        return error("El estudiante debe cargar su certificacion y confirmar titularidad unica.", 409)
    if account.certificacion_estado != "pendiente_revision":
        return error("La certificacion no esta pendiente de revision.", 409)
    data = body()
    if not data or data.get("estado") not in {"verificada", "rechazada"}:
        return error("estado debe ser verificada o rechazada.", 400)
    observation = data.get("observacion")
    if observation is not None and (not isinstance(observation, str) or len(observation) > 1000):
        return error("La observacion debe ser texto de hasta 1000 caracteres.", 400)
    account.certificacion_estado = data["estado"]
    account.certificacion_fecha_revision = bogota_now()
    account.certificacion_revisada_por_id = g.auth_claims["admin_id"]
    account.certificacion_observacion = observation.strip() or None if isinstance(observation, str) else None
    account.fecha_actualizacion = datetime.now()
    db.session.commit()
    return jsonify(_student_account(account))
