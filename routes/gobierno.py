"""Políticas, transparencia, indicadores, notificaciones y alertas de duplicados."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal

from flask import Blueprint, current_app, g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired
from sqlalchemy import func

from api import error, require_admin_role, signed_serializer
from audit_log import registrar_accion
from duplicados import TIPOS as TIPOS_DUPLICADO, alerta_json, detectar_y_avisar
from extensions import db
from models import (AlertaDuplicado, Administrador, Beca, EventoSolicitud, Notificacion, Pago, PagoRechazado,
                    Politica, SolicitudBeca, TipoDocumento)
from politica import (NOMBRE_PROGRAMA, PERIODICIDADES, crear_version, politica_json, politica_vigente)
from review_workflow import is_on_vacation
from trazabilidad import notificar_rol

bp = Blueprint("gobierno", __name__)

ESTADOS = {
    "borrador": "Borrador", "en_revision": "En revisión Junior", "requiere_cambios": "Devuelta al estudiante",
    "pendiente_aprobacion": "En revisión Senior", "aprobada": "Aprobada", "rechazada": "Rechazada",
}
MOTIVOS_BLOQUEO = {
    "beca_inactiva": "Beca no activa", "periodo_duplicado": "Pago repetido en el periodo",
    "monto_distinto": "Monto distinto al de la política", "cuenta_no_verificada": "Cuenta bancaria no verificada",
}


# --- Políticas y reglas ----------------------------------------------------

@bp.get("/politica/vigente")
def politica_actual():
    """Reglas vigentes. Es pública: el navegador las usa para validar antes de enviar."""
    fila = politica_vigente()
    datos = politica_json(fila)
    datos["programas"] = [{"id": programa, "nombre": nombre} for programa, nombre in NOMBRE_PROGRAMA.items()]
    datos["documentos"] = [fila.nombre for fila in db.session.query(TipoDocumento).order_by(TipoDocumento.nombre)]
    datos["periodicidades"] = PERIODICIDADES
    respuesta = jsonify(datos)
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@bp.get("/politicas")
@require_admin_role("senior")
def historial_politicas():
    filas = db.session.query(Politica).order_by(Politica.version.desc()).all() or [politica_vigente()]
    return jsonify([politica_json(fila, incluir_valores=False) for fila in filas])


@bp.post("/politicas")
@require_admin_role("senior")
def cambiar_politica():
    datos = request.get_json(silent=True) or {}
    anterior = politica_vigente()
    nueva, cambios, problema = crear_version(datos.get("valores"), datos.get("motivo"), g.auth_claims["admin_id"])
    if problema:
        return error(problema, 400)
    registrar_accion("cambio_politica", "Políticas", "Política", f"v{nueva.version}",
                     antes={c["etiqueta"]: c["anterior"] for c in cambios},
                     despues={"version": nueva.version, "motivo": nueva.motivo,
                              **{c["etiqueta"]: c["nuevo"] for c in cambios}})
    notificar_rol("admin", f"Política actualizada a la versión {nueva.version}",
                  f"{len(cambios)} regla(s) cambiaron: {nueva.motivo}", "#politicas", excepto=g.auth_claims["admin_id"])
    db.session.commit()
    return jsonify({"mensaje": f"Política v{nueva.version} vigente desde ahora ({len(cambios)} cambio(s)). "
                               f"La v{anterior.version} queda en el historial.",
                    "politica": politica_json(nueva)}), 201


# --- Transparencia pública ---------------------------------------------------

@bp.get("/transparencia")
def transparencia():
    """Cifras generales sin datos personales, para el portal público."""
    recibidas = db.session.query(func.count(SolicitudBeca.id)).filter(SolicitudBeca.estado != "borrador").scalar()
    aprobadas = db.session.query(func.count(SolicitudBeca.id)).filter(SolicitudBeca.estado == "aprobada").scalar()
    pagados = db.session.query(func.count(Pago.id), func.coalesce(func.sum(Pago.monto), 0)).filter(
        Pago.estado == "pagado_simulado").one()
    becas_activas = db.session.query(func.count(Beca.id)).filter(Beca.estado == "activa").scalar()
    por_programa = Counter(programa for (programa,) in db.session.query(SolicitudBeca.programa_solicitado)
                           .filter(SolicitudBeca.estado == "aprobada").all())
    vigente = politica_vigente()
    respuesta = jsonify({
        "solicitudes_recibidas": recibidas, "becas_aprobadas": aprobadas, "becas_activas": becas_activas,
        "pagos_realizados": pagados[0], "monto_total_pagado": f"{Decimal(pagados[1]):.2f}",
        "aprobadas_por_programa": [{"programa": NOMBRE_PROGRAMA.get(p, p), "cantidad": n}
                                   for p, n in por_programa.most_common()],
        "politica_version": vigente.version,
        "politica_fecha": vigente.creado_en.isoformat() if vigente.creado_en else None,
        "actualizado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    respuesta.headers["Cache-Control"] = "public, max-age=60"
    return respuesta


# --- Indicadores para el Senior ----------------------------------------------

def _horas(inicio, fin):
    return (fin - inicio).total_seconds() / 3600


@bp.get("/indicadores")
@require_admin_role("senior")
def indicadores():
    por_estado = dict(db.session.query(SolicitudBeca.estado, func.count(SolicitudBeca.id))
                      .group_by(SolicitudBeca.estado).all())
    eventos = defaultdict(dict)
    for solicitud_id, tipo, fecha in (db.session.query(EventoSolicitud.solicitud_id, EventoSolicitud.tipo,
                                                       EventoSolicitud.fecha).order_by(EventoSolicitud.fecha)):
        eventos[solicitud_id].setdefault(tipo, fecha)
        if tipo in {"aprobada", "rechazada"}:
            eventos[solicitud_id]["decision"] = fecha
    a_decision = [_horas(e["enviada"], e["decision"]) for e in eventos.values() if "enviada" in e and "decision" in e]
    a_asignacion = [_horas(e["enviada"], e["asignada"]) for e in eventos.values()
                    if "enviada" in e and "asignada" in e]

    carga = dict(db.session.query(SolicitudBeca.junior_asignado_id, func.count(SolicitudBeca.id))
                 .filter(SolicitudBeca.estado == "en_revision").group_by(SolicitudBeca.junior_asignado_id).all())
    juniors = db.session.query(Administrador).filter_by(rol="junior").order_by(Administrador.nombre_completo).all()

    pagos = dict(db.session.query(Pago.estado, func.count(Pago.id)).group_by(Pago.estado).all())
    pagado = db.session.query(func.coalesce(func.sum(Pago.monto), 0)).filter(Pago.estado == "pagado_simulado").scalar()
    bloqueos = Counter()
    for (motivos,) in db.session.query(PagoRechazado.motivos).all():
        for motivo in motivos or []:
            bloqueos[motivo.get("codigo", "otro")] += 1
    total_bloqueados = db.session.query(func.count(PagoRechazado.id)).scalar()
    duplicados = Counter(estado for (estado,) in db.session.query(AlertaDuplicado.estado).all())
    duplicados_tipo = Counter(tipo for (tipo,) in db.session.query(AlertaDuplicado.tipo).all())
    vigente = politica_vigente()

    def promedio(valores):
        return round(sum(valores) / len(valores), 1) if valores else None

    return jsonify({
        "solicitudes_por_estado": [{"estado": clave, "nombre": nombre, "cantidad": por_estado.get(clave, 0)}
                                   for clave, nombre in ESTADOS.items()],
        "tiempo_promedio_decision_horas": promedio(a_decision),
        "tiempo_promedio_asignacion_horas": promedio(a_asignacion),
        "solicitudes_decididas": len(a_decision),
        "sin_asignar": carga.get(None, 0),
        "carga_junior": [{"id": j.id, "nombre": j.nombre_completo or j.usuario, "abiertas": carga.get(j.id, 0),
                          "en_vacaciones": is_on_vacation(j.id)} for j in juniors],
        "pagos": {"realizados": pagos.get("pagado_simulado", 0), "pendientes": pagos.get("pendiente", 0),
                  "fallidos": pagos.get("fallido_simulado", 0), "cancelados": pagos.get("cancelado", 0),
                  "monto_pagado": f"{Decimal(pagado):.2f}", "bloqueados": total_bloqueados,
                  "bloqueos_por_motivo": [{"codigo": c, "nombre": MOTIVOS_BLOQUEO.get(c, c), "cantidad": n}
                                          for c, n in bloqueos.most_common()]},
        "duplicados": {"pendientes": duplicados.get("pendiente", 0), "revisadas": duplicados.get("revisada", 0),
                       "descartadas": duplicados.get("descartada", 0),
                       "por_tipo": [{"tipo": t, "nombre": TIPOS_DUPLICADO.get(t, t), "cantidad": n}
                                    for t, n in duplicados_tipo.most_common()]},
        "politica": {"version": vigente.version,
                     "fecha": vigente.creado_en.isoformat() if vigente.creado_en else None},
    })


# --- Notificaciones (campanita) -------------------------------------------

def _destinatario():
    encabezado = request.headers.get("Authorization", "")
    if not encabezado.startswith("Bearer "):
        return None
    try:
        claims = signed_serializer().loads(encabezado[7:], max_age=current_app.config["TOKEN_TTL_SECONDS"])
    except (BadSignature, SignatureExpired):
        return None
    if claims.get("role") == "student":
        return "estudiante", claims.get("student_id")
    if claims.get("admin_id"):
        return "admin", claims["admin_id"]
    return None


@bp.get("/notificaciones")
def mis_notificaciones():
    quien = _destinatario()
    if not quien:
        return error("Se requiere un token Bearer válido.", 401)
    base = db.session.query(Notificacion).filter_by(destinatario_tipo=quien[0], destinatario_id=quien[1])
    filas = base.order_by(Notificacion.creada_en.desc(), Notificacion.id.desc()).limit(30).all()
    return jsonify({
        "no_leidas": base.filter_by(leida=False).count(),
        "notificaciones": [{"id": n.id, "titulo": n.titulo, "mensaje": n.mensaje, "enlace": n.enlace,
                            "leida": n.leida, "fecha": n.creada_en.isoformat() if n.creada_en else None}
                           for n in filas],
    })


@bp.post("/notificaciones/leidas")
def marcar_leidas():
    quien = _destinatario()
    if not quien:
        return error("Se requiere un token Bearer válido.", 401)
    datos = request.get_json(silent=True) or {}
    consulta = db.session.query(Notificacion).filter_by(destinatario_tipo=quien[0], destinatario_id=quien[1],
                                                         leida=False)
    if isinstance(datos.get("ids"), list):
        consulta = consulta.filter(Notificacion.id.in_([i for i in datos["ids"] if type(i) is int]))
    marcadas = consulta.update({"leida": True}, synchronize_session=False)
    db.session.commit()
    return jsonify({"marcadas": marcadas})


# --- Alertas de duplicados --------------------------------------------------

@bp.get("/alertas-duplicado")
@require_admin_role("senior")
def listar_alertas():
    estado = request.args.get("estado", "pendiente")
    consulta = db.session.query(AlertaDuplicado)
    if estado != "todas":
        if estado not in {"pendiente", "revisada", "descartada"}:
            return error("estado debe ser pendiente, revisada, descartada o todas.", 400)
        consulta = consulta.filter_by(estado=estado)
    filas = consulta.order_by(AlertaDuplicado.actualizada_en.desc(), AlertaDuplicado.id.desc()).all()
    return jsonify([alerta_json(fila) for fila in filas])


@bp.post("/alertas-duplicado/analizar")
@require_admin_role("senior")
def analizar_duplicados():
    nuevas = detectar_y_avisar()
    db.session.commit()
    return jsonify({"mensaje": f"Análisis completo: {nuevas} coincidencia(s) nueva(s)." if nuevas
                    else "Análisis completo: no hay coincidencias nuevas.", "nuevas": nuevas})


@bp.patch("/alertas-duplicado/<int:alerta_id>")
@require_admin_role("senior")
def revisar_alerta(alerta_id):
    alerta = db.session.get(AlertaDuplicado, alerta_id)
    if not alerta:
        return error("Alerta no encontrada.", 404)
    datos = request.get_json(silent=True) or {}
    estado = datos.get("estado")
    nota = datos.get("nota").strip() if isinstance(datos.get("nota"), str) else ""
    if estado not in {"revisada", "descartada"}:
        return error("estado debe ser revisada o descartada.", 400)
    if len(nota) < 5:
        return error("Explica en la nota qué revisaste (al menos 5 caracteres).", 400)
    anterior = alerta.estado
    alerta.estado, alerta.nota = estado, nota[:500]
    alerta.revisado_por_id = g.auth_claims["admin_id"]
    alerta.revisado_en = datetime.now(timezone.utc).replace(tzinfo=None)
    registrar_accion("revision_duplicado", "Duplicados", TIPOS_DUPLICADO.get(alerta.tipo, alerta.tipo),
                     alerta.id, antes={"estado": anterior}, despues={"estado": estado, "nota": alerta.nota})
    db.session.commit()
    return jsonify({"mensaje": "Alerta marcada como revisada." if estado == "revisada"
                    else "Alerta descartada (no era un duplicado).", "alerta": alerta_json(alerta)})


@bp.get("/pagos-rechazados")
@require_admin_role("senior")
def listar_pagos_rechazados():
    filas = db.session.query(PagoRechazado).order_by(PagoRechazado.creado_en.desc()).limit(100).all()
    return jsonify([pago_rechazado_json(fila) for fila in filas])


def pago_rechazado_json(fila):
    estudiante = fila.estudiante
    return {
        "id": fila.id, "beca_id": fila.beca_id, "monto": f"{fila.monto:.2f}" if fila.monto is not None else None,
        "periodo": fila.periodo, "fecha_pago": fila.fecha_pago.isoformat() if fila.fecha_pago else None,
        "motivos": fila.motivos or [], "politica_version": fila.politica_version,
        "fecha": fila.creado_en.isoformat() if fila.creado_en else None,
        "estudiante": f"{estudiante.nombre} {estudiante.apellido}" if estudiante else None,
        "tipo_beca": fila.beca.tipo_beca.nombre if fila.beca and fila.beca.tipo_beca else None,
    }
