# Sistema de Becas (IFARHU) — Caso 6

Aplicación web para gestionar becas: el estudiante crea su cuenta y postula, un
Admin Senior asigna la solicitud a un Junior, el Junior revisa los documentos y
cualquier Senior aprueba o rechaza. La aprobación crea la beca y los pagos quedan
trazados y auditados.

**Sitio publicado:** https://becas-frontend-xi.vercel.app

## Estructura

Desde el Sprint 10, frontend y backend viven en este mismo repositorio y se
publican juntos en un solo proyecto de Vercel (mismo dominio, sin CORS).

| Carpeta / archivo | Qué es |
|---|---|
| `public/` | Frontend: HTML, CSS y JavaScript sin build. Vercel lo sirve como archivos estáticos. |
| `app.py`, `routes/`, `models/` | API en Flask. El frontend la llama en `/api/...`. |
| `db/esquema_completo.sql` | Estructura completa de la base (17 tablas, con RLS). |
| `migrations/` | Cambios aplicados a la base existente, en orden de fecha. |
| `scripts/` | Crear la base, usuarios de prueba, respaldo y restauración, desbloquear logins. |
| `tests/` | Pruebas `unittest`, Robot Framework de API (`tests/robot`) y de navegador (`tests/robot-ui`). |
| `.github/workflows/ci.yml` | Pruebas en cada push y publicación en Vercel si pasan. |

## Correr en local

Requiere Python 3.12. Desde esta carpeta, en PowerShell:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # completa DATABASE_URL y SECRET_KEY
flask --app app run --port 5000
```

Abre http://127.0.0.1:5000: el mismo servidor entrega el sitio y la API.

## Pruebas

```powershell
python -m unittest discover -s tests -t .      # 74 pruebas, base SQLite en memoria
```

Las suites Robot (API y navegador) corren en GitHub Actions contra un
PostgreSQL temporal; para correrlas en local ver `tests/robot/README.md`.

## Transparente, seguro y adaptable

Respuesta del sistema a "¿cómo diseñarías un sistema transparente, seguro y
adaptable a cambios de política pública?" (errores de pago y datos duplicados):

- **Adaptable:** "Políticas y reglas" (Senior) cambia montos, residencia mínima,
  documentos por programa, límite de archivo y periodicidad de pago sin tocar el
  código (`politica.py`). Cada cambio es una versión con quién, cuándo, motivo y
  valor anterior/nuevo; solicitudes y pagos guardan la versión con que se evaluaron.
- **Pagos sin errores:** antes de registrar un pago se valida que la beca esté
  activa, que no exista pago en el mismo periodo, que el monto sea el de la
  política y que la cuenta esté verificada. Cada bloqueo queda como "intento
  rechazado" y en la auditoría.
- **Sin duplicados:** además de cédula y correo únicos, `duplicados.py` alerta de
  cuentas bancarias, teléfonos y nombre + fecha de nacimiento repetidos; el
  Senior las revisa en "Alertas de duplicados".
- **Transparencia:** línea de tiempo de cada solicitud para el estudiante
  (`trazabilidad.py`), campanita de notificaciones, cifras públicas sin datos
  personales en el portal y panel de "Indicadores" para el Senior.

## Reglas principales

- **Revisión sin sedes:** las solicitudes nuevas llegan a todos los Seniors; un
  Senior las asigna a cualquier Junior que no esté de vacaciones. Si un Junior
  sale de vacaciones, su trabajo pasa solo al Junior disponible con menos carga.
- **Cédula:** una sola regla en navegador y servidor (`identificacion.py` y
  `public/frontend/js/identificacion.js`): 1–13, AV, PI, PE, E y N.
- **Archivos:** hasta 4 MB, en un bucket privado de Supabase en producción.
- **Seguridad:** RLS en todas las tablas, bloqueo de 15 minutos tras 5 intentos
  fallidos de inicio de sesión y auditoría de cada acción administrativa.

Más detalles: `DESPLIEGUE.md` (publicar y operar) y `GUIA_API.md` (rutas de la API).

## Normas de trabajo

- Ramas: `main` es lo publicado; cada cambio en una rama propia y se une con un
  pull request revisado por otro integrante.
- Commits en español, en imperativo y con una línea de resumen ("Agregar…", "Corregir…").
- Ningún archivo con contraseñas (`.env`, respaldos, `usuarios-prueba.txt`) entra al repositorio.
