# Sistema de Becas IFARHU — Backend

## Qué es el proyecto

Backend académico para gestionar estudiantes becados, becas, pagos y documentos del sistema de becas de IFARHU. Forma parte de un proyecto de curso desarrollado con metodología Scrum. El frontend se encuentra en un proyecto separado y consume esta API por HTTP.

Este repositorio contiene únicamente la API REST. No renderiza páginas HTML ni sirve el frontend.

## Estado actual

- API implementada con Flask y patrón de factory en `app.py`.
- Modelos SQLAlchemy mapeados a las tablas existentes en Supabase. La aplicación no crea ni migra las tablas de Supabase.
- Rutas implementadas para autenticación, estudiantes, universidades, becas, pagos y documentos.
- Respuestas JSON y validación de las entradas. Las rutas, salvo login y salud, requieren un token Bearer firmado.
- Los documentos PDF e imágenes se guardan en disco local o en Supabase Storage (ver `storage.py`), con límite de 4 MB. La ruta que se guarda en la base es una referencia interna; no existe todavía una ruta HTTP para descargar los archivos.
- Guía de integración del frontend disponible en `GUIA_API.md`.
- Suite Robot Framework en `tests/robot/api.robot`: 7 pruebas pasaron en la ejecución local contra SQLite aislado.
- La conectividad a Supabase fue verificada mediante una consulta `SELECT 1`. La suite Robot aún no se ha ejecutado contra el esquema remoto.
- Hay un workflow en `.github/workflows/tests.yml`. Su ejecución en GitHub y el acceso a sus secrets todavía deben verificarse.

## Tecnologías

- Python 3.11 o posterior
- Flask, Flask-SQLAlchemy, SQLAlchemy y psycopg2-binary
- PostgreSQL en Supabase
- python-dotenv y Flask-CORS
- Werkzeug para verificar hashes de contraseña
- itsdangerous para firmar los tokens Bearer
- Robot Framework y RequestsLibrary para pruebas de API
- GitHub Actions para automatización

## Estructura

```text
app.py                    Factory e inicialización de la API
api.py                    Validación común, serialización y autenticación
config.py                 Variables de entorno y configuración
extensions.py             Extensiones Flask
models/                   Modelos SQLAlchemy
routes/                   Blueprints de autenticación y recursos
tests/robot/              Suite de pruebas HTTP con Robot Framework
tests/prepare_robot_db.py Fixture local SQLite para pruebas aisladas
GUIA_API.md               Contrato y ejemplos para el frontend
.env.example              Plantilla de variables de entorno
.github/workflows/        Automatización CI
```

## Configuración y ejecución

La configuración local se lee de `.env`. Las variables necesarias son:

```dotenv
DATABASE_URL=postgresql://usuario:clave@host:5432/base
SECRET_KEY=una-clave-larga-y-aleatoria
TOKEN_TTL_SECONDS=3600
FRONTEND_ORIGIN=http://localhost:5001
UPLOAD_FOLDER=uploads
```

Instalar dependencias y ejecutar Flask:

```powershell
python -m pip install -r requirements.txt
python -m flask --app app run --debug
```

La API escucha por defecto en `http://localhost:5000`. `GET /health` comprueba que el proceso está activo.

## Recursos de la API implementados

Todas las rutas siguientes —excepto login y salud— requieren `Authorization: Bearer <token>`.

| Recurso | Rutas |
| --- | --- |
| Autenticación | `POST /auth/login` |
| Estudiantes | `POST /estudiantes`, `GET /estudiantes`, `GET /estudiantes/<id>` |
| Universidades | `GET /universidades` |
| Becas | `GET /tipos-beca`, `POST /becas`, `PATCH /becas/<id>/estado`, `GET /estudiantes/<id>/becas` |
| Pagos | `POST /pagos`, `PATCH /pagos/<id>/estado`, `GET /estudiantes/<id>/pagos` |
| Documentos | `GET /tipos-documento`, `POST /documentos`, `PATCH /documentos/<id>/estado`, `GET /estudiantes/<id>/documentos` |
| Salud | `GET /health` |

Los errores de API se devuelven como JSON, por ejemplo `{"error":"mensaje"}`. La guía `GUIA_API.md` contiene ejemplos completos de solicitudes y respuestas.

## Base de datos

Supabase contiene las tablas `universidades`, `estudiantes`, `administradores`, `tipos_beca`, `becas`, `pagos`, `tipos_documento` y `documentos`. Las columnas y relaciones están descritas en los modelos de `models/`. El backend utiliza el ORM y no incluye SQL interpolado ni inicialización automática del esquema remoto.

Los administradores deben existir previamente en `administradores`; `contrasena_hash` debe haberse generado con `werkzeug.security.generate_password_hash`.

## Pruebas

La suite Robot cubre login válido e inválido, autorización, alta y duplicidad de estudiante, pagos con beca inexistente, flujo de beca/pago y carga/verificación de documento.

Para probar localmente sin escribir en Supabase, el fixture crea una base SQLite aislada. Se documentan los comandos y variables en la sección “Suite Robot local aislada” de `GUIA_API.md`. La URL base de las pruebas se configura con `API_BASE_URL`.

## Variables de CI

El workflow instala las dependencias, arranca Flask y ejecuta Robot Framework. La configuración actual usa `DATABASE_URL` desde `secrets.DATABASE_URL`, y requiere credenciales de administrador disponibles en `ROBOT_ADMIN_USER` y `ROBOT_ADMIN_PASSWORD`. Los catálogos de tipos de beca y documentos deben tener registros para los flujos de integración que los consumen.

## Pendientes conocidos

- Validar el workflow en GitHub Actions y confirmar que están configurados los secrets requeridos.
- Ejecutar una prueba de integración controlada contra el esquema real de Supabase.
- Definir almacenamiento persistente y acceso de descarga para documentos antes de desplegar en un entorno efímero.
- Revisar configuración de producción, como servidor WSGI y almacenamiento de secretos, antes del despliegue.
