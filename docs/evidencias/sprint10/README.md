# Cierre del Sprint 10 — Evidencia en el sitio publicado

- **Sitio:** https://becas-frontend-xi.vercel.app
- **Fecha:** 28 de noviembre de 2026
- **Herramienta:** Robot Framework + Browser (Chromium), suite `tests/robot-demo/cierre.robot`
  (se corre con `python tests/correr_cierre.py <url> <archivo de usuarios> <carpeta>`)
- **Resultado:** 11 de 11 casos aprobados, 20 capturas (computadora 1366 px y celular 390 px)
- **Reportes:** `report.html` y `log.html` (sin contraseñas: la suite las recibe por nombre de variable)
- Después de la evidencia se reinició la demo (`scripts/demo.py`) para dejar los datos limpios.

| # | Funcionalidad | Qué se comprueba | Capturas |
|---|---|---|---|
| 01 | Transparencia pública | Cifras generales en el portal, sin datos personales | `01` |
| 02 | Indicadores del Senior | Solicitudes por estado, tiempos, carga por Junior, pagos bloqueados, duplicados | `02` |
| 03 | Políticas y reglas | El Senior cambia el monto de PASE-U con motivo; nace la versión 3 con valor anterior y nuevo | `03a`, `03b` |
| 04 | Asignación | El Senior asigna una solicitud a un Junior de otra sede | `04a` |
| 05 | Notificaciones + revisión | El Junior ve el aviso en la campanita y remite la solicitud al Senior | `05a`, `05b` |
| 06 | Decisión | Un Senior aprueba y se crea la beca | `06` |
| 07 | Validación de pagos | Un pago válido se programa; uno con cuenta sin verificar y otro con monto distinto se bloquean y quedan como intentos rechazados | `07a`–`07c` |
| 08 | Duplicados | Alertas de teléfono y cuenta bancaria; el Senior marca una como revisada con nota | `08a`, `08b` |
| 09 | Auditoría | Los pagos bloqueados aparecen en la auditoría | `09` |
| 10 | Transparencia para el estudiante | Línea de tiempo Enviada → Junior → Senior → Aprobada → Pagada, historial de pagos y campanita | `10a`, `10b` |
| 11 | Celular | Transparencia, línea de tiempo, indicadores y pagos rechazados a 390 px | `11a`–`11d` |

La misma suite corre en GitHub Actions en cada push, sobre una base de demostración creada desde cero (`crear_base_nueva.py` + `usuarios_prueba.py` + `demo.py`).
