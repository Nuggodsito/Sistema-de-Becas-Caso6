"""Detección automática de posibles registros duplicados.

La cédula y el correo ya no pueden repetirse (restricción de la base). Aquí se
buscan coincidencias que la base no impide:

- cuenta_bancaria: el mismo número de cuenta activa en dos o más estudiantes.
- telefono: el mismo teléfono en dos o más estudiantes.
- nombre_fecha: mismo nombre y apellido con la misma fecha de nacimiento.

Cada grupo se guarda como una alerta (una por tipo y dato). Si el grupo crece,
la alerta se actualiza y vuelve a "pendiente"; si un Senior la revisó o la
descartó y no cambió, se respeta su decisión.
"""
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone

from extensions import db
from models import AlertaDuplicado, CuentaBancariaEstudiante, Estudiante

TIPOS = {
    "cuenta_bancaria": "Misma cuenta bancaria",
    "telefono": "Mismo teléfono",
    "nombre_fecha": "Mismo nombre y fecha de nacimiento",
}


def _digitos(valor):
    return re.sub(r"\D", "", valor or "")


def _texto(valor):
    sin_tildes = unicodedata.normalize("NFKD", valor or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sin_tildes).strip().lower()


def _grupos():
    grupos = defaultdict(set)
    cuentas = (db.session.query(CuentaBancariaEstudiante.estudiante_id, CuentaBancariaEstudiante.numero_cuenta)
               .filter(CuentaBancariaEstudiante.estado == "activa").all())
    for estudiante_id, numero in cuentas:
        if len(_digitos(numero)) >= 6:
            grupos[("cuenta_bancaria", _digitos(numero))].add(estudiante_id)
    filas = db.session.query(Estudiante.id, Estudiante.telefono, Estudiante.nombre, Estudiante.apellido,
                             Estudiante.fecha_nacimiento).all()
    for estudiante_id, telefono, nombre, apellido, nacimiento in filas:
        if len(_digitos(telefono)) == 8:
            grupos[("telefono", _digitos(telefono))].add(estudiante_id)
        if nacimiento and nombre and apellido:
            grupos[("nombre_fecha", f"{_texto(nombre)} {_texto(apellido)}|{nacimiento.isoformat()}")].add(estudiante_id)
    return {clave: sorted(ids) for clave, ids in grupos.items() if len(ids) > 1}


def detectar():
    """Crea o actualiza alertas. Devuelve cuántas alertas nuevas o reabiertas hay."""
    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    existentes = {(a.tipo, a.clave): a for a in db.session.query(AlertaDuplicado).all()}
    nuevas = 0
    for (tipo, clave), ids in _grupos().items():
        alerta = existentes.get((tipo, clave))
        if alerta is None:
            db.session.add(AlertaDuplicado(tipo=tipo, clave=clave[:300], estudiantes=ids, estado="pendiente",
                                           detectada_en=ahora, actualizada_en=ahora))
            nuevas += 1
        elif sorted(alerta.estudiantes or []) != ids:
            # El grupo cambió (por ejemplo, un tercer estudiante con la misma cuenta): se revisa de nuevo.
            alerta.estudiantes = ids
            alerta.estado = "pendiente"
            alerta.actualizada_en = ahora
            nuevas += 1
    return nuevas


def detectar_y_avisar():
    """Para llamar después de guardar datos de estudiantes o cuentas bancarias."""
    from trazabilidad import notificar_rol

    nuevas = detectar()
    if nuevas:
        notificar_rol("senior", "Posible registro duplicado",
                      f"Se detectaron {nuevas} coincidencia(s) nueva(s) en los datos de estudiantes.",
                      "#duplicados")
    return nuevas


def alerta_json(alerta):
    estudiantes = {e.id: e for e in db.session.query(Estudiante).filter(Estudiante.id.in_(alerta.estudiantes or []))}
    mostrar = alerta.clave
    if alerta.tipo == "cuenta_bancaria":
        mostrar = "Cuenta terminada en " + alerta.clave[-4:]
    elif alerta.tipo == "telefono":
        mostrar = f"Teléfono {alerta.clave[:4]}-{alerta.clave[4:]}"
    elif alerta.tipo == "nombre_fecha":
        nombre, fecha = alerta.clave.split("|", 1)
        mostrar = f"{nombre.title()} · nacido(a) el {fecha}"
    return {
        "id": alerta.id, "tipo": alerta.tipo, "tipo_nombre": TIPOS.get(alerta.tipo, alerta.tipo),
        "dato": mostrar, "estado": alerta.estado, "nota": alerta.nota,
        "detectada_en": alerta.detectada_en.isoformat() if alerta.detectada_en else None,
        "revisado_por": (alerta.revisado_por.nombre_completo or alerta.revisado_por.usuario)
        if alerta.revisado_por else None,
        "revisado_en": alerta.revisado_en.isoformat() if alerta.revisado_en else None,
        "estudiantes": [{"id": i, "nombre": f"{estudiantes[i].nombre} {estudiantes[i].apellido}",
                         "cedula": estudiantes[i].cedula, "correo": estudiantes[i].correo}
                        for i in alerta.estudiantes or [] if i in estudiantes],
    }
