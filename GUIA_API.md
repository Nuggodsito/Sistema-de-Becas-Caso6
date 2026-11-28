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
- Los formularios completos de estudiante requieren `provincia` y `centro_atencion_id`; este último identifica la oficina IFARHU que atiende al estudiante. El centro es opcional solo al guardar borradores parciales.

## Autenticación

### `POST /auth/login`

Valida a un administrador por usuario o por correo guardado en `administradores.correo`, y a un estudiante por correo. El frontend envía el identificador en `usuario`.

Petición:

```json
{"usuario":"admin","contrasena":"tu-clave"}
```

Respuesta `200`:

```json
{"token":"<token-firmado>","token_type":"Bearer","expires_in":3600,"rol":"admin","usuario":{"id":1,"usuario":"admin","correo":"admin@example.com","nombre_completo":"Nombre Admin"}}
```

Para una cuenta estudiantil, `rol` es `student` y `usuario` contiene `id`, `nombre`, `apellido` y `correo`. Para administradores, `rol` es `admin_junior` o `admin_senior`, y `usuario` incluye el rol, alcance y centro asignado. La columna de correo administrativo se agrega con `migrations/20261013_student_province_admin_email.sql`; después de aplicarla, completa los correos administrativos para habilitar el inicio de sesión por correo.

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

No requiere token.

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

Lista tipos disponibles. Respuesta `200`: `[ {"id":1,"nombre":"Identificación"} ]`. No requiere token.

### `POST /documentos`

Carga un PDF o imagen (`PNG`, `JPG`, `JPEG`) de hasta 4 MB (configurable con `MAX_UPLOAD_MB`). Usa `multipart/form-data` con los campos `estudiante_id`, `tipo_documento_id` y `archivo` (el archivo binario). El estado inicial es `pendiente`.

Respuesta `201`:

```json
{"id":8,"estudiante_id":12,"tipo_documento_id":1,"tipo_documento":"Identificación","ruta_archivo":"<nombre-generado>.pdf","fecha_carga":"2026-09-26T10:00:00","estado":"pendiente"}
```

Errores: `400` por archivo/campos/formato inválidos o tipo inexistente; `401` sin token; `404` si no existe el estudiante; `413` si excede el límite (4 MB por defecto). La ruta es una referencia interna del servidor y no una URL pública de descarga.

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

Antes de desplegar, aplica una sola vez las migraciones PostgreSQL en este orden:

1. `migrations/20260927_student_application.sql` (si aún no fue ejecutada).
2. `migrations/20260930_student_portal.sql` (si aún no fue ejecutada).
3. `migrations/20261013_application_constraints.sql`.
4. `migrations/20261013_student_province_admin_email.sql`.
5. `migrations/20261019_admin_roles_centros.sql`.
6. `migrations/20261020_senior_assignment.sql`.

La última migración comprueba primero que no existan estudiantes con más de una beca activa ni con más de una solicitud cuyo estado no sea `rechazada`. Si encuentra duplicados, falla con un mensaje explícito y no elimina ni cambia datos; resuelve esos casos manualmente antes de volver a aplicarla. Crea índices únicos parciales sobre `becas(estudiante_id)` y `solicitudes_beca(estudiante_id)`.

- `GET /centros-atencion`: devuelve los centros IFARHU activos para los formularios de registro de cuentas y solicitudes.
- `POST /auth/registro-estudiante`: crea una cuenta; requiere `centro_atencion_id`. Si ya existe la ficha, cédula, correo y centro deben coincidir para vincularla.
- `POST /auth/login`: acepta usuario o correo administrativo registrado, o correo estudiantil; devuelve `rol` (`admin_junior`, `admin_senior` o `student`).
- `GET /administradores` y `POST /administradores`: requieren Admin Senior. El registro requiere usuario, correo, nombre, contraseña de al menos 12 caracteres, rol (`junior`/`senior`), alcance (`centro`/`provincia`) y `centro_atencion_id`.
- `GET /estudiante/perfil`: requiere token de estudiante; devuelve los datos del perfil, incluida la provincia de residencia, y `beca_activa`.
- `GET /estudiante/solicitudes`: devuelve solo las solicitudes del estudiante autenticado, más reciente primero e incluye borradores e historial.
- `POST /estudiante/solicitudes`: valida el formulario completo y crea una solicitud en estado `borrador`; después se pueden adjuntar archivos y enviar explícitamente.
- `POST /estudiante/solicitudes/borradores`: guarda un borrador parcial; `estudiante.programa_solicitado` debe ser un programa válido.
- `PUT /estudiante/solicitudes/{id}`: modifica borradores propios o solicitudes devueltas como `requiere_cambios`. El JSON contiene `estudiante` y booleano `parcial`; `true` permite guardar datos incompletos y `false` exige el formulario completo.
- `POST /estudiante/solicitudes/{id}/documentos` y `DELETE /estudiante/solicitudes/{id}/documentos/{documento_id}`: permiten gestionar archivos en borradores propios o solicitudes devueltas para corrección.
- `POST /estudiante/solicitudes/{id}/enviar`: recibe `{}`; valida los campos y documentos requeridos antes de pasar a `en_revision`.
- `GET /solicitudes`: requiere administrador con centro asignado y devuelve solicitudes solo de su centro o provincia según su alcance.
- `GET /solicitudes/resumen-junior`: requiere Admin Junior y devuelve contadores de revisión propios, disponibilidad y expedientes activos asignados dentro de su centro, ordenados por antigüedad. Incluye solo solicitudes en revisión, devueltas para correcciones o remitidas por ese Junior a un Senior y aún sin resolver, además de sus cinco acciones recientes en solicitudes. No incluye expedientes de otros revisores ni decisiones finales del Senior.
- `PATCH /solicitudes/{id}`: Junior puede mantener `en_revision`, marcar `requiere_cambios` o remitir como `pendiente_aprobacion`. Al remitir, el backend asigna la solicitud al Admin Senior elegible del centro o provincia con menos solicitudes pendientes. Si no hay Senior elegible, responde HTTP `409` con `no hay ningun administrador senior para esta region` y conserva el estado `en_revision`. Solo el Senior asignado puede aprobar o rechazarla; `GET /solicitudes` incluye `senior_asignado_id` y el objeto `senior_asignado`.
- Al aprobar, el Senior crea en la misma transacción una beca activa asociada al tipo seleccionado; así aparece en `GET /pagos/gestion`. La migración `20261027_approved_requests_create_scholarships.sql` agrega la relación y recupera las solicitudes que ya estaban aprobadas. Ejecútala en Supabase antes de desplegar este backend.
- `PATCH /documentos/{id}/estado`: Junior puede marcar documentos como `verificado` solo dentro de su alcance.
- `GET /documentos/{id}/archivo`: permite a los administradores abrir el archivo asociado a una solicitud de su alcance.

La migración de roles incluye un `INSERT ... ON CONFLICT` idempotente para cargar los centros descritos en el catálogo entregado. La migración `20261020_senior_assignment.sql` agrega el campo de asignación del Senior y asigna las solicitudes que ya estén esperando aprobación, si existe un Senior elegible. Los registros anteriores de estudiantes y administradores no se asignan automáticamente: la residencia no basta para inferir qué oficina atiende al estudiante. Asigna los centros reales de las fichas existentes y registra al menos un Admin Senior por centro o provincia antes de remitir solicitudes.

Un estudiante puede tener como máximo una solicitud no rechazada, incluidos los borradores. Una solicitud rechazada permite crear otra. Una beca con estado `activa` bloquea la creación y el envío de solicitudes. Los índices únicos protegen en la base los límites de becas activas y solicitudes no rechazadas ante escrituras concurrentes. Los errores de conflicto se devuelven como HTTP `409` con JSON `{"error":"..."}`.
# Pagos simulados y trazabilidad

Antes de desplegar estos endpoints, ejecutar en Supabase
`migrations/20261024_simulated_payment_traceability.sql`. El banco y el numero de
cuenta usados por el proyecto son datos de demostracion: no se realiza ninguna
transferencia ni se integra un proveedor bancario.

| Metodo | Ruta | Acceso | Funcion |
| --- | --- | --- | --- |
| GET | `/pagos/gestion` | Admin Senior | Becas activas en su alcance, cuentas enmascaradas e historial de pagos. |
| POST | `/pagos` | Admin Senior | Programa un pago pendiente para una beca activa y una cuenta bancaria activa. |
| POST | `/pagos/{id}/simular` | Admin Senior | Cambia un pago pendiente a `pagado_simulado` o `fallido_simulado`; requiere `{"resultado":"exitoso"}` o `{"resultado":"fallido"}`. |
| POST | `/pagos/{id}/cancelar` | Admin Senior | Cancela un pago pendiente. |
| GET | `/estudiante/cuenta-bancaria` | Estudiante | Consulta su cuenta activa, estado de certificación y número enmascarado. |
| POST | `/estudiante/cuenta-bancaria` | Estudiante | Registra/actualiza cuenta y sube certificación bancaria PDF (máx. 4 MB); el banco es texto libre. |
| GET | `/estudiante/cuenta-bancaria/certificacion` | Estudiante | Descarga su certificación PDF. |
| DELETE | `/estudiante/cuenta-bancaria/certificacion` | Estudiante | Elimina el archivo y reinicia su revisión. |
| GET | `/estudiantes/{id}/cuenta-bancaria/certificacion` | Admin Senior | Descarga certificación del estudiante dentro de su alcance. |
| PATCH | `/estudiantes/{id}/cuenta-bancaria/revision` | Admin Senior | Revisa certificación: estado `verificada` o `rechazada`; admite observación. |
| PUT | `/estudiante/cuenta-bancaria` | Estudiante | Compatibilidad heredada para datos de cuenta; los pagos requieren certificación verificada por un Senior. |
| GET | `/estudiante/pagos` | Estudiante | Consulta el historial propio, sin exponer el numero completo de cuenta. |

El endpoint heredado `PATCH /pagos/{id}/estado` ya no permite cambiar estados
manualmente y responde `410`; se debe usar la simulacion o cancelacion para
que quede un evento en `historial_pagos`. Las respuestas muestran solo los
ultimos cuatro caracteres del numero de cuenta.


La migración migrations/20261027_student_bank_certification.sql agrega confirmación de titular único y trazabilidad de revisión. Ejecútala en Supabase antes de desplegar estos endpoints. La programación de pagos retorna 409 hasta que la certificación esté verificada por un Senior.

# Auditoría administrativa

Antes de desplegar, ejecuta `migrations/20261117_admin_audit_log.sql` en
PostgreSQL/Supabase después de las migraciones que crean las tablas de
administradores y centros de atención.

| Método | Ruta | Acceso | Función |
| --- | --- | --- | --- |
| GET | `/auditoria` | Admin Senior con centro asignado | Consulta el historial inmutable de actividad administrativa de su centro. |
| GET | `/auditoria/exportar` | Admin Senior con centro asignado | Descarga en PDF los registros que cumplen los filtros aplicados. |

Filtros opcionales: `administrador_id`, `accion` (`creacion`, `edicion`,
`eliminacion`, `aprobacion`, `rechazo`, `inicio_sesion` o `exportacion`), `desde` y `hasta`
(`AAAA-MM-DD`), y `beneficiario` (coincidencia parcial por nombre o cédula).
La paginación usa `pagina` (por defecto 1) y `limite` (por defecto 50, máximo
100). La respuesta incluye el total, los administradores del mismo centro para
el filtro, y cada evento con actor, fecha, acción, módulo, registro, beneficiario,
valores anteriores/nuevos, IP, navegador y ruta.

Los cambios ORM realizados por administradores y los inicios de sesión exitosos
se registran automáticamente. Los valores de contraseñas, números de cuenta y
rutas de archivos sensibles se excluyen del detalle. El endpoint no ofrece
operaciones de escritura; además, la aplicación rechaza cambios ORM y la
migración instala un trigger de PostgreSQL que impide actualizar o eliminar
eventos, incluso directamente en la base de datos. El acceso a los registros y
al listado de administradores del filtro queda limitado al centro asignado al
Admin Senior autenticado.

La exportación acepta los mismos filtros y genera el conjunto completo de
resultados filtrados (sin limitarse a la página visible), hasta un máximo de
500 registros por PDF. Si se excede el máximo, responde HTTP `413` y solicita
reducir los resultados mediante filtros. El documento incluye el centro, rango
de fechas, responsable y fecha de generación, el detalle de los eventos y el
número de página. Cada exportación completada se añade a la auditoría con la
acción `exportacion`, incluyendo los filtros aplicados y la cantidad de
registros exportados. Los campos sensibles (contraseñas, números de cuenta y
rutas privadas de archivos) también se excluyen del PDF y de la respuesta de
consulta, incluidos los valores almacenados en registros previos.

## Sprint 10

Desde el Sprint 10 el frontend llama a la API en el mismo dominio con el prefijo `/api` (por ejemplo `/api/auth/login`); las rutas sin prefijo siguen funcionando.

### Asignación sin sedes

- `GET /solicitudes` (admin): un Senior ve todas; un Junior ve las que no están en revisión y las que tiene asignadas.
- `GET /solicitudes/en-revision` (Senior): solicitudes en revisión, primero las sin asignar, con `revisores_disponibles` (todos los Juniors que no están de vacaciones).
- `PATCH /solicitudes/<id>/junior` (Senior) `{"junior_id": 5, "motivo": "opcional"}`: asigna o reasigna. `409` si el Junior está de vacaciones.
- `PATCH /solicitudes/<id>` (Senior) `{"estado": "aprobada" | "rechazada"}`: cualquier Senior decide; queda registrado quién.

### HU-45 Certificación migratoria

- `GET /certificaciones-migratorias?estado=pendiente|verificado|rechazado|todas` (admin).
- `PATCH /certificaciones-migratorias/<id>` (Junior) `{"decision": "aprobar" | "rechazar", "motivo": "..."}`. Rechazar exige motivo (5 a 500 caracteres). Queda en la auditoría como `aprobacion` o `rechazo`.
- `GET /estudiante/certificacion-migratoria` (estudiante): estado y motivo de su última certificación.
- `POST /estudiante/certificacion-migratoria` (estudiante, `multipart/form-data`, campo `archivo`): sube una nueva si no tiene una pendiente ni verificada.

### HU-48 Bloqueo por intentos

`POST /auth/login` responde `401` con los intentos que quedan y `429` cuando la cuenta está bloqueada (5 fallos seguidos → 15 minutos). El conteo es por cuenta (usuario, correo o cédula suman al mismo). El bloqueo queda en la auditoría con la acción `bloqueo_sesion`.

### HU-49 Respaldo

`GET /administradores/respaldo` (Senior): descarga `respaldo_AAAAMMDD_HHMMSS.sql` con todos los datos. Queda en la auditoría como `exportacion`.

## Cierre del Sprint 10: políticas, pagos, duplicados y transparencia

- `GET /politica/vigente` (público): reglas vigentes, programas, documentos y periodicidades.
- `GET /politicas` (Senior): historial de versiones con cambios (anterior y nuevo), quién y cuándo.
- `POST /politicas` (Senior) `{"valores": {...}, "motivo": "..."}`: crea la versión siguiente. Queda en la auditoría (`cambio_politica`).
- `POST /pagos` (Senior): valida beca activa, un pago por periodo, monto de la política y cuenta verificada. Si falla responde `422` con `motivos` y guarda un intento rechazado (auditoría `pago_bloqueado`). El periodo se calcula con la fecha y la periodicidad vigente.
- `GET /pagos-rechazados` (Senior); `GET /pagos/gestion` incluye `intentos_rechazados` y el monto de la política de cada beca.
- `GET /alertas-duplicado?estado=pendiente|revisada|descartada|todas`, `POST /alertas-duplicado/analizar` y `PATCH /alertas-duplicado/<id>` `{"estado": "revisada" | "descartada", "nota": "..."}` (Senior; auditoría `revision_duplicado`).
- `GET /estudiante/solicitudes`: cada solicitud trae `linea_tiempo` (pasos y eventos con fecha, responsable y motivo). `GET /solicitudes/<id>/linea-tiempo` (admin).
- `GET /notificaciones` y `POST /notificaciones/leidas` `{"ids": [..]}` (cualquier usuario con sesión).
- `GET /transparencia` (público): cifras generales sin datos personales.
- `GET /indicadores` (Senior): solicitudes por estado, tiempos promedio, carga por Junior, pagos y bloqueos, duplicados.
