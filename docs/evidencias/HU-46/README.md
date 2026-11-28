# HU-46 — Evidencia de los 5 escenarios en el sitio publicado

- **Sitio:** https://becas-frontend-xi.vercel.app
- **Fecha:** 27 de noviembre de 2026
- **Herramienta:** Robot Framework + Browser (Chromium), suite `tests/robot-ui/sprint10.robot`
- **Resultado:** 5 de 5 escenarios aprobados, más la prueba de bloqueo de la HU-48 (6 de 6)
- **Reportes:** `report.html` (resumen) y `log.html` (paso a paso, sin contraseñas)

| # | Escenario | Qué se comprueba | Resultado | Capturas |
|---|---|---|---|---|
| 1 | Registro válido | Cédula 8-xxx-xxxxxx crea la cuenta; aparece el aviso flotante | Aprobado | `01-registro-valido.png` |
| 2 | Formato inválido | Provincia 14: lo rechaza el navegador y también el servidor (API, 400) | Aprobado | `02-cedula-invalida.png` |
| 3 | E sin requisitos | Prefijo E con 12 años pero sin certificación: el registro se rechaza | Aprobado | `03-e-sin-certificacion.png` |
| 4 | E con certificación | El registro queda con la certificación pendiente; el Junior la ve y la aprueba (HU-45); el estudiante ve "Aprobada" | Aprobado | `04a` a `04d` |
| 5 | Reasignación por vacaciones | El Senior asigna la solicitud a un Junior; al programarle vacaciones hoy, pasa sola a otro Junior | Aprobado | `05a` a `05c` |
| — | HU-48 bloqueo | Al quinto intento fallido aparece el aviso de bloqueo de 15 minutos | Aprobado | `06-bloqueo-de-sesion.png` |

Notas:
- Cada corrida usa cédulas y correos nuevos, así que se puede repetir. Deja en la
  base cuentas de prueba (`hu46-...@example.test`) y un Junior `qa-vac-...`.
- El escenario 3 se repitió una vez: la primera corrida destapó que el registro
  dejaba visible el mensaje anterior mientras enviaba. Se corrigió (commit
  "Registro: borrar el mensaje anterior al enviar de nuevo") y volvió a pasar.
- La misma suite corre en GitHub Actions en cada push (HU-47), contra una base temporal.
