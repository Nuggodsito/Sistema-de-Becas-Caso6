from datetime import datetime

from extensions import db
from models import CuentaBancariaEstudiante


LEGACY_BANK_FIELDS = {"banco", "tipo_cuenta_bancaria", "numero_cuenta", "titular_cuenta"}


def sync_legacy_account(student, values):
    """Keep old registration forms compatible while versioning bank details."""
    bank = values.get("banco")
    account_type = values.get("tipo_cuenta_bancaria")
    number = values.get("numero_cuenta")
    holder = values.get("titular_cuenta")
    supplied = [bool(value) for value in (bank, account_type, number, holder)]
    if not any(supplied):
        return None
    if not all(supplied):
        return "Indica todos los datos de la cuenta bancaria o deja todos vacios."

    current = (db.session.query(CuentaBancariaEstudiante)
               .filter_by(estudiante_id=student.id, estado="activa").first())
    normalized = (bank.strip(), account_type.strip(), number.strip(), holder.strip())
    if current and (current.banco, current.tipo_cuenta, current.numero_cuenta, current.titular) == normalized:
        return None
    if current:
        current.estado = "inactiva"
        current.fecha_actualizacion = datetime.now()
    db.session.add(CuentaBancariaEstudiante(
        estudiante=student, banco=normalized[0], tipo_cuenta=normalized[1],
        numero_cuenta=normalized[2], titular=normalized[3], estado="activa",
    ))
    return None
