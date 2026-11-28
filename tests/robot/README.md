# Robot Framework: API del backend

La suite valida autenticación y permisos, reasignación manual y automática por vacaciones, carga y verificación Senior de certificaciones bancarias, protección de datos bancarios y el ciclo de pagos simulados.

## CI en GitHub Actions

El workflow `Backend tests` levanta un PostgreSQL desechable con la base `robot-test`, crea datos sintéticos, ejecuta las pruebas `unittest` y luego la suite Robot. No necesita Secrets ni se conecta a Supabase. El script de preparación se niega a resetear cualquier base remota o cuyo nombre no sea `robot-test` en `localhost`.

## Ejecución local

Usa una instancia PostgreSQL local desechable con una base llamada `robot-test`; el script la elimina y la vuelve a crear. Nunca configures `DATABASE_URL` con Supabase, otra base compartida ni datos reales.

En PowerShell, desde la carpeta del backend:

```powershell
$env:DATABASE_URL = 'postgresql+psycopg2://robot:robot-ci-only@127.0.0.1:5432/robot-test'
$env:SECRET_KEY = 'local-test-only'
python -m pip install -r requirements.txt robotframework robotframework-requests
python tests/prepare_robot_db.py
python -m flask --app app run --host 127.0.0.1 --port 5000
```

En otra terminal, desde esa misma carpeta:

```powershell
python -m robot --outputdir results/robot tests/robot/
```

## En Windows sin PostgreSQL instalado (pgserver)

`pgserver` trae un PostgreSQL desechable que se instala con pip:

```powershell
python -m pip install pgserver robotframework robotframework-requests robotframework-browser
rfbrowser init chromium
python -c "import pgserver; s = pgserver.get_server('pgdata', cleanup_mode=None); print(s.get_uri())"
# Crea la base robot-test en ese servidor y usa su puerto en DATABASE_URL:
$env:DATABASE_URL = 'postgresql+psycopg2://postgres@127.0.0.1:<puerto>/robot-test'
python tests/prepare_robot_db.py
python -m flask --app app run --port 5000          # en otra terminal
python -m robot --outputdir results/robot tests/robot/ tests/robot-ui/
```
