"""Regla única de cédulas panameñas (registro, solicitud y representante).

La misma regla existe en el navegador: public/frontend/js/identificacion.js.
Si cambias una, cambia la otra.

Formatos aceptados (tomo de 1 a 4 dígitos y asiento de 1 a 6):
  8-123-4567     panameño, provincia 1 a 13
  8AV-123-456    panameño antes de la vigencia (también AV-123-456)
  2PI-12-345     panameño indígena
  PE-12-345      panameño nacido en el extranjero
  E-8-211273     extranjero con cédula de residente
  N-12-3456      naturalizado
  81234567       8 dígitos seguidos (formato antiguo del sistema)
  PE-1234567     carné con el número seguido (Sprint 8, HU-34): PE, E, N o AV
                 y al menos 3 dígitos, con separadores opcionales
"""
import re

MENSAJE_CEDULA = (
    "Cédula no válida. Use provincia-tomo-asiento: 8-123-4567 (provincia 1 a 13), "
    "8AV-123-456, 2PI-12-345, PE-12-345, E-8-123456 o N-12-3456."
)

_CEDULA = re.compile(
    r"(?:(?P<provincia>1[0-3]|[1-9])(?P<letras>AV|PI)?|(?P<prefijo>PE|E|N|AV))"
    r"-(?P<tomo>\d{1,4})-(?P<asiento>\d{1,6})"
)
_COMPACTA = re.compile(r"[1-9]\d{7}")
_CARNE = re.compile(r"(?P<prefijo>PE|N|AV|E)-?(?P<numero>\d+(?:[./-][A-Z0-9]+)*)")
_GUIONES = re.compile(r"[‐-―−]")  # guiones tipográficos que pegan los teléfonos


def normalizar_cedula(valor):
    """Quita espacios, pasa a mayúsculas y unifica los guiones."""
    if not isinstance(valor, str):
        return ""
    return _GUIONES.sub("-", re.sub(r"\s+", "", valor)).upper()


def _partes(valor):
    return _CEDULA.fullmatch(normalizar_cedula(valor))


def cedula_valida(valor):
    texto = normalizar_cedula(valor)
    if not texto or len(texto) > 20:
        return False
    if _CEDULA.fullmatch(texto) or _COMPACTA.fullmatch(texto):
        return True
    carne = _CARNE.fullmatch(texto)
    return bool(carne) and len(re.sub(r"[./-]", "", carne["numero"])) >= 3


def prefijo_cedula(valor):
    """'E', 'PE', 'N', 'AV', 'PI' o el número de provincia como texto ('8')."""
    partes = _partes(valor)
    if partes:
        return partes["prefijo"] or partes["letras"] or str(int(partes["provincia"]))
    texto = normalizar_cedula(valor)
    if _COMPACTA.fullmatch(texto):
        return str(int(texto[0]))
    carne = _CARNE.fullmatch(texto) if cedula_valida(texto) else None
    return carne["prefijo"] if carne else None


def cedula_canonica(valor):
    """Forma única para guardar y comparar: sin ceros a la izquierda en tomo y asiento.

    Así 8-0123-0456 y 8-123-456 se reconocen como la misma persona, pero
    8-12-345 y 8-123-45 no se confunden (antes se comparaban sin guiones).
    """
    partes = _partes(valor)
    if not partes:
        return normalizar_cedula(valor)
    inicio = partes["prefijo"] or f'{int(partes["provincia"])}{partes["letras"] or ""}'
    return f'{inicio}-{int(partes["tomo"])}-{int(partes["asiento"])}'
