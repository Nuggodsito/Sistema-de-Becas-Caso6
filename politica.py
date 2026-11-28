"""Políticas configurables y versionadas (adaptación a cambios de política pública).

Las reglas que antes estaban escritas en el código ahora viven en la tabla
``politicas`` y las edita un Admin Senior desde "Políticas y reglas":

- montos: monto de cada pago por programa de beca (B/.).
- anios_residencia_minimos: años mínimos de residencia para extranjeros.
- documentos_por_programa: documentos que exige cada programa. A esos se suman
  siempre los que dependen de la situación del estudiante (menor de edad,
  extranjero, nivel educativo, discapacidad).
- max_archivo_mb: límite de cada archivo (1 a 4 MB; Vercel no acepta más de 4.5).
- periodicidad_pago: mensual, trimestral, semestral o anual. Define el periodo
  de cada pago, y solo puede haber un pago por beca y periodo.

Cada cambio crea una versión nueva (nunca se edita una anterior) con quién,
cuándo, el motivo y, por regla, el valor anterior y el nuevo.
"""
from datetime import date
from decimal import Decimal, InvalidOperation

from flask import g, has_app_context

from extensions import db
from models import Politica, TipoDocumento
from scholarship_catalog import PROGRAMS

PERIODICIDADES = {
    "mensual": "Mensual",
    "trimestral": "Trimestral",
    "semestral": "Semestral",
    "anual": "Anual",
}
LIMITE_VERCEL_MB = 4
BASE = ["Identificación del estudiante", "Foto carné"]
SOCIOECONOMICOS = {"socioeconomico", "vulnerabilidad", "corregimiento", "trabajo_infantil"}
CON_OTRO_DOCUMENTO = {"internacional", "puesto_distinguido", "deporte", "bellas_artes", "cultura",
                      "servidores_publicos"}
MONTOS_INICIALES = {
    "concurso_primaria": "20.00", "concurso_premedia_media": "30.00", "concurso_primer_ingreso": "60.00",
    "concurso_continuacion": "60.00", "concurso_postgrado": "120.00", "puesto_distinguido": "100.00",
    "exoneracion": "40.00", "deporte": "80.00", "bellas_artes": "80.00", "cultura": "80.00",
    "pase_u": "20.00", "socioeconomico": "50.00", "discapacidad": "60.00", "vulnerabilidad": "50.00",
    "corregimiento": "40.00", "trabajo_infantil": "40.00", "internacional": "500.00",
    "servidores_publicos": "150.00",
}
ETIQUETAS = {
    "anios_residencia_minimos": "Años mínimos de residencia (extranjeros)",
    "max_archivo_mb": "Límite de tamaño por archivo (MB)",
    "periodicidad_pago": "Periodicidad de pago",
}
NOMBRE_PROGRAMA = {program["id"]: program["nombre"] for program in PROGRAMS}


def valores_iniciales():
    """Las mismas reglas que tenía el código antes del Sprint 10."""
    documentos = {}
    for program in PROGRAMS:
        lista = list(BASE)
        if program["id"] in SOCIOECONOMICOS:
            lista.append("Declaración jurada socioeconómica")
        if program["id"] in CON_OTRO_DOCUMENTO:
            lista.append("Otro documento")
        documentos[program["id"]] = lista
    return {
        "montos": dict(MONTOS_INICIALES),
        "anios_residencia_minimos": 11,
        "documentos_por_programa": documentos,
        "max_archivo_mb": 4,
        "periodicidad_pago": "mensual",
    }


def politica_vigente():
    """Versión vigente (la de mayor número). Se guarda en ``g`` para no repetir
    la consulta dentro de la misma petición."""
    cache = g.get("_politica_vigente") if has_app_context() else None
    if cache is not None:
        return cache
    fila = db.session.query(Politica).order_by(Politica.version.desc()).first()
    if fila is None:
        # Base nueva: la versión 1 son los valores iniciales.
        fila = Politica(version=1, valores=valores_iniciales(), motivo="Valores iniciales del sistema", cambios=[])
        db.session.add(fila)
        db.session.flush()
    if has_app_context():
        g._politica_vigente = fila
    return fila


def valor(nombre):
    valores = politica_vigente().valores
    return valores.get(nombre, valores_iniciales()[nombre])


def monto_programa(programa):
    monto = valor("montos").get(programa)
    return Decimal(str(monto)) if monto is not None else None


def documentos_programa(programa):
    return list(valor("documentos_por_programa").get(programa, BASE))


def max_archivo_mb():
    return min(int(valor("max_archivo_mb")), LIMITE_VERCEL_MB)


def anios_residencia_minimos():
    return int(valor("anios_residencia_minimos"))


def periodo_de(fecha, periodicidad=None):
    """Periodo de pago que corresponde a una fecha: 2026-11, 2026-T4, 2026-S2 o 2026."""
    periodicidad = periodicidad or valor("periodicidad_pago")
    if periodicidad == "mensual":
        return f"{fecha.year}-{fecha.month:02d}"
    if periodicidad == "trimestral":
        return f"{fecha.year}-T{(fecha.month - 1) // 3 + 1}"
    if periodicidad == "semestral":
        return f"{fecha.year}-S{1 if fecha.month <= 6 else 2}"
    return str(fecha.year)


def validar(nuevos):
    """Revisa los valores enviados por el Senior. Devuelve (valores_limpios, error)."""
    if not isinstance(nuevos, dict):
        return None, "Envía los valores de la política."
    limpios = {}
    montos = nuevos.get("montos")
    if not isinstance(montos, dict) or set(montos) != set(NOMBRE_PROGRAMA):
        return None, "Indica el monto de cada uno de los programas de beca."
    limpios["montos"] = {}
    for programa, monto in montos.items():
        try:
            numero = Decimal(str(monto))
            if not numero.is_finite() or numero <= 0 or numero > 100000 or numero.as_tuple().exponent < -2:
                raise InvalidOperation
        except (InvalidOperation, ValueError, TypeError):
            return None, f"El monto de «{NOMBRE_PROGRAMA[programa]}» debe ser mayor que 0 y tener máximo dos decimales."
        limpios["montos"][programa] = f"{numero:.2f}"
    anios = nuevos.get("anios_residencia_minimos")
    if type(anios) is not int or not 0 <= anios <= 50:
        return None, "Los años mínimos de residencia deben ser un número entero entre 0 y 50."
    limpios["anios_residencia_minimos"] = anios
    mb = nuevos.get("max_archivo_mb")
    if type(mb) is not int or not 1 <= mb <= LIMITE_VERCEL_MB:
        return None, f"El límite de archivo debe estar entre 1 y {LIMITE_VERCEL_MB} MB (Vercel no acepta más de 4.5 MB)."
    limpios["max_archivo_mb"] = mb
    if nuevos.get("periodicidad_pago") not in PERIODICIDADES:
        return None, "La periodicidad debe ser mensual, trimestral, semestral o anual."
    limpios["periodicidad_pago"] = nuevos["periodicidad_pago"]
    documentos = nuevos.get("documentos_por_programa")
    catalogo = {fila.nombre for fila in db.session.query(TipoDocumento).all()}
    if not isinstance(documentos, dict) or set(documentos) != set(NOMBRE_PROGRAMA):
        return None, "Indica los documentos de cada programa de beca."
    limpios["documentos_por_programa"] = {}
    for programa, lista in documentos.items():
        if not isinstance(lista, list) or not all(isinstance(nombre, str) for nombre in lista):
            return None, f"Los documentos de «{NOMBRE_PROGRAMA[programa]}» no son válidos."
        desconocidos = set(lista) - catalogo
        if desconocidos:
            return None, f"Documento desconocido: {', '.join(sorted(desconocidos))}."
        if "Identificación del estudiante" not in lista:
            return None, f"«{NOMBRE_PROGRAMA[programa]}» debe exigir al menos la identificación del estudiante."
        limpios["documentos_por_programa"][programa] = sorted(set(lista), key=lista.index)
    return limpios, None


def diferencias(anteriores, nuevos):
    """Lista legible de lo que cambió: regla, valor anterior y nuevo."""
    cambios = []
    for programa, nombre in NOMBRE_PROGRAMA.items():
        antes = anteriores.get("montos", {}).get(programa)
        despues = nuevos["montos"][programa]
        if antes is None or Decimal(str(antes)) != Decimal(despues):
            cambios.append({"regla": f"montos.{programa}", "etiqueta": f"Monto · {nombre}",
                            "anterior": f"B/. {antes}" if antes is not None else None,
                            "nuevo": f"B/. {despues}"})
    for clave in ("anios_residencia_minimos", "max_archivo_mb", "periodicidad_pago"):
        if anteriores.get(clave) != nuevos[clave]:
            formato = (lambda v: PERIODICIDADES.get(v, v)) if clave == "periodicidad_pago" else str
            cambios.append({"regla": clave, "etiqueta": ETIQUETAS[clave],
                            "anterior": formato(anteriores.get(clave)) if anteriores.get(clave) is not None else None,
                            "nuevo": formato(nuevos[clave])})
    for programa, nombre in NOMBRE_PROGRAMA.items():
        antes = anteriores.get("documentos_por_programa", {}).get(programa, [])
        despues = nuevos["documentos_por_programa"][programa]
        if set(antes) != set(despues):
            cambios.append({"regla": f"documentos.{programa}", "etiqueta": f"Documentos · {nombre}",
                            "anterior": ", ".join(antes) or "(ninguno)", "nuevo": ", ".join(despues)})
    return cambios


def crear_version(nuevos, motivo, admin_id):
    """Crea la versión siguiente. Devuelve (politica, cambios, error)."""
    actual = politica_vigente()
    limpios, problema = validar(nuevos)
    if problema:
        return None, None, problema
    motivo = motivo.strip() if isinstance(motivo, str) else ""
    if len(motivo) < 5:
        return None, None, "Escribe el motivo del cambio (por ejemplo, la resolución o ley que lo ordena)."
    cambios = diferencias(actual.valores, limpios)
    if not cambios:
        return None, None, "No hay cambios respecto a la política vigente."
    nueva = Politica(version=actual.version + 1, valores=limpios, cambios=cambios,
                     motivo=motivo[:500], creado_por_id=admin_id)
    db.session.add(nueva)
    db.session.flush()
    g._politica_vigente = nueva
    return nueva, cambios, None


def politica_json(fila, incluir_valores=True):
    datos = {
        "version": fila.version,
        "motivo": fila.motivo,
        "cambios": fila.cambios or [],
        "creada_en": fila.creado_en.isoformat() if fila.creado_en else None,
        "creada_por": (fila.creado_por.nombre_completo or fila.creado_por.usuario) if fila.creado_por else "Sistema",
    }
    if incluir_valores:
        datos["valores"] = fila.valores
    return datos


def hoy():
    return date.today()
