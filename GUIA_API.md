# Guía de consumo de la API

## Conexión y autenticación

En desarrollo, la URL base es `http://localhost:5000`. Todas las rutas de este documento se agregan a esa base. Las respuestas, incluidos los errores, son JSON.

Excepto `POST /auth/login` y `GET /health`, las rutas requieren el token recibido al iniciar sesión. Envíalo en cada petición como `Authorization: Bearer <token>`. El token firmado vence según `TOKEN_TTL_SECONDS` (por defecto, 3600 segundos). Si falta o expiró, la API responde `401`.

Ejemplo de error: `{"error":"Credenciales inválidas."}`. Para llamadas desde el navegador, el origen permitido se configura con `FRONTEND_ORIGIN`.

## Convenciones

- Fechas: `YYYY-MM-DD`; fechas con hora se devuelven en ISO 8601.
- Cuerpos JSON usan `Content-Type: application/json`, salvo la carga de documentos, que usa `multipart/form-data`.
- Las listas devuelven arreglos JSON, incluso cuando no hay elementos (`[]`).
- Los identificadores relacionados deben existir. Los campos opcionales omitidos se guardan como `null`.

## Autenticación

### `POST /auth/login`

Valida un administrador registrado.

Petición:

```json
{"usuario":"admin","contrasena":"tu-clave"}
```

Respuesta `200`:

```json
{"token":"<token-firmado>","token_type":"Bearer","expires_in":3600,"administrador":{"id":1,"usuario":"admin","nombre_completo":"Nombre Admin"}}
```

Errores: `400` si falta usuario/contrasena o no son texto; `401` si las credenciales son inválidas (`{"error":"Credenciales inválidas."}`).

## Estudiantes y universidades

### `POST /estudiantes`

Crea un estudiante. Requiere Bearer token.

```json
{"cedula":"8-123-456","nombre":"Ana","apellido":"Pérez","universidad_id":1,"correo":"ana@example.com","telefono":"6000-0000"}
```

Respuesta `201` (los campos universidad y fecha_registro se incluyen cuando existen):

```json
{"id":12,"cedula":"8-123-456","nombre":"Ana","apellido":"Pérez","universidad_id":1,"universidad":"Universidad Nacional","correo":"ana@example.com","telefono":"6000-0000","fecha_registro":"2026-09-26T10:00:00"}
```

Errores: `400` por campos/tipos/formato inválidos o universidad inexistente; `401` sin token; `409` por cédula duplicada (`{"error":"Ya existe un estudiante con esa cédula."}`).

### `GET /estudiantes`

Lista estudiantes. Respuesta `200`: arreglo de objetos con la misma forma que el estudiante creado. Error `401` sin token.

### `GET /estudiantes/<id>`

Devuelve el detalle del estudiante. Respuesta `200`: objeto estudiante. Errores: `401` sin token; `404` si no existe (`{"error":"Estudiante no encontrado."}`).

### `GET /universidades`

Lista opciones para formularios. Respuesta `200`:

```json
[{"id":1,"nombre":"Universidad Nacional","tipo":"publica"}]
```

Error `401` sin token.

## Becas

### `GET /tipos-beca`

Lista tipos disponibles. Respuesta `200`: `[ {"id":1,"nombre":"Beca académica"} ]`. Error `401` sin token.

### `POST /becas`

Asigna una beca a un estudiante existente.

```json
{"estudiante_id":12,"tipo_beca_id":1,"fecha_otorgamiento":"2026-09-26"}
```

Respuesta `201`:

```json
{"id":4,"estudiante_id":12,"tipo_beca_id":1,"tipo_beca":"Beca académica","fecha_otorgamiento":"2026-09-26","estado":"activa"}
```

Errores: `400` por datos inválidos o tipo inexistente; `401` sin token; `404` si el estudiante no existe.

### `PATCH /becas/<id>/estado`

Cambia el estado de una beca.

```json
{"estado":"inactiva"}
```

Respuesta `200`: objeto beca. Errores: `400` si estado no es `activa` o `inactiva`; `401` sin token; `404` si no existe.

### `GET /estudiantes/<id>/becas`

Lista becas del estudiante. Respuesta `200`: arreglo de objetos beca. Errores: `401` sin token; `404` si no existe el estudiante.

## Pagos

### `POST /pagos`

Registra un pago para una beca existente.

```json
{"beca_id":4,"monto":125.5,"fecha_pago":"2026-10-01"}
```

Respuesta `201`:

```json
{"id":20,"beca_id":4,"monto":"125.50","fecha_pago":"2026-10-01","estado":"pendiente"}
```

Errores: `400` por monto/fecha/campos inválidos o beca inexistente (`{"error":"La beca indicada no existe."}`); `401` sin token.

### `PATCH /pagos/<id>/estado`

Actualiza el estado del pago.

```json
{"estado":"pagado"}
```

Respuesta `200`: objeto pago. Errores: `400` si estado no es `pendiente` o `pagado`; `401` sin token; `404` si el pago no existe.

### `GET /estudiantes/<id>/pagos`

Devuelve el historial de pagos del estudiante, ordenado del más reciente al más antiguo. Respuesta `200`: arreglo de objetos pago. Errores: `401` sin token; `404` si el estudiante no existe.

## Documentos

### `GET /tipos-documento`

Lista tipos disponibles. Respuesta `200`: `[ {"id":1,"nombre":"Identificación"} ]`. Error `401` sin token.

### `POST /documentos`

Carga un PDF o imagen (`PNG`, `JPG`, `JPEG`) de hasta 10 MB. Usa `multipart/form-data` con los campos `estudiante_id`, `tipo_documento_id` y `archivo` (el archivo binario). El estado inicial es `pendiente`.

Respuesta `201`:

```json
{"id":8,"estudiante_id":12,"tipo_documento_id":1,"tipo_documento":"Identificación","ruta_archivo":"<nombre-generado>.pdf","fecha_carga":"2026-09-26T10:00:00","estado":"pendiente"}
```

Errores: `400` por archivo/campos/formato inválidos o tipo inexistente; `401` sin token; `404` si no existe el estudiante; `413` si excede 10 MB. La ruta es una referencia interna del servidor y no una URL pública de descarga.

### `PATCH /documentos/<id>/estado`

Marca un documento como verificado.

```json
{"estado":"verificado"}
```

Respuesta `200`: objeto documento. Errores: `400` si estado no es `verificado`; `401` sin token; `404` si no existe.

### `GET /estudiantes/<id>/documentos`

Lista documentos del estudiante. Respuesta `200`: arreglo de objetos documento. Errores: `401` sin token; `404` si el estudiante no existe.

## Salud del servicio

### `GET /health`

Comprueba que el proceso responde. Respuesta `200`: `{"status":"ok"}`. No requiere token.

## Ejemplo JavaScript

```js
const response = await fetch("http://localhost:5000/estudiantes", {
  headers: { Authorization: `Bearer ${token}` }
});
const data = await response.json();
```

## Ejecución local

Configura `DATABASE_URL` y `SECRET_KEY` en `.env`, instala dependencias e inicia Flask:

```powershell
python -m pip install -r requirements.txt
python -m flask --app app run --debug
```

Los administradores deben existir en la tabla `administradores` y sus claves deben almacenarse con `werkzeug.security.generate_password_hash`. El backend no crea ni altera tablas.

## Suite Robot local aislada

Para ejecutar Robot sin escribir en Supabase, crea y usa la base SQLite local que prepara el fixture:

```powershell
$env:DATABASE_URL = "sqlite:///robot-test.sqlite"
$env:SECRET_KEY = "clave-local-para-pruebas"
$env:ROBOT_ADMIN_USER = "robot-test"
$env:ROBOT_ADMIN_PASSWORD = "robot-test-password"
python -m tests.prepare_robot_db
python -m flask --app app run --host 127.0.0.1 --port 5000
```

En otra terminal:

```powershell
$env:API_BASE_URL = "http://127.0.0.1:5000"
$env:ROBOT_ADMIN_USER = "robot-test"
$env:ROBOT_ADMIN_PASSWORD = "robot-test-password"
python -m robot tests/robot/
```

El fixture rechaza URLs que no sean SQLite con `robot-test` en la ruta. Así `db.create_all()` solo crea tablas en la base aislada de pruebas.

Para ejecutar el workflow de GitHub Actions, configura los secrets `DATABASE_URL`, `ROBOT_ADMIN_USER` y `ROBOT_ADMIN_PASSWORD`. La cuenta de administrador debe existir previamente en esa base. `SECRET_KEY` puede configurarse como secret propio; si no, el workflow usa una clave exclusiva para CI.

## Portal estudiantil y solicitudes

Antes de desplegar esta versión, ejecuta `migrations/20260927_student_application.sql` (si aún no fue ejecutada) y después `migrations/20260930_student_portal.sql` en PostgreSQL/Supabase.

- `POST /auth/registro-estudiante`: crea una cuenta; si ya existe la ficha, cédula y correo deben coincidir para vincularla.
- `POST /auth/login`: acepta usuario administrativo o correo estudiantil; devuelve `rol` (`admin` o `student`).
- `GET /estudiante/perfil` y `GET /estudiante/solicitudes`: requieren token de estudiante.
- `POST /estudiante/solicitudes`: crea un borrador. Solo permite otra solicitud si la última fue rechazada.
- `POST /estudiante/solicitudes/{id}/documentos`: adjunta documentos al borrador de la sesión.
- `POST /estudiante/solicitudes/{id}/enviar`: revisa los documentos obligatorios y envía el expediente.
- `GET /solicitudes` y `PATCH /solicitudes/{id}`: consulta y revisa solicitudes como administrador.

Cada solicitud se conserva en `solicitudes_beca` como historial independiente.