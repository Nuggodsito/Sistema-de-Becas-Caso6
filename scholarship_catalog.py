"""Program catalog exposed to student applications.

Program availability and document checklists must be confirmed against each
official IFARHU call; this catalog names the program families offered.
"""

PROGRAMS = [
    {"id": "concurso_primaria", "nombre": "Concurso General — Primaria", "categoria": "Becas nacionales"},
    {"id": "concurso_premedia_media", "nombre": "Concurso General — Premedia y Media", "categoria": "Becas nacionales"},
    {"id": "concurso_primer_ingreso", "nombre": "Concurso General — Universidad, primer ingreso", "categoria": "Becas nacionales"},
    {"id": "concurso_continuacion", "nombre": "Concurso General — Universidad, continuación", "categoria": "Becas nacionales"},
    {"id": "concurso_postgrado", "nombre": "Concurso General — Postgrado / Maestría", "categoria": "Becas nacionales"},
    {"id": "puesto_distinguido", "nombre": "Puesto distinguido", "categoria": "Becas nacionales"},
    {"id": "exoneracion", "nombre": "Exoneración de impuesto de inmueble", "categoria": "Becas nacionales"},
    {"id": "deporte", "nombre": "Beca deportiva", "categoria": "Becas nacionales"},
    {"id": "bellas_artes", "nombre": "Bellas artes", "categoria": "Becas nacionales"},
    {"id": "cultura", "nombre": "Área cultural", "categoria": "Becas nacionales"},
    {"id": "pase_u", "nombre": "PASE-U", "categoria": "Apoyos y situaciones especiales"},
    {"id": "socioeconomico", "nombre": "Asistencia socioeconómica", "categoria": "Apoyos y situaciones especiales"},
    {"id": "discapacidad", "nombre": "Apoyo por discapacidad", "categoria": "Apoyos y situaciones especiales"},
    {"id": "vulnerabilidad", "nombre": "Vulnerabilidad / pobreza", "categoria": "Apoyos y situaciones especiales"},
    {"id": "corregimiento", "nombre": "Apoyo por corregimiento", "categoria": "Apoyos y situaciones especiales"},
    {"id": "trabajo_infantil", "nombre": "Erradicación del trabajo infantil", "categoria": "Apoyos y situaciones especiales"},
    {"id": "internacional", "nombre": "Beca internacional", "categoria": "Becas internacionales"},
    {"id": "servidores_publicos", "nombre": "Perfeccionamiento profesional para servidores públicos", "categoria": "Programas especiales"},
]

PROGRAM_IDS = {program["id"] for program in PROGRAMS}

SOCIOECONOMIC_PROGRAMS = {"socioeconomico", "vulnerabilidad", "corregimiento", "trabajo_infantil"}
