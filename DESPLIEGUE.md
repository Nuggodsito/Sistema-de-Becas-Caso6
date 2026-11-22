# Despliegue y ejecución local

## Local

Requiere Python 3.12 (con 3.15 puede no haber versión de `psycopg2-binary`).

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env   # completa DATABASE_URL y SECRET_KEY
python supa-test.py      # opcional: prueba la conexión
flask --app app run --port 5000
```

En local, `STORAGE_BACKEND=local` guarda los archivos en `uploads/`. El frontend se sirve aparte con `python -m http.server 8000` desde su repositorio.

Pruebas: `python -m unittest discover -s tests -t .`

## Supabase (una sola vez)

1. **Storage → New bucket**: nombre `documentos`, **privado** (no marques "Public bucket"). El backend lo usa con la *service role key*; el navegador nunca accede al bucket directamente.
2. **Project Settings → API**: copia la *Project URL* (`SUPABASE_URL`) y la *service_role key* (`SUPABASE_SERVICE_ROLE_KEY`). Esa clave salta todas las políticas: guárdala solo en Vercel, nunca en el frontend ni en Git.
3. **Connect → Transaction pooler**: copia la cadena (puerto `6543`) para `DATABASE_URL`. Con funciones serverless evita agotar las conexiones directas.
4. Si ya tenías archivos en `uploads/`, súbelos con `python scripts/subir_uploads_a_supabase.py` (los nombres se conservan, así que la base de datos no cambia).

## Base nueva y vacía

Con `DATABASE_URL` apuntando a la base nueva:

```powershell
python scripts/crear_base_nueva.py --csv-dir <carpeta con los *_rows.csv> --usuarios <ruta fuera del repo>\usuarios-prueba.txt
```

Crea las 16 tablas (`db/esquema_completo.sql`, con RLS activado), carga los catálogos y crea un Senior, un Junior y un estudiante de prueba. No ejecutes después las migraciones de `migrations/`: ya están incluidas.

## Vercel: backend

`vercel.json` fija el preset de Flask: sin él, un proyecto creado desde la CLI se publica como sitio estático y devuelve 404. La versión de Python se fija en `.python-version` (3.12). Variables de entorno:

| Variable | Valor |
|---|---|
| `DATABASE_URL` | Cadena del *Transaction pooler* (puerto 6543) |
| `SECRET_KEY` | Texto largo y aleatorio (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) |
| `STORAGE_BACKEND` | `supabase` |
| `SUPABASE_URL` | `https://<proyecto>.supabase.co` |
| `SUPABASE_SERVICE_ROLE_KEY` | *service_role key* |
| `SUPABASE_BUCKET` | `documentos` |
| `FRONTEND_ORIGIN` | URL del frontend en Vercel (solo se usa si se llama a la API sin pasar por `/api`) |

Comprueba `https://<backend>.vercel.app/health` → `{"status":"ok"}`.

**Ojo al cargar variables desde PowerShell 5.1**: `"valor" | vercel env add ...` antepone un BOM invisible (U+FEFF) y la app falla al arrancar. Cárgalas desde el panel de Vercel o desde Python.

**"The commit author doesn't have access to this team"**: Vercel bloquea `vercel deploy` si el autor del último commit no es miembro de la cuenta. La solución es desplegar una copia sin `.git` (`git archive HEAD`) más la carpeta `.vercel`. Así lo hace `desplegar-vercel.ps1`, que está en la carpeta que contiene los dos repos.

## Vercel: frontend

En el repositorio del frontend, cambia la URL de destino en `vercel.json` por la del backend e impórtalo en Vercel (preset "Other", sin build). El frontend llama a `/api/...` y Vercel lo reenvía al backend, así que navegador y API comparten dominio.

## Límites

- **4 MB por archivo** (`MAX_UPLOAD_MB`). Vercel rechaza peticiones de más de 4.5 MB, así que no subas este valor mientras los archivos pasen por el backend.
- Tiempo máximo por petición: el de tu plan de Vercel. El reporte PDF de auditoría está limitado a 500 registros.
