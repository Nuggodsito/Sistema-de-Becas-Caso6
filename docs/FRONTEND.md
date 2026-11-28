# Frontend del Sistema de Becas

Este directorio contiene el cliente web estático. No requiere Flask, MySQL ni las dependencias de `requirements.txt` para ejecutarse.

## Configuración

`config.js` elige la URL de la API automáticamente:

- En `localhost` / `127.0.0.1` usa `http://127.0.0.1:5000` (Flask de desarrollo).
- En cualquier otro dominio (Vercel) usa `/api`, que `vercel.json` reenvía al backend.

`maxUploadMb` (4 MB) debe coincidir con `MAX_UPLOAD_MB` del backend.

## Despliegue en Vercel

1. Despliega primero el backend y copia su URL (por ejemplo `https://mi-backend.vercel.app`).
2. En `vercel.json` (raíz del repositorio), reemplaza `https://CAMBIA-ESTO-backend.vercel.app` por esa URL.
3. Importa este repositorio en Vercel con *Framework Preset* "Other", sin comando de build y con el directorio raíz del repo.

La API debe permitir solicitudes CORS desde el origen donde se sirva este frontend. El token de autenticación se mantiene en `sessionStorage`.

## Ejecución local

Desde la raíz del repositorio:

```powershell
python -m http.server 8000
```

Abre `http://localhost:8000/` para ver las noticias y la información pública. El inicio de sesión está en `http://localhost:8000/login.html`; después de autenticarte, el portal se carga desde `frontend/index.html`. Si alguien abre `frontend/index.html#login`, será redirigido a `login.html`. La API debe estar activa en paralelo.

## Alcance actual

- Inicio de sesión compartido para administradores y estudiantes, con registro de cuentas estudiantiles.
- Panel administrativo, resumen y gestión de estudiantes y solicitudes.
- Portal estudiantil con perfil, creación/actualización de borradores, carga de documentos e historial de solicitudes.

# Portal con acceso de estudiantes y administradores

El inicio público ofrece registro e inicio de sesión compartido. El inicio de sesión envía al estudiante a `#portal-estudiante` y al administrador a su panel existente. El formulario estudiantil genera una solicitud por separado y conserva su historial.

Para ejecutar esta versión, actualiza también el backend y aplica, en orden, `migrations/20260927_student_application.sql`, `migrations/20260930_student_portal.sql`, `migrations/20261013_application_constraints.sql`, `migrations/20261013_student_province_admin_email.sql` y `migrations/20261019_admin_roles_centros.sql`. Esta última carga el catálogo de centros de atención, agrega los roles junior/senior y el alcance por oficina o provincia. Asigna los centros a los estudiantes y administradores existentes y promueve al menos una cuenta a Senior con SQL antes de iniciar sesión. Configura `frontend/config.js` para que `apiBaseUrl` apunte al backend activo.
