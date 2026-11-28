from datetime import datetime, time, timedelta, timezone
from io import BytesIO
import json
from xml.sax.saxutils import escape

from flask import Blueprint, g, jsonify, request, send_file
# reportlab se importa solo al exportar el PDF: cargarlo al arrancar hacía más
# lento el arranque en frío de la función en Vercel.

from api import error, require_admin_role
from extensions import db
from models import Administrador, RegistroAuditoria

bp = Blueprint("auditoria", __name__)
MAX_EXPORT_RECORDS = 500
AUDIT_ACTIONS = {
    "creacion", "edicion", "eliminacion", "aprobacion", "rechazo",
    "inicio_sesion", "exportacion", "bloqueo_sesion",
    "cambio_politica", "pago_bloqueado", "revision_duplicado",
}
SENSITIVE_FIELDS = {
    "contrasena", "contrasena_hash", "password", "password_hash",
    "numero_cuenta", "account_number", "bank_account_number",
    "certificacion_ruta", "ruta_archivo",
}


def _date_filter(name):
    value = request.args.get(name)
    if value is None:
        return None, None
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None, error(f"{name} debe tener formato AAAA-MM-DD.", 400)
    return parsed, None


def _filtered_query(admin):
    start_date, validation_error = _date_filter("desde")
    if validation_error:
        return None, None, None, validation_error
    end_date, validation_error = _date_filter("hasta")
    if validation_error:
        return None, None, None, validation_error
    if start_date and end_date and start_date > end_date:
        return None, None, None, error(
            "La fecha desde no puede ser posterior a la fecha hasta.", 400,
        )

    # Sprint 10: la revisión no depende del centro, así que la auditoría es una sola.
    query = RegistroAuditoria.query
    administrator_id = request.args.get("administrador_id", type=int)
    if request.args.get("administrador_id") and administrator_id is None:
        return None, None, None, error("administrador_id debe ser un entero.", 400)
    if administrator_id is not None:
        query = query.filter_by(administrador_id=administrator_id)

    action = request.args.get("accion")
    if action:
        if action not in AUDIT_ACTIONS:
            return None, None, None, error("El filtro accion no es válido.", 400)
        query = query.filter_by(accion=action)

    beneficiary = request.args.get("beneficiario", "").strip()
    if beneficiary:
        query = query.filter(RegistroAuditoria.beneficiario.ilike(f"%{beneficiary}%"))

    if start_date:
        start = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        query = query.filter(RegistroAuditoria.fecha_evento >= start)
    if end_date:
        end = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=timezone.utc)
        query = query.filter(RegistroAuditoria.fecha_evento < end)
    return query, start_date, end_date, None


def _current_senior():
    admin = db.session.get(Administrador, g.auth_claims["admin_id"])
    if not admin or not admin.centro_atencion_id:
        return None, error("Tu cuenta Senior no tiene una oficina de trabajo asignada.", 403)
    return admin, None


def _record_data(row):
    return {
        "id": row.id,
        "fecha": row.fecha_evento.isoformat() if row.fecha_evento else None,
        "administrador": {
            "id": row.administrador_id,
            "usuario": row.administrador_usuario,
            "nombre": row.administrador_nombre,
            "rol": row.administrador_rol,
        },
        "accion": row.accion,
        "modulo": row.modulo,
        "registro": {"tipo": row.registro_tipo, "id": row.registro_id},
        "beneficiario": {"id": row.beneficiario_id, "nombre": row.beneficiario}
        if row.beneficiario_id is not None else None,
        "valores_anteriores": _safe_values(row.valores_anteriores or {}),
        "valores_nuevos": _safe_values(row.valores_nuevos or {}),
        "direccion_ip": row.direccion_ip,
        "navegador": row.navegador,
        "ruta": row.ruta,
    }


@bp.get("/auditoria")
@require_admin_role("senior")
def listar_registros():
    admin, authorization_error = _current_senior()
    if authorization_error:
        return authorization_error
    query, _, _, validation_error = _filtered_query(admin)
    if validation_error:
        return validation_error

    page = request.args.get("pagina", default=1, type=int)
    page_size = request.args.get("limite", default=50, type=int)
    if page is None or page < 1:
        return error("pagina debe ser un entero mayor que cero.", 400)
    if page_size is None or not 1 <= page_size <= 100:
        return error("limite debe estar entre 1 y 100.", 400)

    total = query.count()
    rows = (query.order_by(RegistroAuditoria.fecha_evento.desc(), RegistroAuditoria.id.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    administrators = (
        db.session.query(Administrador)
        .order_by(Administrador.nombre_completo, Administrador.usuario)
        .all()
    )
    response = jsonify({
        "administradores": [{
            "id": row.id,
            "usuario": row.usuario,
            "nombre": row.nombre_completo,
            "rol": row.rol,
        } for row in administrators],
        "registros": [_record_data(row) for row in rows],
        "total": total,
        "pagina": page,
        "limite": page_size,
    })
    response.headers["Cache-Control"] = "no-store"
    return response


def _safe_values(value):
    if isinstance(value, dict):
        return {
            key: _safe_values(item)
            for key, item in value.items()
            if key.lower() not in SENSITIVE_FIELDS
        }
    if isinstance(value, list):
        return [_safe_values(item) for item in value]
    return value


def _paragraph(value, style):
    text = escape(str(value if value is not None else "—"))
    from reportlab.platypus import Paragraph

    return Paragraph(text.replace("\n", "<br/>"), style)


def _event_time(value):
    if value is None:
        return "—"
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _render_pdf(rows, admin, start_date, end_date):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    output = BytesIO()
    page_width, _ = landscape(letter)
    margin = 0.35 * inch
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="AuditCell", parent=styles["BodyText"], fontName="Helvetica",
        fontSize=6.5, leading=8, spaceAfter=0,
    ))
    styles.add(ParagraphStyle(
        name="AuditHeader", parent=styles["Heading1"], alignment=TA_CENTER,
        fontSize=15, leading=18, textColor=colors.HexColor("#173c5b"),
    ))
    styles.add(ParagraphStyle(
        name="AuditMeta", parent=styles["BodyText"], fontSize=8, leading=10,
    ))
    cell = styles["AuditCell"]
    story = [
        Paragraph("Reporte de auditoría administrativa", styles["AuditHeader"]),
        Paragraph(f"<b>Centro:</b> {escape(admin.centro_atencion.nombre)}", styles["AuditMeta"]),
        Paragraph(
            f"<b>Rango:</b> {start_date.isoformat() if start_date else 'Sin fecha inicial'} "
            f"a {end_date.isoformat() if end_date else 'Sin fecha final'}",
            styles["AuditMeta"],
        ),
        Paragraph(
            f"<b>Generado por:</b> {escape(admin.nombre_completo or admin.usuario)} "
            f"({escape(admin.usuario)}) · "
            f"<b>Fecha y hora:</b> {datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds')}",
            styles["AuditMeta"],
        ),
        Spacer(1, 10),
    ]

    data = [[
        _paragraph("Fecha", cell),
        _paragraph("Administrador", cell),
        _paragraph("Acción", cell),
        _paragraph("Módulo / registro", cell),
        _paragraph("Beneficiario", cell),
        _paragraph("IP / navegador", cell),
        _paragraph("Cambios", cell),
    ]]
    for row in rows:
        before = _safe_values(row.valores_anteriores or {})
        after = _safe_values(row.valores_nuevos or {})
        changes = json.dumps(
            {"anterior": before, "nuevo": after}, ensure_ascii=False, default=str,
        )
        data.append([
            _paragraph(_event_time(row.fecha_evento), cell),
            _paragraph(
                f"{row.administrador_nombre or row.administrador_usuario} "
                f"({row.administrador_rol})", cell,
            ),
            _paragraph(row.accion, cell),
            _paragraph(f"{row.modulo} · {row.registro_tipo} #{row.registro_id or '—'}", cell),
            _paragraph(row.beneficiario, cell),
            _paragraph(f"{row.direccion_ip or '—'}<br/>{row.navegador or '—'}", cell),
            _paragraph(changes, cell),
        ])

    available_width = page_width - 2 * margin
    fixed_widths = [0.78, 1.15, 0.7, 1.15, 1.25, 1.55]
    widths = [width * inch for width in fixed_widths]
    widths.append(available_width - sum(widths))
    table = Table(data, colWidths=widths, repeatRows=1, splitByRow=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf1f7")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#173c5b")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd6e0")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(table)

    def draw_footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#60778d"))
        canvas.drawRightString(page_width - margin, margin / 2, f"Página {document.page}")
        canvas.restoreState()

    document = SimpleDocTemplate(
        output, pagesize=landscape(letter), leftMargin=margin, rightMargin=margin,
        topMargin=margin, bottomMargin=margin,
        title="Reporte de auditoría administrativa",
        author=admin.nombre_completo or admin.usuario,
    )
    document.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    output.seek(0)
    return output


@bp.get("/auditoria/exportar")
@require_admin_role("senior")
def exportar_registros():
    admin, authorization_error = _current_senior()
    if authorization_error:
        return authorization_error
    query, start_date, end_date, validation_error = _filtered_query(admin)
    if validation_error:
        return validation_error

    total = query.count()
    if total > MAX_EXPORT_RECORDS:
        return error(
            f"La exportación supera el máximo de {MAX_EXPORT_RECORDS} registros. "
            "Agrega filtros para reducir los resultados.",
            413,
        )
    rows = query.order_by(
        RegistroAuditoria.fecha_evento.desc(), RegistroAuditoria.id.desc(),
    ).limit(MAX_EXPORT_RECORDS + 1).all()
    pdf = _render_pdf(rows, admin, start_date, end_date)

    filters = {
        name: request.args.get(name)
        for name in ("administrador_id", "accion", "desde", "hasta", "beneficiario")
        if request.args.get(name)
    }
    db.session.add(RegistroAuditoria(
        administrador_id=admin.id,
        administrador_usuario=admin.usuario,
        administrador_nombre=admin.nombre_completo,
        administrador_rol=admin.rol,
        centro_atencion_id=admin.centro_atencion_id,
        accion="exportacion",
        modulo="Auditoria",
        registro_tipo="Reporte PDF",
        registro_id=None,
        valores_nuevos={"filtros": filters, "total_registros": total},
        direccion_ip=request.remote_addr,
        navegador=request.user_agent.string[:500],
        ruta=request.path[:300],
        metodo_http=request.method[:10],
    ))
    db.session.commit()

    response = send_file(
        pdf, mimetype="application/pdf", as_attachment=True,
        download_name="reporte-auditoria.pdf",
    )
    response.headers["Cache-Control"] = "no-store"
    return response
