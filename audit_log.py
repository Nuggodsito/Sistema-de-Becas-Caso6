from datetime import date, datetime
from decimal import Decimal

from flask import current_app, g, has_request_context, request
from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from extensions import db
from models import (
    Administrador,
    Beca,
    CuentaBancariaEstudiante,
    Documento,
    Estudiante,
    Pago,
    RegistroAuditoria,
    SolicitudBeca,
    AusenciaAdministrador,
)


_AUDITABLE_MODELS = {
    Administrador,
    AusenciaAdministrador,
    Beca,
    CuentaBancariaEstudiante,
    Documento,
    Estudiante,
    Pago,
    SolicitudBeca,
}
_SENSITIVE_FIELDS = {
    "contrasena_hash",
    "numero_cuenta",
    "certificacion_ruta",
    "ruta_archivo",
}
_MODULES = {
    Administrador: "Administradores",
    AusenciaAdministrador: "Vacaciones",
    Beca: "Becas",
    CuentaBancariaEstudiante: "Cuentas bancarias",
    Documento: "Documentos",
    Estudiante: "Estudiantes",
    Pago: "Pagos",
    SolicitudBeca: "Solicitudes",
}
def _json_value(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def _record_values(instance):
    mapper = inspect(instance).mapper
    return {
        column.key: _json_value(getattr(instance, column.key))
        for column in mapper.column_attrs
        if column.key not in _SENSITIVE_FIELDS
    }


def _before_values(instance):
    state = inspect(instance)
    values = {}
    for column in state.mapper.column_attrs:
        if column.key in _SENSITIVE_FIELDS:
            continue
        history = state.attrs[column.key].history
        values[column.key] = _json_value(
            history.deleted[0] if history.has_changes() and history.deleted
            else getattr(instance, column.key)
        )
    return values


def _action_for(instance, before, after):
    endpoint = request.endpoint or ""
    if endpoint == "auth.login":
        return "inicio_sesion"
    if isinstance(instance, Documento) and endpoint == "documentos.revisar_certificacion":
        return "aprobacion" if after.get("estado") == "verificado" else "rechazo"
    if isinstance(instance, SolicitudBeca):
        if after.get("estado") == "aprobada" and before.get("estado") != "aprobada":
            return "aprobacion"
        if after.get("estado") == "rechazada" and before.get("estado") != "rechazada":
            return "rechazo"
    if request.method == "DELETE":
        return "eliminacion"
    if endpoint and any(word in endpoint for word in ("crear", "registrar", "subir")):
        return "creacion"
    if request.method == "POST" and endpoint and endpoint.endswith(("_solicitud", "_borrador")):
        return "creacion"
    return "edicion"


def _beneficiary(session, instance):
    student = None
    if isinstance(instance, Estudiante):
        student = instance
    elif getattr(instance, "estudiante_id", None):
        student = session.get(Estudiante, instance.estudiante_id)
    elif isinstance(instance, Pago) and instance.beca_id:
        scholarship = session.get(Beca, instance.beca_id)
        if scholarship:
            student = session.get(Estudiante, scholarship.estudiante_id)
    if not student:
        return None, None
    return student.id, f"{student.nombre} {student.apellido} · {student.cedula}"


def _audit_entry(session, pending):
    instance = pending["instance"]
    before = pending["before"]
    after = None if pending["deleted"] else _record_values(instance)
    beneficiary_id, beneficiary = _beneficiary(session, instance)
    claims = g.auth_claims
    admin = session.get(Administrador, claims["admin_id"])
    if not admin or admin.centro_atencion_id is None:
        return None
    return RegistroAuditoria(
        administrador_id=admin.id,
        administrador_usuario=admin.usuario,
        administrador_nombre=admin.nombre_completo,
        administrador_rol=admin.rol,
        centro_atencion_id=admin.centro_atencion_id,
        accion=_action_for(instance, before, after or {}),
        modulo=_MODULES[type(instance)],
        registro_tipo=type(instance).__name__,
        registro_id=str(inspect(instance).identity[0]) if inspect(instance).identity else None,
        beneficiario_id=beneficiary_id,
        beneficiario=beneficiary,
        valores_anteriores=before if pending["deleted"] or pending["dirty"] else None,
        valores_nuevos=after if not pending["deleted"] else None,
        direccion_ip=request.remote_addr,
        navegador=request.user_agent.string[:500],
        ruta=request.path[:300],
        metodo_http=request.method[:10],
    )


def register_admin_login(admin):
    if not has_request_context() or not admin.centro_atencion_id:
        return
    db.session.add(RegistroAuditoria(
        administrador_id=admin.id,
        administrador_usuario=admin.usuario,
        administrador_nombre=admin.nombre_completo,
        administrador_rol=admin.rol,
        centro_atencion_id=admin.centro_atencion_id,
        accion="inicio_sesion",
        modulo="Autenticacion",
        registro_tipo="Administrador",
        registro_id=str(admin.id),
        direccion_ip=request.remote_addr,
        navegador=request.user_agent.string[:500],
        ruta=request.path[:300],
        metodo_http=request.method[:10],
    ))
    db.session.commit()


def register_audit_listeners():
    if getattr(register_audit_listeners, "_registered", False):
        return

    @event.listens_for(Session, "before_flush")
    def collect_admin_changes(session, _flush_context, _instances):
        del _flush_context, _instances
        for instance in session.dirty:
            if isinstance(instance, RegistroAuditoria):
                raise RuntimeError("Los registros de auditoria son de solo lectura.")
        if any(isinstance(instance, RegistroAuditoria) for instance in session.deleted):
            raise RuntimeError("Los registros de auditoria son de solo lectura.")
        if not has_request_context():
            return
        claims = getattr(g, "auth_claims", None)
        if not claims or not claims.get("admin_id"):
            return

        pending = session.info.setdefault("pending_audit_records", [])
        seen = {id(item["instance"]) for item in pending}
        for instance in list(session.new) + list(session.dirty) + list(session.deleted):
            if type(instance) not in _AUDITABLE_MODELS or id(instance) in seen:
                continue
            state = inspect(instance)
            is_new = instance in session.new
            is_deleted = instance in session.deleted
            is_dirty = instance in session.dirty
            if is_dirty and not any(
                state.attrs[column.key].history.has_changes()
                for column in state.mapper.column_attrs
            ):
                continue
            pending.append({
                "instance": instance,
                "before": {} if is_new else _before_values(instance),
                "deleted": is_deleted,
                "dirty": is_dirty,
            })
            seen.add(id(instance))

    @event.listens_for(Session, "after_flush_postexec")
    def persist_admin_changes(session, _flush_context):
        del _flush_context
        pending = session.info.pop("pending_audit_records", [])
        for item in pending:
            entry = _audit_entry(session, item)
            if entry is not None:
                session.add(entry)

    register_audit_listeners._registered = True


def register_login_lockout(clave, admin=None, student_account=None, identifier=""):
    """Deja en la auditoría que una cuenta quedó bloqueada (HU-48).

    La tabla de auditoría está pensada para administradores; para estudiantes y
    cuentas inexistentes se guarda el identificador usado y el rol
    "estudiante" o "desconocido" (centro 0 si no hay centro).
    """
    if not has_request_context():
        return
    student = student_account.estudiante if student_account is not None else None
    if admin is not None:
        usuario, nombre, rol, centro = admin.usuario, admin.nombre_completo, admin.rol, admin.centro_atencion_id
    elif student is not None:
        usuario, nombre, rol, centro = (student_account.correo, f"{student.nombre} {student.apellido}",
                                        "estudiante", student.centro_atencion_id)
    else:
        usuario, nombre, rol, centro = identifier.strip(), None, "desconocido", None
    db.session.add(RegistroAuditoria(
        administrador_id=admin.id if admin is not None else None,
        administrador_usuario=(usuario or "(vacío)")[:50],
        administrador_nombre=nombre[:150] if nombre else None,
        administrador_rol=rol,
        centro_atencion_id=centro or 0,
        accion="bloqueo_sesion",
        modulo="Autenticacion",
        registro_tipo="IntentoLogin",
        registro_id=clave[:100],
        beneficiario_id=student.id if student is not None else None,
        beneficiario=f"{student.nombre} {student.apellido} · {student.cedula}" if student is not None else None,
        valores_nuevos={"bloqueado_minutos": current_app.config.get("LOGIN_BLOQUEO_MINUTOS", 15)},
        direccion_ip=request.remote_addr,
        navegador=request.user_agent.string[:500],
        ruta=request.path[:300],
        metodo_http=request.method[:10],
    ))


def registrar_accion(accion, modulo, registro_tipo, registro_id=None, antes=None, despues=None,
                     estudiante=None):
    """Registro manual en la auditoría para acciones que no son un cambio de fila
    (cambio de política, pago bloqueado, revisión de duplicado). Quien actúa es
    el administrador de la petición actual."""
    if not has_request_context() or not getattr(g, "auth_claims", None):
        return
    admin = db.session.get(Administrador, g.auth_claims.get("admin_id"))
    if not admin:
        return
    db.session.add(RegistroAuditoria(
        administrador_id=admin.id, administrador_usuario=admin.usuario,
        administrador_nombre=admin.nombre_completo, administrador_rol=admin.rol,
        centro_atencion_id=admin.centro_atencion_id or 0, accion=accion, modulo=modulo,
        registro_tipo=registro_tipo, registro_id=str(registro_id)[:100] if registro_id is not None else None,
        beneficiario_id=estudiante.id if estudiante is not None else None,
        beneficiario=f"{estudiante.nombre} {estudiante.apellido} · {estudiante.cedula}" if estudiante is not None else None,
        valores_anteriores=antes, valores_nuevos=despues,
        direccion_ip=request.remote_addr, navegador=request.user_agent.string[:500],
        ruta=request.path[:300], metodo_http=request.method[:10],
    ))
