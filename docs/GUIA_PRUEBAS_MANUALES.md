# Guía de pruebas manuales — Sistema de Becas

Recorre **todas** las funciones del sistema publicado. Cada prueba tiene un código
(por ejemplo `L-03`): al terminar, anota cuáles fallaron y qué pasó.

- **Sitio:** https://becas-frontend-xi.vercel.app
- **Contraseñas:** en `usuarios-prueba.txt` (carpeta `Becas`). Aquí solo se nombran los usuarios.
- **Tiempo estimado:** 2 a 3 horas en total; se puede hacer por secciones.

## 0. Preparación

- [ ] **0-1** Reinicia la demo para empezar con datos limpios. En PowerShell, desde `Sistema-de-Becas---Backend`:
  `.venv\Scripts\python.exe scripts\demo.py --usuarios ..\usuarios-prueba.txt`
  (cambia la contraseña de los estudiantes ficticios; la nueva queda en `usuarios-prueba.txt`).
- [ ] **0-2** Ten a mano estos archivos:
  - un **PDF pequeño** (menos de 1 MB),
  - un **archivo grande** (PDF o JPG de más de 4 MB),
  - un **PDF falso**: crea un archivo de texto, escribe cualquier cosa y cámbiale el nombre a `falso.pdf`,
  - una **imagen JPG o PNG** pequeña.
- [ ] **0-3** Para probar dos roles a la vez, usa una ventana normal y otra de incógnito.

**Orden sugerido** (algunas pruebas dependen de otras): secciones 1, 2, 3 y E-01 a E-20 →
J-01 a J-14 → S-01 a S-32 → J-15, J-16, J-30 a J-32 y E-30 a E-32 → S-40 a S-78 → J-40 → secciones 7 y 8.

**Personajes de la demo que usarás** (todos ficticios):

| Quién | Para qué sirve |
|---|---|
| `estudiante.prueba@becas.test` | Beca aprobada y pagada: línea de tiempo completa |
| `estudiante2.prueba@becas.test` | Solicitud enviada sin asignar |
| `estudiante3.prueba@becas.test` | Prefijo E con certificación migratoria pendiente |
| Kevin Batista (`kevin.batista6@demo.becas.pa`) | Solicitud del Junior lista para enviar al Senior |
| Omar Murillo (`omar.murillo24@demo.becas.pa`) | Beca aprobada, cuenta verificada, sin pagos |
| Massiel Navarro (`massiel.navarro25@demo.becas.pa`) | Beca aprobada, cuenta **sin** verificar |
| Luis Pérez y Ana Sánchez | Comparten teléfono (duplicado) |
| Jorge Caballero y Omar Murillo | Comparten cuenta bancaria (duplicado) |

---

## 1. Portal público (sin iniciar sesión)

- [ ] **P-01** Abre el sitio. *Esperado:* portal público con "Tu futuro empieza con una oportunidad".
- [ ] **P-02** Menú "Noticias e información". *Esperado:* baja a la sección de noticias.
- [ ] **P-03** Menú "Transparencia". *Esperado:* baja a "El programa en cifras" con 4 cifras (solicitudes, becas, pagos, monto en B/.) y una nota con la política vigente. **Ningún nombre, cédula ni correo.**
- [ ] **P-04** Botón "Iniciar sesión". *Esperado:* abre la página de inicio de sesión.
- [ ] **P-05** Botón "Crear cuenta" / "Registrarme como estudiante". *Esperado:* formulario de registro.
- [ ] **P-06** Abre el sitio en el celular (o achica la ventana). *Esperado:* todo se lee sin moverse de lado.

## 2. Crear cuenta de estudiante

Usa datos inventados. Cada prueba que crea una cuenta necesita una cédula y un correo nuevos.

- [ ] **R-01** Registro válido: cédula `8-901-2345`, nombre y apellido, correo nuevo, teléfono `6123-4567`, un centro, contraseña de 8+ caracteres repetida igual. *Esperado:* aviso verde "Cuenta creada… Ya puedes iniciar sesión" (arriba y en la esquina).
- [ ] **R-02** Cédula con formato inválido: `14-123-4567`. *Esperado:* "Cédula no válida…" con ejemplos.
- [ ] **R-03** Otros formatos válidos (una cuenta por cada uno, con correos distintos): `8AV-123-456`, `2PI-12-345`, `PE-12-345`, `N-12-3456`. *Esperado:* se crean.
- [ ] **R-04** Cédula repetida (la de R-01) con otro correo. *Esperado:* mensaje de que la cédula o el correo ya existen.
- [ ] **R-05** Correo repetido (el de R-01) con otra cédula. *Esperado:* mismo mensaje.
- [ ] **R-06** Nombre con números (`Ana2`). *Esperado:* "solo pueden contener letras…".
- [ ] **R-07** Teléfono de 7 dígitos. *Esperado:* "El teléfono debe tener exactamente 8 dígitos".
- [ ] **R-08** Contraseñas distintas. *Esperado:* "Las contraseñas no coinciden".
- [ ] **R-09** Contraseña de menos de 8 caracteres. *Esperado:* el sistema no la acepta.
- [ ] **R-10** Al escribir el centro: el menú dice "Seleccione su centro IFARHU" y esa opción **no** se puede elegir.
- [ ] **R-11** Prefijo E (`E-8-345678`). *Esperado:* aparecen "años de residencia" y el campo de la certificación migratoria; el texto dice "al menos 11 años".
- [ ] **R-12** E con 5 años. *Esperado:* error "al menos 11 años de residencia".
- [ ] **R-13** E con 12 años y **sin** certificación. *Esperado:* "Adjunte la certificación migratoria…".
- [ ] **R-14** E con 12 años y el PDF pequeño. *Esperado:* cuenta creada, "la certificación migratoria quedó pendiente de verificación".
- [ ] **R-15** E con certificación de más de 4 MB. *Esperado:* error del límite de 4 MB.
- [ ] **R-16** E con `falso.pdf`. *Esperado:* "El contenido del archivo no coincide con su extensión".
- [ ] **R-17** Registro con el teléfono `6555-0101` (el de Luis y Ana). *Esperado:* se crea; luego un Senior verá esa alerta de duplicado con 3 estudiantes (ver S-40).
- [ ] **R-18** Mientras se envía, el botón dice **"Enviando…"** y no se puede volver a pulsar.

## 3. Inicio de sesión y seguridad

- [ ] **L-01** Entra con `senior_prueba` (usuario). *Esperado:* panel administrativo.
- [ ] **L-02** Sal y entra con el **correo** del Senior (`senior.prueba@becas.test`). *Esperado:* también entra.
- [ ] **L-03** Estudiante con correo (`estudiante.prueba@becas.test`). *Esperado:* portal estudiantil.
- [ ] **L-04** Estudiante con su **cédula** (`8-888-8888`). *Esperado:* también entra.
- [ ] **L-05** Contraseña incorrecta. *Esperado:* "Credenciales inválidas. Te quedan 4 intentos antes de un bloqueo de 15 minutos."
- [ ] **L-06** Sigue fallando con la misma cuenta. *Esperado:* el contador baja 3, 2, 1; al **quinto** fallo: "la cuenta está bloqueada… 15 minutos".
- [ ] **L-07** Con la cuenta bloqueada, pon la contraseña **correcta**. *Esperado:* sigue bloqueada.
- [ ] **L-08** El bloqueo es por cuenta: falla 2 veces con el usuario y 3 con el correo de la misma cuenta. *Esperado:* se bloquea igual.
- [ ] **L-09** Otra cuenta no se ve afectada por el bloqueo de L-06.
- [ ] **L-10** Un inicio correcto reinicia el contador: falla 2 veces, entra bien, sal y falla 1 vez. *Esperado:* "Te quedan 4 intentos".
- [ ] **L-11** Usuario que no existe, 5 veces. *Esperado:* mismos mensajes (no revela si la cuenta existe).
- [ ] **L-12** "¿Olvidó su contraseña?". *Esperado hoy:* **no hace nada** (no está programado).
- [ ] **L-13** "Recordar contraseña". *Esperado hoy:* **no hace nada** (no está programado).
- [ ] **L-14** "Cerrar sesión". *Esperado:* vuelve al portal público; con el botón "Atrás" no se ven datos privados.
- [ ] **L-15** Para quitar los bloqueos de tus pruebas: `.venv\Scripts\python.exe scripts\desbloquear_login.py`.

## 4. Estudiante

Entra con `estudiante.prueba@becas.test`.

- [ ] **E-01** Inicio: la tarjeta de la beca muestra la **línea de tiempo** Enviada → Revisión Junior → Revisión Senior → Aprobada → Pagada, con fecha y responsable en cada paso.
- [ ] **E-02** "Ver historial completo": todos los eventos, con fecha, responsable y versión de la política.
- [ ] **E-03** Debajo, "Historial de pagos": tabla con periodo, monto en B/., fecha, estado y referencia; arriba el total recibido.
- [ ] **E-04** Campanita: número rojo con los avisos sin leer; al abrir se ven ("¡Tu beca fue aprobada!", "Recibiste un pago"). Clic en uno → te lleva a la pantalla y baja el contador. "Marcar todas como leídas" → contador en 0.
- [ ] **E-05** "Mi perfil": datos personales y la sección de cuenta bancaria con el historial de pagos.
- [ ] **E-06** "Solicitar beca" con una beca activa. *Esperado:* no deja solicitar otra.

Entra con una **cuenta nueva** (la de R-01) para el flujo completo de solicitud:

- [ ] **E-10** "Solicitar beca" → elige un programa (p. ej. "Asistencia socioeconómica"). *Esperado:* aparece el formulario con las secciones que corresponden.
- [ ] **E-11** Todos los menús desplegables empiezan con "Seleccione…" que **no** se puede elegir.
- [ ] **E-12** Cédula del formulario en formato E (`E-8-345678`) con "Cédula" como tipo de identificación. *Esperado:* la acepta.
- [ ] **E-13** "Guardar borrador" a medio llenar; sal y vuelve. *Esperado:* los datos siguen ahí.
- [ ] **E-14** Adjunta el archivo de más de 4 MB. *Esperado:* error del límite.
- [ ] **E-15** Adjunta `falso.pdf`. *Esperado:* error de contenido.
- [ ] **E-16** Envía sin todos los documentos. *Esperado:* lista de los documentos que faltan.
- [ ] **E-17** Envía completo. *Esperado:* aviso de éxito; en Inicio la solicitud "En revisión" con el paso Junior "Esperando que un Senior la asigne a un Junior"; campanita "Recibimos tu solicitud".
- [ ] **E-18** Intenta solicitar otra beca. *Esperado:* no se puede mientras haya una activa.
- [ ] **E-19** "Cuenta bancaria": registra banco, tipo, número y titular, marca "único titular" y sube el PDF de certificación. *Esperado:* queda "pendiente de revisión".
- [ ] **E-20** Sube una certificación bancaria que no sea PDF (JPG). *Esperado:* error, solo PDF.

Entra con `estudiante3.prueba@becas.test`:

- [ ] **E-30** En Inicio, tarjeta "Certificación migratoria: Pendiente de revisión".
- [ ] **E-31** Tras J-30 (rechazo), vuelve: *Esperado:* "Rechazada" con el motivo, y el formulario para subir una nueva.
- [ ] **E-32** Sube la nueva. *Esperado:* vuelve a "Pendiente"; si subes otra, "ya tienes una pendiente".

## 5. Admin Senior

Entra con `senior_prueba`.

**Asignación y decisiones**

- [ ] **S-01** "Asignar solicitudes": las **sin asignar aparecen primero** (incluida la de "Estudiante Con Solicitud" y la de E-17).
- [ ] **S-02** Asigna la de "Estudiante Con Solicitud" a "Junior de Prueba 2" (otra sede). *Esperado:* "Solicitud asignada a…"; el Junior recibe un aviso (J-01).
- [ ] **S-03** El menú de Juniors no muestra a quien esté de vacaciones (ver S-62).
- [ ] **S-04** Reasigna una solicitud ya asignada a otro Junior, con motivo. *Esperado:* "Solicitud reasignada a…".
- [ ] **S-05** "Solicitudes": ves las de todas las sedes; las que el Junior envió dicen "cualquier administrador Senior puede aprobarla o rechazarla".
- [ ] **S-06** Aprueba la de Kevin (después de J-14) con una observación. *Esperado:* "Beca aprobada"; aparece en "Pagos simulados".
- [ ] **S-07** Rechaza otra pendiente con motivo. *Esperado:* el estudiante ve "Rechazada" con el motivo en su línea de tiempo.
- [ ] **S-08** Entra con `senior_prueba2` y confirma que también puede decidir.

**Pagos y validación automática**

- [ ] **S-20** "Pagos simulados": la nota dice la política vigente, la periodicidad y el periodo actual; cada beca tiene el monto de la política ya escrito.
- [ ] **S-21** Programa el pago de **Omar** sin cambiar nada. *Esperado:* "Pago programado para el periodo AAAA-MM".
- [ ] **S-22** Vuelve a programar a Omar con la misma fecha. *Esperado:* **bloqueado**: "Ya existe un pago… para el periodo…".
- [ ] **S-23** Programa a Omar con monto 999. *Esperado:* bloqueado: "no coincide con el de la política vigente".
- [ ] **S-24** Programa el de **Massiel**. *Esperado:* bloqueado: "cuenta bancaria… no está verificada".
- [ ] **S-25** Programa a Kevin (sin cuenta bancaria). *Esperado:* bloqueado por cuenta.
- [ ] **S-26** "Intentos de pago rechazados": aparecen todos los anteriores con fecha, monto, periodo y motivo.
- [ ] **S-27** En "Registro de pagos", "Simular pago exitoso" en el de Omar. *Esperado:* estado pagado con referencia SIM-…; Omar recibe aviso y su línea de tiempo marca "Pagada".
- [ ] **S-28** Programa a Omar con fecha del **mes siguiente** y luego "Simular fallo". *Esperado:* estado fallido.
- [ ] **S-29** Programa otro mes y "Cancelar". *Esperado:* estado cancelado.
- [ ] **S-30** En la tarjeta de **Massiel**, "Verificar titularidad única". Luego programa su pago. *Esperado:* ya **no** se bloquea por la cuenta.
- [ ] **S-31** (Opcional: reinicia la demo antes.) En la tarjeta de Massiel, "Rechazar certificación" con un motivo. *Esperado:* Massiel ve la observación en "Cuenta bancaria". La revisión de certificaciones bancarias solo aparece en estudiantes con beca activa.
- [ ] **S-32** "Descargar certificación PDF". *Esperado:* se descarga.

**Políticas y reglas**

- [ ] **S-40** "Alertas de duplicados" → "Pendientes": "Mismo teléfono" (Luis y Ana, y la cuenta de R-17 si la hiciste) y "Misma cuenta bancaria" (Jorge y Omar).
- [ ] **S-41** "Marcar como revisada" sin nota. *Esperado:* pide la nota. Con nota → pasa a "Revisadas" con tu nombre y la fecha.
- [ ] **S-42** "Descartar" otra con nota → pasa a "Descartadas".
- [ ] **S-43** "Analizar ahora". *Esperado:* "no hay coincidencias nuevas" (o las nuevas que crearas).
- [ ] **S-50** "Políticas y reglas": se ve la versión vigente, quién y cuándo; reglas generales, monto de los 18 programas y documentos por programa.
- [ ] **S-51** Guardar sin motivo. *Esperado:* pide el motivo.
- [ ] **S-52** Guardar sin cambiar nada (con motivo). *Esperado:* "No hay cambios".
- [ ] **S-53** Límite de archivo 5 MB. *Esperado:* error "entre 1 y 4 MB".
- [ ] **S-54** Cambia el monto de PASE-U con motivo. *Esperado:* nace una versión nueva; en el historial, "Antes" y "Ahora".
- [ ] **S-55** Límite de archivo **1 MB** → como estudiante sube un PDF de 2 MB. *Esperado:* rechazo con "1 MB" (los textos de la pantalla también dicen 1 MB).
- [ ] **S-56** Años de residencia **5** → registra una cuenta E con 6 años. *Esperado:* ya no se queja de los años.
- [ ] **S-57** Periodicidad **Trimestral** → "Pagos simulados" dice "periodo actual AAAA-T#".
- [ ] **S-58** En un programa, marca "Comprobante de matrícula" → al solicitar ese programa, el estudiante debe subirlo.
- [ ] **S-59** Al terminar, vuelve a dejar los valores originales (o reinicia la demo, paso 0-1).

**Administradores, vacaciones y respaldo**

- [ ] **S-60** "Administradores" → crea un Junior nuevo (contraseña de 12+). *Esperado:* "Administrador creado correctamente"; aparece en la lista.
- [ ] **S-61** Crea otro con un usuario repetido. *Esperado:* error de usuario o correo existente.
- [ ] **S-62** Programa **vacaciones de hoy** para "Junior de Prueba 3". *Esperado:* sus solicitudes en revisión pasan solas a otro Junior; deja de aparecer en los menús de asignación.
- [ ] **S-63** "Cancelar vacaciones". *Esperado:* vuelve a estar disponible.
- [ ] **S-64** "Inactivar cuenta" del Junior de S-60 → intenta entrar con él. *Esperado:* "Cuenta administrativa inactiva". Luego "Activar cuenta" y entra.
- [ ] **S-65** "Descargar respaldo". *Esperado:* se descarga `respaldo_AAAAMMDD_HHMMSS.sql`.

**Indicadores, auditoría y estudiantes**

- [ ] **S-70** "Indicadores": cifras arriba y 4 gráficos de barras. Al pasar el mouse sobre una barra se ve su valor; "Ver como tabla" muestra los números.
- [ ] **S-71** Después de las pruebas de pagos, el contador "Pagos bloqueados" aumentó.
- [ ] **S-72** "Resumen" → auditoría: filtra por acción (Inicio de sesión, Cambio de política, Pago bloqueado, Revisión de duplicado, Bloqueo de sesión, Aprobación, Rechazo, Exportación). *Esperado:* aparecen tus acciones.
- [ ] **S-73** Filtra por fechas y por beneficiario (nombre o cédula).
- [ ] **S-74** "Exportar PDF". *Esperado:* se descarga el reporte con la fecha de generación.
- [ ] **S-75** "Estudiantes": lista de todos los estudiantes, de todas las sedes.
- [ ] **S-76** "Registrar estudiante": crea una ficha con documentos. *Esperado:* aparece en la lista.
- [ ] **S-77** Edita esa ficha. *Esperado:* se guardan los cambios.
- [ ] **S-78** "Certificaciones": el Senior las ve, pero **sin** botones para aprobar o rechazar.

## 6. Admin Junior

Entra con `junior_prueba`.

- [ ] **J-01** Campanita con "Te asignaron una solicitud". (Con `junior_prueba2`, tras S-02, también.)
- [ ] **J-02** "Resumen": cuántas en revisión, devueltas y enviadas al Senior; tabla con fechas legibles.
- [ ] **J-03** El menú **no** tiene Indicadores, Políticas, Duplicados, Asignar, Pagos ni Administradores. Si escribes `#politicas` en la dirección, te devuelve al Resumen.
- [ ] **J-10** "Solicitudes": solo ves las asignadas a ti (y las de otros estados).
- [ ] **J-11** Abre un documento ("Identificación…"). *Esperado:* se abre en otra pestaña.
- [ ] **J-12** "Marcar verificado" en un documento. *Esperado:* cambia a "Verificado".
- [ ] **J-13** "Enviar al Admin Senior" con documentos **sin** verificar. *Esperado:* error que lista cuáles faltan verificar.
- [ ] **J-14** En la de **Kevin** (todo verificado): "Enviar al Admin Senior". *Esperado:* "enviada a los administradores Senior"; los Seniors reciben aviso.
- [ ] **J-15** En otra: "Devolver al estudiante" con observación. *Esperado:* el estudiante ve "Devuelta" con el motivo y "Corregir solicitud".
- [ ] **J-16** El estudiante corrige y reenvía. *Esperado:* vuelve al **mismo** Junior, que recibe "Solicitud corregida".
- [ ] **J-30** "Certificaciones" → la de "Estudiante Extranjero": "Rechazar" sin motivo. *Esperado:* pide el motivo. Con motivo → rechazada; el estudiante recibe aviso (E-31).
- [ ] **J-31** Aprueba otra (por ejemplo la de R-14). *Esperado:* "Certificación aprobada"; queda en la auditoría como "Aprobación".
- [ ] **J-32** "Ver certificación" abre el archivo.
- [ ] **J-40** Con S-62 activo (vacaciones), entra con `junior_prueba3`. *Esperado:* aviso "Tu acceso está limitado por vacaciones"; puede ver, pero al guardar una revisión da error.

## 7. Revisión general

- [ ] **X-01** Cada mensaje de éxito o error aparece también como **aviso flotante** en la esquina (arriba en celular) y se puede cerrar con la ×.
- [ ] **X-02** Si el formulario es largo, al enviarlo la pantalla baja o sube hasta el mensaje.
- [ ] **X-03** Los botones muestran "Enviando…" o "Procesando…" mientras esperan.
- [ ] **X-04** Ninguna pantalla rota, en blanco o con textos de prueba ("lorem", "test", "TODO").
- [ ] **X-05** Fechas en formato "28 nov 2026, 2:15 p. m." y montos en "B/.".
- [ ] **X-06** En el celular: línea de tiempo vertical, tablas de pagos como tarjetas, campanita usable, menús completos.
- [ ] **X-07** Tiempos: cada pantalla carga en 1 a 2 segundos como máximo (la primera de la mañana puede tardar un poco más).
- [ ] **X-08** Un estudiante que escribe `#politicas` o `#pagos` en la dirección vuelve a su portal.

## 8. Al terminar

- [ ] **Z-01** Reinicia la demo (paso 0-1) para dejarla lista para la presentación.
- [ ] **Z-02** Si bloqueaste cuentas: `.venv\Scripts\python.exe scripts\desbloquear_login.py`.

## Cómo reportar

Para cada prueba que falle, escribe:

```
CÓDIGO: L-06
Qué hice: puse mal la contraseña 5 veces con senior_prueba
Qué esperaba: mensaje de bloqueo
Qué pasó: seguía diciendo "Te quedan 0 intentos"
(Captura de pantalla si puedes)
```
