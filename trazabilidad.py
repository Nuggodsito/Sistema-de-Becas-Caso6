"""Eventos de cada solicitud, línea de tiempo y notificaciones (transparencia).

``registrar_evento`` guarda el paso (quién, cuándo, motivo y versión de la
política) y avisa a las personas que corresponden. La línea de tiempo del
estudiante y el tiempo promedio de revisión salen de estos eventos.

Correo (opcional): si existen RESEND_API_KEY y RESEND_REMITENTE, cada aviso a un
estudiante también se envía por correo con Resend. RESEND_REDIRIGIR_A manda
todos los correos a una sola dirección (útil en la demo, porque sin dominio
propio Resend solo entrega al correo del dueño de la cuenta).
"""
import logging
import os

import requests
from flask import has_request_context

from extensions import db
from models import Administrador, CuentaEstudiante, EventoSolicitud, Notificacion

logger = logging.getLogger(__name__)

TITULOS_ESTUDIANTE = {
    "enviada": ("Recibimos tu solicitud", "Tu solicitud #{id} fue enviada. Un Admin Senior la asignará a un revisor."),
    "reenviada": ("Recibimos tus correcciones", "Tu solicitud #{id} volvió a revisión."),
    "asignada": ("Tu solicitud está en revisión", "Un administrador Junior está revisando tu solicitud #{id}."),
    "devuelta": ("Tu solicitud necesita correcciones", "Revisa la solicitud #{id}: {motivo}"),
    "remitida": ("Tu solicitud pasó a decisión final", "La solicitud #{id} ya está con un Admin Senior."),
    "aprobada": ("¡Tu beca fue aprobada!", "La solicitud #{id} fue aprobada. Revisa tus pagos en tu perfil."),
    "rechazada": ("Tu solicitud fue rechazada", "Solicitud #{id}: {motivo}"),
    "pagada": ("Recibiste un pago", "{motivo}"),
}
NOMBRES_PASO = {
    "enviada": "Solicitud enviada", "reenviada": "Correcciones enviadas", "asignada": "Asignada a un Junior",
    "reasignada": "Reasignada a otro Junior", "devuelta": "Devuelta para correcciones",
    "remitida": "Enviada al Senior", "aprobada": "Aprobada", "rechazada": "Rechazada", "pagada": "Pago realizado",
}


# --- Notificaciones -------------------------------------------------------

def _enviar_correo(destino, asunto, texto):
    clave, remitente = os.getenv("RESEND_API_KEY"), os.getenv("RESEND_REMITENTE")
    if not clave or not remitente or not destino:
        return
    destino = os.getenv("RESEND_REDIRIGIR_A") or destino
    try:
        requests.post("https://api.resend.com/emails", timeout=4,
                      headers={"Authorization": f"Bearer {clave}"},
                      json={"from": remitente, "to": [destino], "subject": asunto,
                            "text": f"{texto}\n\nSistema de Becas IFARHU"})
    except requests.RequestException:
        logger.warning("No se pudo enviar el correo de notificación.")


def notificar(tipo, destinatario_id, titulo, mensaje, enlace=None):
    if destinatario_id is None:
        return
    db.session.add(Notificacion(destinatario_tipo=tipo, destinatario_id=destinatario_id,
                                titulo=titulo[:150], mensaje=mensaje[:500], enlace=enlace))
    if tipo == "estudiante" and has_request_context():
        cuenta = db.session.query(CuentaEstudiante).filter_by(estudiante_id=destinatario_id).first()
        if cuenta:
            _enviar_correo(cuenta.correo, titulo, mensaje)


def notificar_rol(rol, titulo, mensaje, enlace=None, excepto=None):
    filtro = db.session.query(Administrador.id)
    if rol != "admin":
        filtro = filtro.filter(Administrador.rol == rol)
    for (admin_id,) in filtro.all():
        if admin_id != excepto:
            notificar("admin", admin_id, titulo, mensaje, enlace)


# --- Eventos de la solicitud ---------------------------------------------

def _actor(actor_id):
    admin = db.session.get(Administrador, actor_id) if actor_id else None
    if admin:
        return admin.rol, admin.id, admin.nombre_completo or admin.usuario
    return None, None, None


def registrar_evento(solicitud, tipo, actor_id=None, actor_rol=None, motivo=None, fecha=None,
                     avisar=True, politica_version=None):
    """Guarda un paso de la solicitud y avisa a quien corresponde."""
    rol, admin_id, nombre = _actor(actor_id)
    if actor_rol == "estudiante":
        rol, nombre = "estudiante", f"{solicitud.estudiante.nombre} {solicitud.estudiante.apellido}"
    elif actor_rol == "sistema":
        rol, nombre = "sistema", "Sistema"
    evento = EventoSolicitud(solicitud_id=solicitud.id, tipo=tipo, estado=solicitud.estado, actor_rol=rol,
                             actor_id=admin_id, actor_nombre=nombre, motivo=(motivo or None),
                             politica_version=politica_version or solicitud.politica_version)
    if fecha is not None:
        evento.fecha = fecha
    db.session.add(evento)
    if avisar:
        _avisar(solicitud, tipo, motivo, admin_id)
    return evento


def _avisar(solicitud, tipo, motivo, actor_id):
    sid = solicitud.id
    plantilla = TITULOS_ESTUDIANTE.get("asignada" if tipo == "reasignada" else tipo)
    if plantilla and not (tipo == "reasignada"):
        titulo, texto = plantilla
        notificar("estudiante", solicitud.estudiante_id, titulo,
                  texto.format(id=sid, motivo=motivo or "sin observaciones"), "#portal-estudiante")
    if tipo in {"enviada", "reenviada"} and not solicitud.junior_asignado_id:
        notificar_rol("senior", "Nueva solicitud sin asignar", f"La solicitud #{sid} espera que la asignes a un Junior.",
                      "#revision-junior")
    elif tipo == "reenviada":
        notificar("admin", solicitud.junior_asignado_id, "Solicitud corregida",
                  f"El estudiante corrigió la solicitud #{sid}.", f"#solicitudes/{sid}")
    if tipo in {"asignada", "reasignada"} and solicitud.junior_asignado_id:
        notificar("admin", solicitud.junior_asignado_id, "Te asignaron una solicitud",
                  f"Revisa la solicitud #{sid}.", f"#solicitudes/{sid}")
    if tipo == "remitida":
        notificar_rol("senior", "Solicitud lista para decisión",
                      f"La solicitud #{sid} espera aprobación o rechazo.", "#solicitudes", excepto=actor_id)


def linea_tiempo(solicitud):
    """Pasos tipo "rastreo de paquete" y la lista completa de eventos."""
    eventos = (db.session.query(EventoSolicitud).filter_by(solicitud_id=solicitud.id)
               .order_by(EventoSolicitud.fecha.asc(), EventoSolicitud.id.asc()).all())

    def ultimo(*tipos):
        return next((e for e in reversed(eventos) if e.tipo in tipos), None)

    def paso(clave, nombre, evento, estado, detalle=None):
        return {"clave": clave, "nombre": nombre, "estado": estado,
                "fecha": evento.fecha.isoformat() if evento and evento.fecha else None,
                "responsable": evento.actor_nombre if evento else None,
                "motivo": evento.motivo if evento and evento.tipo in {"devuelta", "rechazada"} else None,
                "detalle": detalle}

    estado = solicitud.estado
    enviada = next((e for e in eventos if e.tipo == "enviada"), None)
    asignada = ultimo("asignada", "reasignada")
    devuelta = ultimo("devuelta")
    remitida = ultimo("remitida")
    decision = ultimo("aprobada", "rechazada")
    pagada = next((e for e in eventos if e.tipo == "pagada"), None)

    pasos = [paso("enviada", "Enviada", enviada, "completado" if estado != "borrador" else "actual")]
    if estado == "requiere_cambios":
        pasos.append(paso("junior", "Revisión Junior", devuelta, "devuelto", "Devuelta para correcciones"))
    else:
        junior_estado = ("completado" if remitida or decision else
                         "actual" if estado == "en_revision" else "pendiente")
        detalle = None
        if estado == "en_revision" and not solicitud.junior_asignado_id:
            detalle = "Esperando que un Senior la asigne a un Junior"
        elif asignada and junior_estado == "actual":
            detalle = f"Revisa: {asignada.actor_nombre or 'Junior'}" if asignada.actor_rol == "junior" else None
        evento_junior = remitida if junior_estado == "completado" else asignada
        pasos.append(paso("junior", "Revisión Junior", evento_junior, junior_estado, detalle))
    senior_estado = "completado" if decision else "actual" if estado == "pendiente_aprobacion" else "pendiente"
    pasos.append(paso("senior", "Revisión Senior", decision if decision else remitida, senior_estado))
    if estado == "rechazada":
        pasos.append(paso("decision", "Rechazada", decision, "rechazado"))
    else:
        pasos.append(paso("decision", "Aprobada", decision if estado == "aprobada" else None,
                          "completado" if estado == "aprobada" else "pendiente"))
        pasos.append(paso("pagada", "Pagada", pagada, "completado" if pagada else "pendiente",
                          pagada.motivo if pagada else None))
    # Quién asignó o reasignó se ve en los eventos; el responsable del paso Junior es el revisor.
    if asignada and pasos[1]["estado"] == "actual" and solicitud.junior_asignado:
        pasos[1]["responsable"] = solicitud.junior_asignado.nombre_completo or solicitud.junior_asignado.usuario
    return {
        "pasos": pasos,
        "eventos": [{"tipo": e.tipo, "nombre": NOMBRES_PASO.get(e.tipo, e.tipo),
                     "fecha": e.fecha.isoformat() if e.fecha else None, "responsable": e.actor_nombre,
                     "motivo": e.motivo, "politica_version": e.politica_version} for e in eventos],
    }
