*** Settings ***
Documentation     HU-46: los 5 escenarios con captura y resultado, más las pantallas de HU-45 y HU-48.
...               Corre contra cualquier despliegue (local, CI o el sitio publicado):
...               python -m robot --variable BASE_URL:https://... --variable SENIOR_PASS:... tests/robot-ui/sprint10.robot
...               Cada corrida usa cédulas y correos nuevos, así que se puede repetir.
Library           Browser
Library           OperatingSystem
Library           RequestsLibrary
Library           String
Suite Setup       Preparar Suite
Suite Teardown    Close Browser

*** Variables ***
${BASE_URL}        %{FRONTEND_BASE_URL=http://127.0.0.1:5000}
${SENIOR_USER}     %{ROBOT_ADMIN_USER=robot-senior}
${SENIOR_PASS}     %{ROBOT_ADMIN_PASSWORD=robot-ci-admin-password}
${JUNIOR_USER}     %{ROBOT_JUNIOR_USER=robot-junior-b}
${JUNIOR_PASS}     %{ROBOT_JUNIOR_PASSWORD=robot-ci-junior-password}
${EVIDENCIA}       ${OUTPUT DIR}${/}capturas

*** Keywords ***
Preparar Suite
    ${sufijo}=    Evaluate    str(__import__('random').randint(100000, 999999))
    Set Suite Variable    ${SUFIJO}    ${sufijo}
    # Clave aleatoria para las cuentas de estudiante que crea la suite; se escribe con Fill Secret.
    ${clave}=    Evaluate    __import__('secrets').token_urlsafe(12)
    Set Suite Variable    ${CLAVE_ESTUDIANTE}    ${clave}
    ${hoy}=    Evaluate    __import__('datetime').datetime.now(__import__('zoneinfo').ZoneInfo('America/Bogota')).date().isoformat()
    Set Suite Variable    ${HOY}    ${hoy}
    Create File    ${OUTPUT DIR}${/}certificacion-prueba.pdf    %PDF-1.4\n% Certificacion migratoria de prueba (HU-46)\n
    Create Session    api    ${BASE_URL}/api
    New Browser    chromium    headless=${TRUE}
    New Context    viewport={'width': 1366, 'height': 900}    locale=es-PA
    New Page    ${BASE_URL}/

Captura
    [Arguments]    ${nombre}
    Take Screenshot    filename=${EVIDENCIA}${/}${nombre}    fullPage=False

Abrir Registro
    Go To    ${BASE_URL}/frontend/index.html#registro
    Wait For Elements State    css=#account-form    visible    timeout=20s
    Wait For Elements State    css=#centro-atencion-cuenta option >> nth=1    attached    timeout=20s

Llenar Registro
    [Arguments]    ${cedula}    ${correo}    ${nombre}=Prueba
    Fill Text    css=#cedula-cuenta    ${cedula}
    Fill Text    css=#nombre-cuenta    ${nombre}
    Fill Text    css=#apellido-cuenta    Escenario
    Fill Text    css=#correo-cuenta    ${correo}
    Fill Text    css=#telefono-cuenta    6123-4567
    Select Options By    css=#centro-atencion-cuenta    index    1
    Fill Secret    css=#contrasena-cuenta    $CLAVE_ESTUDIANTE
    Fill Secret    css=#confirmar-cuenta    $CLAVE_ESTUDIANTE

Enviar Registro Y Esperar
    [Arguments]    ${clase}
    Click    css=#account-form button[type="submit"]
    Wait For Elements State    css=#account-message .${clase}    visible    timeout=30s
    ${texto}=    Get Text    css=#account-message .${clase}
    RETURN    ${texto}

Abrir Login
    [Arguments]    ${usuario}
    Go To    ${BASE_URL}/login.html
    Fill Text    css=input[name="usuario"]    ${usuario}

Entrar
    Click    css=#login-button
    Wait For Elements State    css=#view-content    visible    timeout=30s

# Las contraseñas se pasan por nombre ($VARIABLE) para que no queden escritas
# en log.html, que se guarda como evidencia.
Iniciar Sesion Senior
    Abrir Login    ${SENIOR_USER}
    Fill Secret    css=input[name="contrasena"]    $SENIOR_PASS
    Entrar

Iniciar Sesion Junior
    Abrir Login    ${JUNIOR_USER}
    Fill Secret    css=input[name="contrasena"]    $JUNIOR_PASS
    Entrar

Iniciar Sesion Estudiante
    [Arguments]    ${correo}
    Abrir Login    ${correo}
    Fill Secret    css=input[name="contrasena"]    $CLAVE_ESTUDIANTE
    Entrar

Cerrar Sesion
    Click    css=#logout-button
    Wait For Elements State    css=#logout-button    detached    timeout=15s

Ir A
    [Arguments]    ${vista}    ${espera}
    Go To    ${BASE_URL}/frontend/index.html${vista}
    Wait For Elements State    ${espera}    visible    timeout=30s

*** Test Cases ***
Escenario 1 - Registro valido
    [Documentation]    Una cédula panameña válida crea la cuenta y el aviso flotante lo confirma.
    Abrir Registro
    Llenar Registro    8-${SUFIJO[:3]}-${SUFIJO}    hu46-valido-${SUFIJO}@example.test
    ${texto}=    Enviar Registro Y Esperar    mensaje-exito
    Should Contain    ${texto}    Cuenta creada
    Wait For Elements State    css=.aviso-flotante.aviso-exito    visible    timeout=5s
    Captura    01-registro-valido

Escenario 2 - Formato de cedula invalido
    [Documentation]    Una provincia 14 no existe: lo rechaza el navegador y también el servidor.
    Abrir Registro
    Llenar Registro    14-123-4567    hu46-invalido-${SUFIJO}@example.test
    ${texto}=    Enviar Registro Y Esperar    mensaje-error
    Should Contain    ${texto}    Cédula no válida
    Captura    02-cedula-invalida
    ${datos}=    Create Dictionary    cedula=14-123-4567    nombre=Prueba    apellido=Servidor
    ...    correo=hu46-invalido-api-${SUFIJO}@example.test    telefono=61234567    contrasena=no-se-usa-1234    centro_atencion_id=${1}
    ${respuesta}=    POST On Session    api    /auth/registro-estudiante    json=${datos}    expected_status=400
    Should Contain    ${respuesta.json()}[error]    Cédula no válida

Escenario 3 - Prefijo E sin requisitos
    [Documentation]    Con prefijo E y más de 10 años, pero sin certificación migratoria, el registro se rechaza.
    Abrir Registro
    Llenar Registro    E-8-${SUFIJO}    hu46-e-sin-${SUFIJO}@example.test
    Wait For Elements State    css=#anios-residencia-cuenta    visible    timeout=5s
    Fill Text    css=#anios-residencia-cuenta    12
    ${texto}=    Enviar Registro Y Esperar    mensaje-error
    Should Contain    ${texto}    certificación migratoria
    Captura    03-e-sin-certificacion

Escenario 4 - Prefijo E con certificacion y revision del Junior
    [Documentation]    El estudiante E adjunta la certificación (queda pendiente) y el Junior la aprueba (HU-45).
    ${cedula}=    Set Variable    E-9-${SUFIJO}
    ${correo}=    Set Variable    hu46-e-con-${SUFIJO}@example.test
    Abrir Registro
    Llenar Registro    ${cedula}    ${correo}
    Fill Text    css=#anios-residencia-cuenta    12
    Upload File By Selector    css=#certificacion-cuenta    ${OUTPUT DIR}${/}certificacion-prueba.pdf
    ${texto}=    Enviar Registro Y Esperar    mensaje-exito
    Should Contain    ${texto}    pendiente de verificación
    Captura    04a-e-con-certificacion-pendiente
    Iniciar Sesion Junior
    Ir A    \#certificaciones    css=#certificaciones-lista
    ${tarjeta}=    Set Variable    css=[data-certificado]:has-text("${cedula}")
    Wait For Elements State    ${tarjeta}    visible    timeout=20s
    Captura    04b-junior-ve-certificacion-pendiente
    Click    ${tarjeta} >> [data-decision="aprobar"]
    Wait For Elements State    css=#certificaciones-mensaje .mensaje-exito    visible    timeout=20s
    Captura    04c-junior-aprueba-certificacion
    Cerrar Sesion
    Iniciar Sesion Estudiante    ${correo}
    Wait For Elements State    css=.certificado-estudiante:has-text("Aprobada")    visible    timeout=20s
    Captura    04d-estudiante-ve-certificacion-aprobada
    Cerrar Sesion

Escenario 5 - Reasignacion por vacaciones
    [Documentation]    El Senior asigna una solicitud a un Junior; al empezar sus vacaciones pasa a otro Junior.
    ${nombre}=    Set Variable    QA Vacaciones ${SUFIJO}
    Iniciar Sesion Senior
    Ir A    \#administradores    css=#admin-create-form
    Wait For Elements State    css=#admin-office option >> nth=1    attached    timeout=20s
    Fill Text    css=#admin-full-name    ${nombre}
    Fill Text    css=#admin-username    qa-vac-${SUFIJO}
    Fill Text    css=#admin-email    qa-vac-${SUFIJO}@example.test
    Fill Text    css=#admin-password    ClaveTemporal-${SUFIJO}
    Select Options By    css=#admin-role    value    junior
    Select Options By    css=#admin-office    index    1
    Click    css=#admin-create-form button[type="submit"]
    Wait For Elements State    css=#admin-management-message .mensaje-exito    visible    timeout=20s

    Ir A    \#revision-junior    css=#junior-work-list
    ${tarjeta}=    Set Variable    css=[data-work-id] >> nth=0
    Wait For Elements State    ${tarjeta}    visible    timeout=20s
    ${solicitud}=    Get Attribute    ${tarjeta}    data-work-id
    ${opcion}=    Get Attribute    ${tarjeta} >> [data-reviewer-select] option:has-text("${nombre}")    value
    Select Options By    ${tarjeta} >> [data-reviewer-select]    value    ${opcion}
    Click    ${tarjeta} >> [data-reassign-junior]
    Wait For Elements State    css=#junior-work-message .mensaje-exito    visible    timeout=20s
    ${asignada}=    Set Variable    css=[data-work-id="${solicitud}"]
    Get Text    ${asignada}    contains    ${nombre}
    Captura    05a-solicitud-asignada-al-junior

    Ir A    \#administradores    css=#admin-vacation-form
    Wait For Elements State    css=#vacation-reviewer option:has-text("${nombre}")    attached    timeout=20s
    ${revisor}=    Get Attribute    css=#vacation-reviewer option:has-text("${nombre}")    value
    Select Options By    css=#vacation-reviewer    value    ${revisor}
    Fill Text    css=#vacation-start    ${HOY}
    Fill Text    css=#vacation-end    ${HOY}
    Click    css=#admin-vacation-form button[type="submit"]
    Wait For Elements State    css=#admin-availability-message .mensaje-exito    visible    timeout=20s
    Captura    05b-vacaciones-programadas

    Ir A    \#revision-junior    css=#junior-work-list
    Wait For Elements State    ${asignada}    visible    timeout=20s
    ${texto}=    Get Text    ${asignada}
    Should Not Contain    ${texto}    Junior asignado: ${nombre}
    Captura    05c-solicitud-reasignada-por-vacaciones
    Cerrar Sesion

HU-48 - Bloqueo tras 5 intentos fallidos
    [Documentation]    Al quinto intento fallido seguido la cuenta queda bloqueada 15 minutos.
    Go To    ${BASE_URL}/login.html
    FOR    ${intento}    IN RANGE    5
        Fill Text    css=input[name="usuario"]    qa-bloqueo-${SUFIJO}@example.test
        Fill Text    css=input[name="contrasena"]    clave-incorrecta
        Click    css=#login-button
        Wait For Condition    Text    css=#login-message    !=    ${EMPTY}    timeout=20s
        Sleep    0.3s
    END
    Get Text    css=#login-message    contains    bloqueada
    Captura    06-bloqueo-de-sesion
