# Sistema de Becas IFARHU — Backend (API REST)

## Contexto del proyecto

Proyecto académico (curso de Tópicos, metodología Scrum) que construye un sistema de gestión de becas para IFARHU (Instituto para la Formación y Aprovechamiento de Recursos Humanos), basado en la Ley 40 de 2010. El sistema resuelve un problema real de errores en pagos y duplicidad de datos de estudiantes becados.

Este repositorio es **solo el backend**. El frontend (Flask + Jinja templates) vive en un repositorio/carpeta separado y consumirá esta API por HTTP. No generes vistas HTML ni sirvas archivos estáticos desde aquí.

## Stack técnico

- **Python 3.11+** con **Flask** para la API REST.
- **SQLAlchemy** + **psycopg2-binary** para el acceso a base de datos.
- **PostgreSQL** alojado en **Supabase** (mira el test de coneccion y el .env).
- **python-dotenv** para cargar variables de entorno desde `.env`.
- **Flask-CORS** para permitir peticiones del frontend (origen distinto).
- **Werkzeug security** (`generate_password_hash` / `check_password_hash`) para el hash de contraseñas — no uses una librería de hashing distinta.
- **Robot Framework** para pruebas automatizadas de la API.
- **GitHub Actions** para correr las pruebas de Robot Framework en cada push/PR.

## Variables de entorno

El proyecto ya tiene un `.env` (no versionado) con:
```
DATABASE_URL=postgresql://postgres:PASSWORD@db.xxxxxxxxxxxx.supabase.co:5432/postgres
SECRET_KEY=<clave para sesiones/tokens>
```
Genera un `.env.example` con las mismas claves sin valores reales, y asegúrate de que `.env` esté en `.gitignore`.

## Esquema de base de datos (ya existe en Supabase, no lo recrees — genera los modelos SQLAlchemy que coincidan exactamente con esto)

```sql
CREATE TABLE universidades (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(150) NOT NULL,
    tipo VARCHAR(10) NOT NULL CHECK (tipo IN ('publica', 'privada'))
);

CREATE TABLE estudiantes (
    id SERIAL PRIMARY KEY,
    cedula VARCHAR(20) NOT NULL UNIQUE,
    nombre VARCHAR(100) NOT NULL,
    apellido VARCHAR(100) NOT NULL,
    universidad_id INTEGER REFERENCES universidades(id),
    correo VARCHAR(150),
    telefono VARCHAR(20),
    fecha_registro TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE administradores (
    id SERIAL PRIMARY KEY,
    usuario VARCHAR(50) NOT NULL UNIQUE,
    contrasena_hash VARCHAR(255) NOT NULL,
    nombre_completo VARCHAR(150),
    fecha_creacion TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE tipos_beca (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL
);

CREATE TABLE becas (
    id SERIAL PRIMARY KEY,
    estudiante_id INTEGER NOT NULL REFERENCES estudiantes(id),
    tipo_beca_id INTEGER NOT NULL REFERENCES tipos_beca(id),
    fecha_otorgamiento DATE NOT NULL,
    estado VARCHAR(10) NOT NULL DEFAULT 'activa' CHECK (estado IN ('activa', 'inactiva'))
);

CREATE TABLE pagos (
    id SERIAL PRIMARY KEY,
    beca_id INTEGER NOT NULL REFERENCES becas(id),
    monto DECIMAL(10,2) NOT NULL,
    fecha_pago DATE NOT NULL,
    estado VARCHAR(10) NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente', 'pagado'))
);

CREATE TABLE tipos_documento (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL
);

CREATE TABLE documentos (
    id SERIAL PRIMARY KEY,
    estudiante_id INTEGER NOT NULL REFERENCES estudiantes(id),
    tipo_documento_id INTEGER NOT NULL REFERENCES tipos_documento(id),
    ruta_archivo VARCHAR(255) NOT NULL,
    fecha_carga TIMESTAMP NOT NULL DEFAULT now(),
    estado VARCHAR(15) NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente', 'verificado'))
);
```

## Estructura de carpetas esperada

```
backend/
├── app.py                  # factory de la app Flask, registra blueprints
├── config.py                # carga DATABASE_URL, SECRET_KEY desde .env
├── extensions.py            # instancia de SQLAlchemy, CORS
├── models/
│   ├── universidad.py
│   ├── estudiante.py
│   ├── administrador.py
│   ├── tipo_beca.py
│   ├── beca.py
│   ├── pago.py
│   ├── tipo_documento.py
│   └── documento.py
├── routes/
│   ├── auth.py
│   ├── estudiantes.py
│   ├── universidades.py
│   ├── becas.py
│   ├── pagos.py
│   └── documentos.py
├── requirements.txt
├── .env.example
├── .gitignore
├── tests/
│   └── robot/               # suites de Robot Framework
└── .github/
    └── workflows/
        └── tests.yml         # workflow de GitHub Actions
```

## Endpoints a implementar (mapeados a las historias de usuario)

### Auth (Épica 5)
- `POST /auth/login` — recibe `usuario` y `contrasena`, valida contra `administradores.contrasena_hash` con `check_password_hash`, retorna token de sesión (JWT simple o sesión Flask, lo que sea más sencillo de implementar). Rechaza credenciales inválidas con 401.

### Estudiantes (Épica 1)
- `POST /estudiantes` — crea estudiante (`cedula`, `nombre`, `apellido`, `universidad_id`, `correo`, `telefono`). **Antes de insertar, verifica si la cédula ya existe** y responde `409 Conflict` con un mensaje claro si es así (HU-1.2.1, HU-1.2.2).
- `GET /estudiantes` — lista todos los estudiantes (para el listado del frontend).
- `GET /estudiantes/<id>` — detalle de un estudiante.

### Universidades (soporte a HU-1.1.2)
- `GET /universidades` — lista para poblar el select del formulario de registro.

### Becas (Épica 2)
- `GET /tipos-beca` — lista de tipos de beca disponibles.
- `POST /becas` — asigna una beca a un estudiante existente (`estudiante_id`, `tipo_beca_id`, `fecha_otorgamiento`). Verifica que el estudiante exista antes de crear.
- `PATCH /becas/<id>/estado` — cambia `estado` a `activa` o `inactiva` (HU-2.2.1).
- `GET /estudiantes/<id>/becas` — becas de un estudiante.

### Pagos (Épica 3)
- `POST /pagos` — registra un pago (`beca_id`, `monto`, `fecha_pago`). **Debe fallar con 400 si `beca_id` no existe** (HU-3.1.2).
- `PATCH /pagos/<id>/estado` — cambia `estado` a `pendiente` o `pagado`.
- `GET /estudiantes/<id>/pagos` — historial de pagos de un estudiante, recorriendo sus becas (HU-3.2.1).

### Documentos (Épica 4)
- `GET /tipos-documento` — lista de tipos de documento.
- `POST /documentos` — sube un archivo (PDF/imagen) asociado a un estudiante y un tipo de documento; guarda el archivo en disco o storage y registra la ruta en `ruta_archivo`. `estado` queda en `pendiente` por defecto (HU-4.2.1).
- `PATCH /documentos/<id>/estado` — cambia `estado` a `verificado` (HU-4.2.2).
- `GET /estudiantes/<id>/documentos` — documentos de un estudiante.

## Requisitos no funcionales (Épica 5, Feature 5.2)

- Usa siempre el ORM de SQLAlchemy (consultas parametrizadas) — nunca construyas SQL con f-strings o concatenación, para prevenir inyección SQL.
- Valida en cada endpoint que los campos requeridos existan y tengan el tipo/formato correcto antes de tocar la base de datos; responde `400 Bad Request` con un mensaje descriptivo si falla la validación.
- Todas las respuestas deben ser JSON, incluidos los errores: `{"error": "mensaje"}`.
- HTTPS se resuelve en el hosting/despliegue, no en el código — no lo implementes en Flask.

## Pruebas con Robot Framework

Genera una suite básica en `tests/robot/` que cubra al menos:
- Login exitoso y fallido.
- Registro de estudiante exitoso.
- Registro de estudiante con cédula duplicada (debe responder 409).
- Registro de pago sin beca asociada (debe responder 400).

Usa la librería `RequestsLibrary` de Robot Framework para golpear la API corriendo localmente. La URL base debe leerse de una variable de entorno o de un archivo de variables, no hardcodeada.

## GitHub Actions

Genera `.github/workflows/tests.yml` que, en cada push y pull request:
1. Instale Python y las dependencias de `requirements.txt`.
2. Instale `robotframework` y `robotframework-requests`.
3. Levante la app Flask en background (o contra la base de Supabase usando el secret `DATABASE_URL`).
4. Corra las suites de `tests/robot/`.
5. Falle el workflow si alguna prueba falla.

La variable `DATABASE_URL` debe leerse desde `secrets.DATABASE_URL` (ya configurado en el repositorio), nunca escrita en el YAML.

## Entregable adicional: guía de consumo de la API para el equipo de frontend

Además del código, genera un archivo **`GUIA_API.md`** en la raíz del proyecto, pensado para que el equipo de frontend (o sus asistentes de IA) sepan cómo consumir la API sin tener que leer el código del backend. Debe incluir, por cada endpoint de la lista de arriba:

- Método HTTP y ruta completa.
- Descripción breve de qué hace.
- Parámetros de ruta y query (si aplica).
- Ejemplo de cuerpo de la petición (JSON) cuando aplique.
- Ejemplo de respuesta exitosa (JSON) con su código de estado.
- Posibles respuestas de error con su código de estado y estructura (ej. `409` por cédula duplicada, `400` por beca inexistente, `401` por login inválido).
- Una sección inicial explicando la URL base de la API en desarrollo (ej. `http://localhost:5000`) y cómo se envía el token de autenticación (header, cookie de sesión, etc., según lo que implementes en `/auth/login`).

Este archivo es el que el equipo de frontend le va a pasar directamente a su asistente de IA para que sepa cómo integrar los formularios y listados contra esta API, así que debe ser autocontenido y no asumir que quien lo lee vio el código.
