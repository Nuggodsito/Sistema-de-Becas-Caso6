# Despliegue y operación

## Cómo está publicado

Un solo proyecto de Vercel (`becas-frontend`) con todo el repositorio:

- `public/` se sirve como sitio estático: https://becas-frontend-xi.vercel.app
- Todo lo demás llega a Flask (`app.py`). El frontend llama a `/api/...` y
  `ApiPrefixMiddleware` quita ese prefijo, así que las rutas siguen siendo
  `/auth/login`, `/solicitudes`, etc.
- `vercel.json` fija el preset de Flask y `.python-version` fija Python 3.12.
- Base de datos y archivos en Supabase (proyecto `becas-produccion`).

Antes del Sprint 10 había dos proyectos (frontend y backend). El proyecto
`becas-backend` ya no se usa y se puede borrar desde el panel de Vercel.

## Publicar

**Automático (HU-47):** cada push a `main` corre en GitHub Actions las pruebas
`unittest`, las suites Robot (API y navegador) y la restauración de un
respaldo. Si todo pasa, el trabajo `publicar` despliega en Vercel; si algo
falla, no se publica. Necesita el secreto `VERCEL_TOKEN` en el repositorio:

```powershell
npx vercel tokens create github-actions-sistema-becas --project becas-frontend
gh secret set VERCEL_TOKEN --repo Nuggodsito/Sistema-de-Becas-Backend   # pega el token cuando lo pida
```

**Manual (emergencia):** desde la carpeta `Becas`,
`powershell -ExecutionPolicy Bypass -File .\desplegar-vercel.ps1`. Publica el
último commit sin pasar por las pruebas, así que úsalo solo si el CI no está disponible.

## Variables de entorno (Vercel → Production)

| Variable | Valor |
|---|---|
| `DATABASE_URL` | Cadena del *Transaction pooler* de Supabase (puerto 6543) |
| `SECRET_KEY` | Texto largo y aleatorio (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) |
| `STORAGE_BACKEND` | `supabase` |
| `SUPABASE_URL` | `https://<proyecto>.supabase.co` |
| `SUPABASE_SERVICE_ROLE_KEY` | *service_role key* (nunca en el frontend ni en Git) |
| `SUPABASE_BUCKET` | `documentos` |
| `MAX_UPLOAD_MB` | `4` (Vercel no acepta peticiones de más de 4.5 MB) |
| `LOGIN_MAX_INTENTOS`, `LOGIN_BLOQUEO_MINUTOS` | Opcionales: 5 y 15 por defecto (HU-48) |

Si cambias una variable, vuelve a publicar. **Ojo con PowerShell 5.1:**
`"valor" | vercel env add ...` antepone un carácter invisible (BOM) y la app no
arranca; carga las variables desde el panel de Vercel o desde Python.

## Base de datos

- **Base nueva y vacía:** `python scripts/crear_base_nueva.py --csv-dir <carpeta con los *_rows.csv> --usuarios <archivo fuera del repo>`.
  Crea las 17 tablas (`db/esquema_completo.sql`, con RLS), carga los catálogos y verifica contra los modelos.
- **Base existente:** aplica en orden los archivos de `migrations/` que falten. El último es `20261128_politicas_transparencia.sql`.
- **Datos de demostración:** `python scripts/demo.py --usuarios ..\usuarios-prueba.txt` borra la demo anterior
  (y las cuentas de pruebas HU-46) y crea 27 estudiantes ficticios con solicitudes en todos los estados, becas,
  pagos, pagos bloqueados, duplicados y un cambio de política. Se puede repetir antes de cada presentación.
- **Usuarios de prueba** (2 Seniors, 3 Juniors, 3 estudiantes): `python scripts/usuarios_prueba.py --usuarios ..\usuarios-prueba.txt`.
  Se puede repetir: renueva las contraseñas y no duplica nada.
- **Desbloquear inicios de sesión** (HU-48): `python scripts/desbloquear_login.py` (o `--ver` para solo listarlos).

## Respaldo y restauración (HU-49)

- **Generar:** `python scripts/respaldo_bd.py` → `respaldos/respaldo_AAAAMMDD_HHMMSS.sql`.
  También se descarga desde el panel: **Administradores → Descargar respaldo** (solo Senior; queda en la auditoría).
- **Restaurar:** en una base **vacía**, `DATABASE_URL=<base vacía>` y luego
  `python scripts/restaurar_respaldo.py respaldos/respaldo_....sql`. Crea la estructura
  y carga los datos en una sola transacción; se niega a correr si la base ya tiene tablas.
- El CI restaura un respaldo en una base vacía en cada push y compara las filas.
- El respaldo incluye datos personales y hashes de contraseñas: guárdalo en un lugar privado.
  Los archivos de Storage no están en la base; se respaldan aparte desde Supabase.

## Correo de notificaciones (opcional)

Las notificaciones siempre aparecen en la campanita. Para que además lleguen por
correo con [Resend](https://resend.com) (plan gratuito), agrega en Vercel:

| Variable | Valor |
|---|---|
| `RESEND_API_KEY` | La clave creada en Resend → API Keys |
| `RESEND_REMITENTE` | `Sistema de Becas <onboarding@resend.dev>` (sin dominio propio) |
| `RESEND_REDIRIGIR_A` | El correo de tu cuenta de Resend: sin dominio propio, Resend solo entrega ahí |

## Problemas conocidos

- **"The commit author doesn't have access to this team"**: Vercel bloquea
  `vercel deploy` si el autor del último commit no es miembro de la cuenta.
  Por eso tanto el CI como `desplegar-vercel.ps1` publican una copia sin `.git`.
- **Primera petición lenta (~1–2 s):** la función de Python "despierta" si nadie
  la usó en un rato (arranque en frío). Las siguientes tardan unos 150–250 ms.
