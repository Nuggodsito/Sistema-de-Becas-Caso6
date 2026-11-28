"""Datos de demostración realistas (ficticios) y reinicio de la demo.

    python scripts/demo.py --usuarios ..\\usuarios-prueba.txt

Qué hace, en este orden:
1. Borra los datos de una demo anterior (correos @demo.becas.pa), las cuentas
   que dejaron las pruebas de la HU-46 (hu46-...@example.test y Juniors qa-vac-...),
   las solicitudes de los 3 estudiantes de prueba, las alertas, los pagos
   rechazados, las notificaciones y el historial de políticas.
2. Crea 26 estudiantes con nombres panameños inventados y solicitudes en todos
   los estados, becas, pagos, 3 pagos bloqueados, 3 duplicados y un cambio de
   política (v1 → v2). Las fechas se reparten en las últimas cinco semanas.
3. Deja a los 3 estudiantes de prueba listos para el guion de la demo.

No cambia las contraseñas de los usuarios de prueba. Los estudiantes de la demo
comparten una contraseña, que se escribe en el archivo de usuarios.
Los registros de auditoría no se borran: son inmutables (HU-31).
"""
import argparse
import io
import random
import secrets
import sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import or_  # noqa: E402
from werkzeug.datastructures import FileStorage  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

from extensions import db  # noqa: E402
from models import (AlertaDuplicado, Administrador, AusenciaAdministrador, Beca, CentroAtencion,  # noqa: E402
                    CuentaBancariaEstudiante, CuentaEstudiante, Documento, Estudiante, EventoSolicitud,
                    HistorialAsignacionSolicitud, HistorialPago, Notificacion, Pago, PagoRechazado, Politica,
                    RegistroAuditoria, SolicitudBeca, TipoDocumento, Universidad)

DOMINIO = "@demo.becas.pa"
ARCHIVO_DEMO = "demo-documento.pdf"
NOMBRES = ["José", "María", "Luis", "Ana", "Carlos", "Yaritza", "Kevin", "Itzel", "Ricardo", "Yarelis",
           "Abdiel", "Dayana", "Joel", "Michelle", "Eduardo", "Katherine", "Erick", "Lineth", "Alexis",
           "Nathalie", "Jorge", "Yesenia", "Rodrigo", "Gisselle", "Omar", "Massiel"]
APELLIDOS = ["González", "Rodríguez", "Pérez", "Sánchez", "Herrera", "Castillo", "Batista", "Quintero",
             "Vergara", "Cedeño", "Barría", "Pinzón", "Saldaña", "Espinosa", "Jaén", "Domínguez", "Arosemena",
             "Moreno", "Ríos", "Atencio", "Caballero", "Solís", "Tejeira", "Villarreal", "Murillo", "Navarro"]
CARRERAS = ["Ingeniería en Sistemas", "Enfermería", "Contabilidad", "Derecho", "Medicina", "Educación Primaria",
            "Arquitectura", "Ingeniería Civil", "Psicología", "Administración de Empresas"]
CENTROS = ["planta_central", "panama_centro", "san_miguelito", "penonome", "chitre", "david", "colon",
           "la_chorrera", "santiago_veraguas", "las_tablas"]
# Estados de las 26 solicitudes demo (orden fijo para que la demo sea igual siempre).
PLAN = (["sin_asignar"] * 6 + ["en_revision"] * 5 + ["requiere_cambios"] * 3 + ["pendiente_aprobacion"] * 3
        + ["rechazada"] * 3 + ["aprobada"] * 6)
PROGRAMAS = ["socioeconomico", "concurso_primer_ingreso", "concurso_continuacion", "vulnerabilidad",
             "socioeconomico", "concurso_continuacion"]
MOTIVOS_DEVOLUCION = ["La foto carné no se ve con claridad; súbela de nuevo.",
                      "El comprobante de matrícula es del periodo anterior.",
                      "Falta la firma en la declaración jurada socioeconómica."]
MOTIVOS_RECHAZO = ["El ingreso familiar declarado supera el límite del programa.",
                   "El índice académico no alcanza el mínimo de la convocatoria.",
                   "El estudiante ya recibe otra beca del Estado."]


def ahora():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def fin_de_mes(meses_atras, hora=10):
    """Último día del mes de hace N meses (N=0: hoy, para no quedar en el futuro).
    Así cada pago cae en un periodo distinto, como exige la política."""
    hoy = ahora()
    if meses_atras == 0:
        return hoy - timedelta(hours=1)
    primero = hoy.replace(day=1, hour=hora, minute=0, second=0, microsecond=0)
    for _ in range(meses_atras - 1):
        primero = (primero - timedelta(days=1)).replace(day=1)
    return primero - timedelta(days=1)


# --- 1. Limpieza ------------------------------------------------------------

def borrar_estudiantes(ids):
    """Borra estudiantes y todo lo suyo, en orden de llaves foráneas."""
    from storage import delete_file

    if not ids:
        return 0
    solicitudes = [s for (s,) in db.session.query(SolicitudBeca.id).filter(SolicitudBeca.estudiante_id.in_(ids))]
    becas = [b for (b,) in db.session.query(Beca.id).filter(Beca.estudiante_id.in_(ids))]
    pagos = [p for (p,) in db.session.query(Pago.id).filter(Pago.beca_id.in_(becas))] if becas else []
    archivos = [r for (r,) in db.session.query(Documento.ruta_archivo).filter(Documento.estudiante_id.in_(ids))]
    if pagos:
        db.session.query(HistorialPago).filter(HistorialPago.pago_id.in_(pagos)).delete(synchronize_session=False)
        db.session.query(Pago).filter(Pago.id.in_(pagos)).delete(synchronize_session=False)
    db.session.query(PagoRechazado).filter(or_(PagoRechazado.estudiante_id.in_(ids),
                                               PagoRechazado.beca_id.in_(becas or [-1]))).delete(synchronize_session=False)
    if becas:
        db.session.query(Beca).filter(Beca.id.in_(becas)).delete(synchronize_session=False)
    if solicitudes:
        db.session.query(HistorialAsignacionSolicitud).filter(
            HistorialAsignacionSolicitud.solicitud_id.in_(solicitudes)).delete(synchronize_session=False)
        db.session.query(EventoSolicitud).filter(EventoSolicitud.solicitud_id.in_(solicitudes)).delete(
            synchronize_session=False)
    db.session.query(Documento).filter(Documento.estudiante_id.in_(ids)).delete(synchronize_session=False)
    if solicitudes:
        db.session.query(SolicitudBeca).filter(SolicitudBeca.id.in_(solicitudes)).delete(synchronize_session=False)
    db.session.query(CuentaBancariaEstudiante).filter(CuentaBancariaEstudiante.estudiante_id.in_(ids)).delete(
        synchronize_session=False)
    db.session.query(Notificacion).filter(Notificacion.destinatario_tipo == "estudiante",
                                          Notificacion.destinatario_id.in_(ids)).delete(synchronize_session=False)
    db.session.query(CuentaEstudiante).filter(CuentaEstudiante.estudiante_id.in_(ids)).delete(synchronize_session=False)
    db.session.query(Estudiante).filter(Estudiante.id.in_(ids)).delete(synchronize_session=False)
    for ruta in archivos:
        if ruta and ruta != ARCHIVO_DEMO and not ruta.startswith("certificado-prueba"):
            delete_file(ruta)
    return len(ids)


def borrar_solicitudes_de(estudiante_ids):
    """Solo las solicitudes, becas, pagos y cuentas bancarias (se conserva la cuenta de acceso)."""
    solicitudes = [s for (s,) in db.session.query(SolicitudBeca.id).filter(SolicitudBeca.estudiante_id.in_(estudiante_ids))]
    becas = [b for (b,) in db.session.query(Beca.id).filter(Beca.estudiante_id.in_(estudiante_ids))]
    pagos = [p for (p,) in db.session.query(Pago.id).filter(Pago.beca_id.in_(becas))] if becas else []
    if pagos:
        db.session.query(HistorialPago).filter(HistorialPago.pago_id.in_(pagos)).delete(synchronize_session=False)
        db.session.query(Pago).filter(Pago.id.in_(pagos)).delete(synchronize_session=False)
    if becas:
        db.session.query(Beca).filter(Beca.id.in_(becas)).delete(synchronize_session=False)
    if solicitudes:
        db.session.query(HistorialAsignacionSolicitud).filter(
            HistorialAsignacionSolicitud.solicitud_id.in_(solicitudes)).delete(synchronize_session=False)
        db.session.query(EventoSolicitud).filter(EventoSolicitud.solicitud_id.in_(solicitudes)).delete(
            synchronize_session=False)
        db.session.query(Documento).filter(Documento.solicitud_id.in_(solicitudes)).delete(synchronize_session=False)
        db.session.query(SolicitudBeca).filter(SolicitudBeca.id.in_(solicitudes)).delete(synchronize_session=False)
    db.session.query(CuentaBancariaEstudiante).filter(
        CuentaBancariaEstudiante.estudiante_id.in_(estudiante_ids)).delete(synchronize_session=False)


def borrar_admins_qa():
    qa = [a for (a,) in db.session.query(Administrador.id).filter(Administrador.usuario.like("qa-vac-%"))]
    if not qa:
        return 0
    db.session.query(SolicitudBeca).filter(SolicitudBeca.junior_asignado_id.in_(qa)).update(
        {"junior_asignado_id": None}, synchronize_session=False)
    db.session.query(HistorialAsignacionSolicitud).filter(or_(
        HistorialAsignacionSolicitud.revisor_nuevo_id.in_(qa), HistorialAsignacionSolicitud.revisor_anterior_id.in_(qa),
        HistorialAsignacionSolicitud.realizado_por_id.in_(qa))).delete(synchronize_session=False)
    db.session.query(AusenciaAdministrador).filter(or_(
        AusenciaAdministrador.administrador_id.in_(qa), AusenciaAdministrador.creado_por_id.in_(qa),
        AusenciaAdministrador.cancelado_por_id.in_(qa))).delete(synchronize_session=False)
    db.session.query(Notificacion).filter(Notificacion.destinatario_tipo == "admin",
                                          Notificacion.destinatario_id.in_(qa)).delete(synchronize_session=False)
    con_auditoria = {a for (a,) in db.session.query(RegistroAuditoria.administrador_id)
                     .filter(RegistroAuditoria.administrador_id.in_(qa))}
    borrables = [a for a in qa if a not in con_auditoria]  # la auditoría es inmutable
    if borrables:
        db.session.query(Administrador).filter(Administrador.id.in_(borrables)).delete(synchronize_session=False)
    return len(borrables)


def limpiar():
    demo = [e for (e,) in db.session.query(Estudiante.id).filter(or_(
        Estudiante.correo.like(f"%{DOMINIO}"), Estudiante.correo.like("hu46-%@example.test")))]
    borrados = borrar_estudiantes(demo)
    qa = borrar_admins_qa()
    prueba = [c.estudiante_id for c in db.session.query(CuentaEstudiante)
              .filter(CuentaEstudiante.correo.like("estudiante%.prueba@becas.test"))]
    if prueba:
        borrar_solicitudes_de(prueba)
    db.session.query(AlertaDuplicado).delete(synchronize_session=False)
    db.session.query(PagoRechazado).delete(synchronize_session=False)
    db.session.query(Notificacion).delete(synchronize_session=False)
    db.session.query(Politica).delete(synchronize_session=False)
    db.session.flush()
    return borrados, qa


# --- 2. Creación ------------------------------------------------------------

def preparar_archivo():
    """Sube el PDF de demostración solo si no existe (Supabase no permite sobrescribir)."""
    from storage import get_storage, save_upload

    if get_storage().read(ARCHIVO_DEMO) is not None:
        return

    contenido = b"%PDF-1.4\n% Documento de demostracion (ficticio)\n"
    save_upload(ARCHIVO_DEMO, FileStorage(stream=io.BytesIO(contenido), filename=ARCHIVO_DEMO,
                                          content_type="application/pdf"), "application/pdf")


def politicas(hace, senior2):
    from politica import diferencias, valores_iniciales

    v1 = valores_iniciales()
    db.session.add(Politica(version=1, valores=v1, cambios=[], motivo="Valores iniciales del sistema",
                            creado_en=hace(120)))
    v2 = valores_iniciales()
    v2["montos"]["socioeconomico"] = "60.00"
    v2["montos"]["pase_u"] = "25.00"
    cambios = diferencias(v1, v2)
    motivo = "Resolución N.° 112 de 2026 (ficticia): ajuste del monto de Asistencia socioeconómica y PASE-U."
    db.session.add(Politica(version=2, valores=v2, cambios=cambios, motivo=motivo, creado_por_id=senior2.id,
                            creado_en=hace(12)))
    db.session.add(RegistroAuditoria(
        administrador_id=senior2.id, administrador_usuario=senior2.usuario, administrador_nombre=senior2.nombre_completo,
        administrador_rol="senior", centro_atencion_id=senior2.centro_atencion_id or 0, accion="cambio_politica",
        modulo="Políticas", registro_tipo="Política", registro_id="v2",
        valores_anteriores={c["etiqueta"]: c["anterior"] for c in cambios},
        valores_nuevos={"version": 2, "motivo": motivo, **{c["etiqueta"]: c["nuevo"] for c in cambios}},
        ruta="/api/politicas", metodo_http="POST", fecha_evento=hace(12)))
    return v1, v2


def datos_estudiante(i, rng, centros, universidades, programa, telefono=None, cuenta=None):
    nombre, apellido = NOMBRES[i], f"{APELLIDOS[i]} {APELLIDOS[(i * 7 + 3) % len(APELLIDOS)]}"
    sede = centros[CENTROS[i % len(CENTROS)]]
    nacimiento = date(1999 + i % 7, 1 + (i * 5) % 12, 1 + (i * 11) % 27)
    datos = {
        "cedula": f"{(i % 9) + 1}-{720 + i}-{1500 + i * 37}", "nombre": nombre, "apellido": apellido,
        "correo": f"{nombre.lower().replace('é', 'e').replace('í', 'i').replace('á', 'a')}.{APELLIDOS[i].lower()}{i}{DOMINIO}"
        .replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u").replace("ñ", "n"),
        "telefono": telefono or f"6{rng.randint(100, 999)}-{rng.randint(1000, 9999)}",
        "provincia": sede.provincia, "centro_atencion_id": sede.id, "fecha_nacimiento": nacimiento.isoformat(),
        "sexo": "femenino" if i % 2 else "masculino", "tipo_identificacion": "cedula", "nacionalidad": "panamena",
        "es_extranjero": False, "nivel_educativo": "licenciatura", "programa_solicitado": programa,
        "centro_educativo": universidades[i % len(universidades)].nombre, "universidad_id": universidades[i % len(universidades)].id,
        "tipo_centro": "publica", "carrera": CARRERAS[i % len(CARRERAS)],
        "tipo_carrera": "primer_ingreso" if programa == "concurso_primer_ingreso" else "continuacion",
        "indice_academico": f"{Decimal('2.10') + Decimal(i % 9) / 10:.2f}", "tiene_discapacidad": False,
    }
    if programa in {"socioeconomico", "vulnerabilidad"}:
        datos.update(ingreso_familiar=f"{350 + i * 15}.00", personas_hogar=3 + i % 4)
    return datos


def validar(datos, excluir=None):
    """Los datos ficticios pasan por la misma validación que usa el sistema."""
    from routes.estudiantes import validate_student_payload

    valores, problema = validate_student_payload(dict(datos), exclude_student_id=excluir, require_complete=True)
    if problema:
        raise SystemExit(f"Dato de demo inválido ({datos['nombre']}): {problema[0].get_json()['error']}")
    return valores


def crear_estudiante(datos, clave_hash):
    valores = validar(datos)
    estudiante = Estudiante(**valores)
    db.session.add(estudiante)
    db.session.flush()
    db.session.add(CuentaEstudiante(estudiante_id=estudiante.id, correo=valores["correo"], contrasena_hash=clave_hash))
    return estudiante, valores


def evento(solicitud, tipo, fecha, actor=None, motivo=None, version=None, rol=None):
    db.session.add(EventoSolicitud(
        solicitud_id=solicitud.id, tipo=tipo, estado=solicitud.estado,
        actor_rol=rol or (actor.rol if actor else "sistema"), actor_id=actor.id if actor else None,
        actor_nombre=(actor.nombre_completo or actor.usuario) if actor else ("Estudiante" if rol == "estudiante" else "Sistema"),
        motivo=motivo, politica_version=version, fecha=fecha))


def crear_solicitud(estudiante, valores, plan, fecha_envio, juniors, seniors, tipos_doc, version_de, rng, listo=False):
    from politica import valores_iniciales
    from routes.solicitudes import _required_documents, find_or_create_scholarship_type, json_safe

    programa = valores["programa_solicitado"]
    version = version_de(fecha_envio)
    datos = json_safe({k: v for k, v in valores.items() if k not in {"cedula", "nombre", "apellido", "correo"}})
    datos["programa_campos"] = {}
    estado = {"sin_asignar": "en_revision"}.get(plan, plan)
    solicitud = SolicitudBeca(estudiante_id=estudiante.id, programa_solicitado=programa, convocatoria="Convocatoria 2026",
                              estado=estado, datos=datos, politica_version=version, fecha_solicitud=fecha_envio,
                              fecha_actualizacion=fecha_envio)
    db.session.add(solicitud)
    db.session.flush()
    nombre_estudiante = f"{estudiante.nombre} {estudiante.apellido}"
    evento(solicitud, "enviada", fecha_envio, version=version, rol="estudiante")
    db.session.query(EventoSolicitud).filter_by(solicitud_id=solicitud.id).update({"actor_nombre": nombre_estudiante})
    revisado = plan in {"pendiente_aprobacion", "rechazada", "aprobada"} or listo
    for nombre_doc in sorted(_required_documents(valores, programa) & set(tipos_doc)):
        db.session.add(Documento(estudiante_id=estudiante.id, solicitud_id=solicitud.id, tipo_documento_id=tipos_doc[nombre_doc],
                                 ruta_archivo=ARCHIVO_DEMO, estado="verificado" if revisado else "pendiente",
                                 fecha_carga=fecha_envio))
    if plan == "sin_asignar":
        return solicitud, None
    junior = juniors[rng.randrange(len(juniors))] if not listo else juniors[0]
    asignada = fecha_envio + timedelta(hours=rng.randint(3, 30))
    solicitud.junior_asignado_id = junior.id
    db.session.add(HistorialAsignacionSolicitud(solicitud_id=solicitud.id, rol_revisor="junior", accion="asignacion",
                                                revisor_nuevo_id=junior.id, realizado_por_id=seniors[0].id,
                                                motivo="Asignación por un administrador Senior", fecha_evento=asignada))
    evento(solicitud, "asignada", asignada, seniors[0], version=version)
    if plan == "en_revision":
        return solicitud, None
    revision = asignada + timedelta(hours=rng.randint(6, 60))
    if plan == "requiere_cambios":
        motivo = MOTIVOS_DEVOLUCION[rng.randrange(len(MOTIVOS_DEVOLUCION))]
        solicitud.observaciones_admin = motivo
        evento(solicitud, "devuelta", revision, junior, motivo, version)
        return solicitud, None
    evento(solicitud, "remitida", revision, junior, version=version)
    if plan == "pendiente_aprobacion":
        return solicitud, None
    decision = revision + timedelta(hours=rng.randint(8, 72))
    senior = seniors[rng.randrange(len(seniors))]
    solicitud.senior_asignado_id = senior.id
    if plan == "rechazada":
        motivo = MOTIVOS_RECHAZO[rng.randrange(len(MOTIVOS_RECHAZO))]
        solicitud.observaciones_admin = motivo
        evento(solicitud, "rechazada", decision, senior, motivo, version)
        return solicitud, None
    evento(solicitud, "aprobada", decision, senior, version=version)
    beca = Beca(estudiante_id=estudiante.id, tipo_beca_id=find_or_create_scholarship_type(programa).id,
                fecha_otorgamiento=decision.date(), estado="activa", solicitud_id=solicitud.id)
    db.session.add(beca)
    db.session.flush()
    del valores_iniciales
    return solicitud, beca


def cuenta_bancaria(estudiante, numero, verificada, revisor, fecha):
    cuenta = CuentaBancariaEstudiante(estudiante_id=estudiante.id, banco="Banco Nacional de Panamá", tipo_cuenta="ahorro",
                                      numero_cuenta=numero, titular=f"{estudiante.nombre} {estudiante.apellido}",
                                      titular_unico_confirmado=True, certificacion_ruta=ARCHIVO_DEMO,
                                      certificacion_nombre_archivo="certificacion-bancaria.pdf",
                                      certificacion_estado="verificada" if verificada else "pendiente_revision",
                                      certificacion_revisada_por_id=revisor.id if verificada else None,
                                      certificacion_fecha_revision=fecha if verificada else None)
    db.session.add(cuenta)
    db.session.flush()
    return cuenta


def pagar(beca, cuenta, solicitud, fecha, monto, version, senior, notificar_estudiante=False):
    from politica import periodo_de

    pago = Pago(beca_id=beca.id, cuenta_bancaria_id=cuenta.id, monto=Decimal(monto), fecha_pago=fecha.date(),
                periodo=periodo_de(fecha.date(), "mensual"), politica_version=version, estado="pagado_simulado",
                creado_por_id=senior.id, simulado_por_id=senior.id, fecha_ejecucion_simulada=fecha)
    db.session.add(pago)
    db.session.flush()
    pago.referencia_simulacion = f"SIM-{fecha:%Y}-{pago.id:06d}"
    db.session.add_all([
        HistorialPago(pago_id=pago.id, estado_nuevo="pendiente", realizado_por_id=senior.id,
                      nota=f"Pago simulado programado (política v{version})", fecha_evento=fecha - timedelta(hours=2)),
        HistorialPago(pago_id=pago.id, estado_anterior="pendiente", estado_nuevo="pagado_simulado",
                      realizado_por_id=senior.id, nota="Resultado academico simulado; no hubo transferencia bancaria",
                      fecha_evento=fecha)])
    detalle = f"Pago de B/. {Decimal(monto):.2f} del periodo {pago.periodo} (referencia {pago.referencia_simulacion})."
    evento(solicitud, "pagada", fecha, senior, detalle, version)
    if notificar_estudiante:
        db.session.add(Notificacion(destinatario_tipo="estudiante", destinatario_id=beca.estudiante_id,
                                    titulo="Recibiste un pago", mensaje=detalle, enlace="#portal-estudiante"))
    return pago


def rechazo(beca, monto, fecha, motivos, version, senior):
    from politica import periodo_de

    db.session.add(PagoRechazado(beca_id=beca.id, estudiante_id=beca.estudiante_id, monto=Decimal(monto),
                                 periodo=periodo_de(fecha.date(), "mensual"), fecha_pago=fecha.date(), motivos=motivos,
                                 politica_version=version, creado_por_id=senior.id, creado_en=fecha))


def crear_demo(semilla=2026):
    """Crea la demo completa. Devuelve un resumen con cantidades y la clave de los estudiantes demo."""
    from duplicados import detectar
    from politica import monto_programa

    rng = random.Random(semilla)
    hoy = ahora()

    def hace(dias, horas=0):
        return hoy - timedelta(days=dias, hours=horas)

    admins = {a.usuario: a for a in db.session.query(Administrador)}
    seniors = [admins[u] for u in ("senior_prueba", "senior_prueba2") if u in admins]
    juniors = [admins[u] for u in ("junior_prueba", "junior_prueba2", "junior_prueba3") if u in admins]
    if len(seniors) < 2 or len(juniors) < 3:
        raise SystemExit("Faltan usuarios de prueba: corre antes scripts/usuarios_prueba.py.")
    centros = {c.codigo: c for c in db.session.query(CentroAtencion)}
    universidades = db.session.query(Universidad).filter(Universidad.tipo.in_(["publica", "privada"])).order_by(Universidad.id).all()
    universidades = [u for u in universidades if "Universidad" in u.nombre] or universidades
    tipos_doc = {t.nombre: t.id for t in db.session.query(TipoDocumento)}

    preparar_archivo()
    _, v2 = politicas(hace, seniors[1])
    fecha_v2 = hace(12)

    def version_de(fecha):
        return 2 if fecha >= fecha_v2 else 1

    def monto_en(programa, fecha):
        from politica import valores_iniciales
        tabla = v2["montos"] if version_de(fecha) == 2 else valores_iniciales()["montos"]
        return tabla[programa]

    clave = secrets.token_urlsafe(9)
    clave_hash = generate_password_hash(clave)
    estudiantes = []
    for i, plan in enumerate(PLAN):
        programa = PROGRAMAS[i % len(PROGRAMAS)]
        telefono = "6555-0101" if i in (2, 3) else None  # hermanos con el mismo teléfono (duplicado 1)
        datos = datos_estudiante(i, rng, centros, universidades, programa, telefono)
        estudiante, valores = crear_estudiante(datos, clave_hash)
        estudiantes.append((estudiante, valores, plan))
    # Duplicado 3: mismo nombre y fecha de nacimiento que el estudiante 0, con otra cédula.
    gemelo = datos_estudiante(0, rng, centros, universidades, "concurso_continuacion")
    gemelo.update(cedula="3-701-2290", correo=f"jose.gonzalez.colon{DOMINIO}", telefono="6777-4321")
    gemelo_est, gemelo_val = crear_estudiante(gemelo, clave_hash)

    resumen = {"estudiantes": len(estudiantes) + 1, "estados": {}, "pagos": 0, "becas": 0}
    becas = []
    for indice, (estudiante, valores, plan) in enumerate(estudiantes):
        dias = 34 - indice
        if plan == "sin_asignar":
            dias = rng.randint(0, 3)
        elif plan == "aprobada":
            dias = 100 - (indice - 20) * 6  # aprobadas hace 2 a 3 meses: ya recibieron pagos
        fecha = hace(dias, rng.randint(0, 10))
        listo = plan == "en_revision" and indice == 6  # caso del guion: el Junior lo remite en vivo
        solicitud, beca = crear_solicitud(estudiante, valores, plan, fecha, juniors, seniors, tipos_doc, version_de,
                                          rng, listo=listo)
        resumen["estados"][solicitud.estado] = resumen["estados"].get(solicitud.estado, 0) + 1
        if beca:
            becas.append((estudiante, solicitud, beca, fecha))
    gemelo_sol, _ = crear_solicitud(gemelo_est, gemelo_val, "requiere_cambios", hace(20), juniors, seniors, tipos_doc,
                                    version_de, rng)
    resumen["estados"]["requiere_cambios"] += 1

    # Becas y pagos: 4 con pagos, 1 aprobada sin pagos (pago en vivo), 1 con cuenta sin verificar (bloqueo).
    for posicion, (estudiante, solicitud, beca, fecha) in enumerate(becas):
        numero = f"04-01-{123457 + posicion * 7919:06d}"
        if posicion == 4:
            numero = "04-01-123457"  # Duplicado 2: misma cuenta que el primer becado.
        cuenta = cuenta_bancaria(estudiante, numero, verificada=posicion != 5, revisor=seniors[0],
                                 fecha=fecha + timedelta(days=1))
        programa = solicitud.programa_solicitado
        if posicion < 4:
            for meses_atras in (3, 2, 1, 0)[posicion % 2:]:
                momento = fin_de_mes(meses_atras)
                if momento > fecha + timedelta(days=8):  # después de la aprobación
                    pagar(beca, cuenta, solicitud, momento, monto_en(programa, momento), version_de(momento),
                          seniors[meses_atras % 2])
                    resumen["pagos"] += 1
        if posicion == 0:
            ultimo = db.session.query(Pago).filter_by(beca_id=beca.id).order_by(Pago.fecha_pago.desc()).first()
            momento = min(datetime.combine(ultimo.fecha_pago, datetime.min.time()) + timedelta(hours=15),
                          ahora() - timedelta(minutes=30))
            rechazo(beca, monto_en(programa, momento), momento, [{
                "codigo": "periodo_duplicado", "mensaje": f"Ya existe un pago de esta beca para el periodo {ultimo.periodo}."}],
                version_de(momento), seniors[0])
        if posicion == 1:
            momento = hace(5, 3)
            esperado = monto_programa(programa)
            rechazo(beca, "75.00", momento, [{
                "codigo": "monto_distinto",
                "mensaje": f"El monto B/. 75.00 no coincide con el de la política vigente (v2): B/. {esperado:.2f}."}],
                2, seniors[1])
        if posicion == 5:
            momento = hace(2, 5)
            rechazo(beca, monto_en(programa, momento), momento, [{
                "codigo": "cuenta_no_verificada",
                "mensaje": "La cuenta bancaria del estudiante no está verificada por un Senior."}], 2, seniors[0])
    resumen["becas"] = len(becas)

    # --- Los 3 estudiantes de prueba, listos para el guion -------------------
    prueba = {c.correo: c for c in db.session.query(CuentaEstudiante).filter(
        CuentaEstudiante.correo.like("estudiante%.prueba@becas.test"))}
    if "estudiante.prueba@becas.test" in prueba:
        est = prueba["estudiante.prueba@becas.test"].estudiante
        datos = datos_estudiante(24, rng, centros, universidades, "socioeconomico", telefono="6123-0001")
        datos.update(cedula=est.cedula, nombre=est.nombre, apellido=est.apellido, correo=est.correo)
        valores = validar(datos, est.id)
        for campo, valor in valores.items():
            setattr(est, campo, valor)
        fecha = hace(70)
        sol, beca = crear_solicitud(est, valores, "aprobada", fecha, juniors, seniors, tipos_doc, version_de, rng)
        cuenta = cuenta_bancaria(est, "04-02-777001", True, seniors[0], fecha + timedelta(days=1))
        for mes, meses_atras in enumerate((1, 0)):
            momento = fin_de_mes(meses_atras)
            pagar(beca, cuenta, sol, momento, monto_en("socioeconomico", momento), version_de(momento),
                  seniors[mes % 2], notificar_estudiante=True)
            resumen["pagos"] += 1
        db.session.add(Notificacion(destinatario_tipo="estudiante", destinatario_id=est.id,
                                    titulo="¡Tu beca fue aprobada!",
                                    mensaje=f"La solicitud #{sol.id} fue aprobada. Revisa tus pagos en tu perfil.",
                                    enlace="#portal-estudiante"))
    if "estudiante2.prueba@becas.test" in prueba:
        est = prueba["estudiante2.prueba@becas.test"].estudiante
        datos = datos_estudiante(25, rng, centros, universidades, "socioeconomico", telefono="6123-0002")
        datos.update(cedula=est.cedula, nombre=est.nombre, apellido=est.apellido, correo=est.correo)
        valores = validar(datos, est.id)
        for campo, valor in valores.items():
            setattr(est, campo, valor)
        crear_solicitud(est, valores, "sin_asignar", hace(0, 2), juniors, seniors, tipos_doc, version_de, rng)
    if "estudiante3.prueba@becas.test" in prueba:
        est = prueba["estudiante3.prueba@becas.test"].estudiante
        est.telefono = "6123-0003"

    # Avisos recientes para la campanita de los administradores.
    sin_asignar = resumen["estados"].get("en_revision", 0)
    for senior in seniors:
        db.session.add(Notificacion(destinatario_tipo="admin", destinatario_id=senior.id, titulo="Nuevas solicitudes sin asignar",
                                    mensaje="Hay solicitudes esperando que las asignes a un Junior.", enlace="#revision-junior"))
        db.session.add(Notificacion(destinatario_tipo="admin", destinatario_id=senior.id,
                                    titulo="Política actualizada a la versión 2", mensaje=v2_motivo(),
                                    enlace="#politicas", leida=True))
    db.session.add(Notificacion(destinatario_tipo="admin", destinatario_id=juniors[0].id, titulo="Te asignaron una solicitud",
                                mensaje="Una solicitud con todos los documentos verificados está lista para remitir al Senior.",
                                enlace="#solicitudes"))
    del sin_asignar

    db.session.flush()
    resumen["duplicados"] = detectar()
    gemelos = db.session.query(AlertaDuplicado).filter_by(tipo="nombre_fecha").first()
    if gemelos:
        gemelos.estado = "revisada"
        gemelos.nota = "Verificado con Tribunal Electoral (simulado): son dos personas distintas con igual nombre."
        gemelos.revisado_por_id = seniors[0].id
        gemelos.revisado_en = hace(1)
    for senior in seniors:
        db.session.add(Notificacion(destinatario_tipo="admin", destinatario_id=senior.id, titulo="Posible registro duplicado",
                                    mensaje="Se detectaron coincidencias de teléfono y cuenta bancaria entre estudiantes.",
                                    enlace="#duplicados"))
    resumen["rechazos"] = db.session.query(PagoRechazado).count()
    resumen["clave_demo"] = clave
    resumen["ejemplo_demo"] = estudiantes[0][1]["correo"]
    del gemelo_sol
    return resumen


def v2_motivo():
    return "Resolución N.° 112 de 2026 (ficticia): ajuste del monto de Asistencia socioeconómica y PASE-U."


def reiniciar(semilla=2026):
    borrados, qa = limpiar()
    resumen = crear_demo(semilla)
    resumen.update(borrados=borrados, qa_borrados=qa)
    return resumen


def actualizar_archivo_usuarios(ruta, resumen):
    texto = ruta.read_text(encoding="utf-8") if ruta.exists() else ""
    marca = "\n=== Estudiantes de la demostración ==="
    texto = texto.split(marca)[0].rstrip() + "\n" + marca + "\n" + (
        f"Todos los estudiantes ficticios (correos ...{DOMINIO}) usan la misma contraseña.\n"
        f"  ejemplo:    {resumen['ejemplo_demo']}\n  contraseña: {resumen['clave_demo']}\n"
        "Se regenera cada vez que se reinicia la demo (python scripts/demo.py).\n")
    ruta.write_text(texto, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--usuarios", type=Path, help="Archivo usuarios-prueba.txt a actualizar")
    args = parser.parse_args()
    from app import create_app

    app = create_app()
    with app.app_context():
        resumen = reiniciar()
        db.session.commit()
    print(f"Demo lista: {resumen['estudiantes']} estudiantes demo, solicitudes por estado {resumen['estados']}, "
          f"{resumen['becas']} becas, {resumen['pagos']} pagos, {resumen['rechazos']} pagos bloqueados, "
          f"{resumen['duplicados']} alertas de duplicado. Borrados: {resumen['borrados']} estudiantes de pruebas "
          f"anteriores y {resumen['qa_borrados']} Juniors QA.")
    if args.usuarios:
        actualizar_archivo_usuarios(args.usuarios.resolve(), resumen)
        print(f"Contraseña de los estudiantes demo guardada en {args.usuarios.resolve()}")


if __name__ == "__main__":
    main()
