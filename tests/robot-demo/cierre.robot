*** Settings ***
Documentation     Cierre del Sprint 10: evidencia de cada funcionalidad nueva sobre los datos de demostración.
...               Requiere una base con scripts/usuarios_prueba.py y scripts/demo.py ya ejecutados.
...               Capturas en ${OUTPUT DIR}/capturas (computadora y celular).
Library           Browser
Library           String
Suite Setup       Preparar
Suite Teardown    Close Browser

*** Variables ***
${BASE_URL}         %{FRONTEND_BASE_URL=http://127.0.0.1:5001}
${SENIOR_USER}      %{DEMO_SENIOR_USER=senior_prueba}
${SENIOR_PASS}      %{DEMO_SENIOR_PASSWORD}
${JUNIOR_USER}      %{DEMO_JUNIOR_USER=junior_prueba}
${JUNIOR_PASS}      %{DEMO_JUNIOR_PASSWORD}
${ESTUDIANTE_USER}  %{DEMO_ESTUDIANTE_USER=estudiante.prueba@becas.test}
${ESTUDIANTE_PASS}  %{DEMO_ESTUDIANTE_PASSWORD}
${EVIDENCIA}        ${OUTPUT DIR}${/}capturas

*** Keywords ***
Preparar
    New Browser    chromium    headless=${TRUE}
    Escritorio

Escritorio
    New Context    viewport={'width': 1366, 'height': 900}    locale=es-PA
    New Page    ${BASE_URL}/

Celular
    New Context    viewport={'width': 390, 'height': 844}    locale=es-PA    isMobile=${TRUE}    hasTouch=${TRUE}
    New Page    ${BASE_URL}/

Captura
    [Arguments]    ${nombre}    ${completa}=${FALSE}
    Take Screenshot    filename=${EVIDENCIA}${/}${nombre}    fullPage=${completa}

Abrir Login
    [Arguments]    ${usuario}
    Go To    ${BASE_URL}/login.html
    Fill Text    css=input[name="usuario"]    ${usuario}

Entrar
    Click    css=#login-button
    Wait For Elements State    css=#view-content    visible    timeout=30s

# Las contraseñas se pasan por nombre ($VARIABLE): no quedan en log.html.
Entrar Como Senior
    Abrir Login    ${SENIOR_USER}
    Fill Secret    css=input[name="contrasena"]    $SENIOR_PASS
    Entrar

Entrar Como Junior
    Abrir Login    ${JUNIOR_USER}
    Fill Secret    css=input[name="contrasena"]    $JUNIOR_PASS
    Entrar

Entrar Como Estudiante
    Abrir Login    ${ESTUDIANTE_USER}
    Fill Secret    css=input[name="contrasena"]    $ESTUDIANTE_PASS
    Entrar

Salir
    Click    css=#logout-button
    Wait For Elements State    css=#logout-button    detached    timeout=15s

Ir A
    [Arguments]    ${vista}    ${espera}
    Go To    ${BASE_URL}/frontend/index.html${vista}
    Wait For Elements State    ${espera}    visible    timeout=30s

Esperar Exito
    [Arguments]    ${selector}
    Wait For Elements State    ${selector} .mensaje-exito    visible    timeout=30s

*** Test Cases ***
01 Transparencia publica sin datos personales
    Go To    ${BASE_URL}/frontend/index.html#transparencia
    Wait For Elements State    css=#transparencia-cifras .kpi >> nth=3    visible    timeout=30s
    Get Text    css=#transparencia-cifras    contains    Monto total pagado
    Scroll To Element    css=#transparencia
    Captura    01-transparencia-publica

02 Indicadores del Senior
    Entrar Como Senior
    Ir A    \#indicadores    css=.kpis
    Wait For Elements State    css=.barra-fila >> nth=0    visible    timeout=20s
    Get Text    css=.kpis    contains    Pagos bloqueados
    Captura    02-indicadores    ${TRUE}

03 Politicas y reglas con nueva version
    Ir A    \#politicas    css=#politica-form
    Captura    03a-politicas-vigentes
    Fill Text    css=[data-programa="pase_u"]    30.00
    Fill Text    css=#politica-form textarea[name="motivo"]    Resolución N.° 150 de 2026 (demo): nuevo monto de PASE-U
    Click    css=#politica-form button[type="submit"]
    Esperar Exito    css=#politica-mensaje
    Wait For Elements State    css=.politica-version >> nth=0    visible    timeout=20s
    Get Text    css=.politica-version >> nth=0    contains    B/. 30.00
    Scroll To Element    css=.politica-historial
    Captura    03b-politica-nueva-version-historial

04 Senior asigna y el Junior recibe la notificacion
    Ir A    \#revision-junior    css=#junior-work-list
    ${tarjeta}=    Set Variable    css=[data-work-id]:has-text("Con Solicitud")
    Wait For Elements State    ${tarjeta}    visible    timeout=20s
    ${opcion}=    Get Attribute    ${tarjeta} >> [data-reviewer-select] option:has-text("Junior de Prueba 2")    value
    Select Options By    ${tarjeta} >> [data-reviewer-select]    value    ${opcion}
    Click    ${tarjeta} >> [data-reassign-junior]
    Esperar Exito    css=#junior-work-message
    Captura    04a-senior-asigna-solicitud
    Salir

05 Junior remite y ve su campanita
    Entrar Como Junior
    Click    css=#campana-boton
    Wait For Elements State    css=#campana-panel .campana-item >> nth=0    visible    timeout=20s
    Captura    05a-campanita-junior
    Click    css=#campana-boton
    Ir A    \#solicitudes    css=#admin-applications
    ${tarjeta}=    Set Variable    css=[data-app]:has-text("Kevin")
    Wait For Elements State    ${tarjeta}    visible    timeout=20s
    Select Options By    ${tarjeta} >> .application-state    value    pendiente_aprobacion
    Click    ${tarjeta} >> .save-application
    Wait For Elements State    ${tarjeta} >> .application-feedback .mensaje-exito    visible    timeout=30s
    Captura    05b-junior-remite-al-senior
    Salir

06 Senior aprueba y se crea la beca
    Entrar Como Senior
    Ir A    \#solicitudes    css=#admin-applications
    ${tarjeta}=    Set Variable    css=[data-app]:has-text("Kevin")
    Wait For Elements State    ${tarjeta} >> .application-state    visible    timeout=20s
    Select Options By    ${tarjeta} >> .application-state    value    aprobada
    Fill Text    ${tarjeta} >> .application-notes    Cumple los requisitos de la convocatoria.
    Click    ${tarjeta} >> .save-application
    Wait For Elements State    ${tarjeta} >> .application-feedback .mensaje-exito    visible    timeout=30s
    Captura    06-senior-aprueba

07 Validacion automatica de pagos
    Ir A    \#pagos    css=#payment-scholarships .payment-card >> nth=0
    ${valido}=    Set Variable    css=#payment-scholarships .payment-card:has-text("Omar")
    Click    ${valido} >> .payment-create button
    Esperar Exito    css=#payments-feedback
    Captura    07a-pago-valido-programado
    ${bloqueado}=    Set Variable    css=#payment-scholarships .payment-card:has-text("Massiel")
    Click    ${bloqueado} >> .payment-create button
    Wait For Elements State    css=#payments-feedback .mensaje-error    visible    timeout=30s
    Get Text    css=#payments-feedback    contains    Pago bloqueado
    Captura    07b-pago-bloqueado-cuenta-sin-verificar
    ${monto}=    Set Variable    css=#payment-scholarships .payment-card:has-text("Omar")
    Fill Text    ${monto} >> input[name="monto"]    999.00
    Click    ${monto} >> .payment-create button
    Wait For Elements State    css=#payments-feedback .mensaje-error    visible    timeout=30s
    Get Text    css=#payments-feedback    contains    no coincide
    Scroll To Element    css=#payment-rejected
    Captura    07c-intentos-rechazados
    ${historial}=    Set Variable    css=#payment-history .payment-card:has-text("Omar") >> [data-simulate][data-result="exitoso"]
    Click    ${historial}
    Esperar Exito    css=#payments-feedback

08 Alertas de duplicados
    Ir A    \#duplicados    css=#duplicados-lista
    ${alerta}=    Set Variable    css=[data-alerta] >> nth=0
    Wait For Elements State    ${alerta}    visible    timeout=20s
    Captura    08a-alertas-duplicados
    Fill Text    ${alerta} >> [data-nota]    Verificado por teléfono: son hermanos que viven en la misma casa.
    Click    ${alerta} >> [data-revisar="revisada"]
    Esperar Exito    css=#duplicados-mensaje
    Captura    08b-alerta-revisada

09 Auditoria registra politica pagos y duplicados
    Ir A    \#inicio    css=#audit-filters
    Select Options By    css=#audit-filters select[name="accion"]    value    pago_bloqueado
    Click    css=#audit-filters button[type="submit"]
    Wait For Elements State    css=.audit-action-pago_bloqueado >> nth=0    visible    timeout=20s
    Scroll To Element    css=#audit-filters
    Captura    09-auditoria-pagos-bloqueados
    Salir

10 Estudiante linea de tiempo pagos y notificaciones
    Entrar Como Estudiante
    Wait For Elements State    css=.linea-tiempo    visible    timeout=20s
    Get Text    css=.linea-tiempo    contains    Pagada
    Captura    10a-linea-de-tiempo-estudiante    ${TRUE}
    Click    css=#campana-boton
    Wait For Elements State    css=#campana-panel .campana-item >> nth=0    visible    timeout=20s
    Captura    10b-campanita-estudiante
    Salir

11 Vista en celular
    Celular
    Go To    ${BASE_URL}/frontend/index.html#transparencia
    Wait For Elements State    css=#transparencia-cifras .kpi >> nth=3    visible    timeout=30s
    Scroll To Element    css=#transparencia
    Captura    11a-celular-transparencia
    Entrar Como Estudiante
    Wait For Elements State    css=.linea-tiempo    visible    timeout=20s
    Scroll To Element    css=.linea-tiempo
    Captura    11b-celular-linea-de-tiempo
    Salir
    Entrar Como Senior
    Ir A    \#indicadores    css=.kpis
    Captura    11c-celular-indicadores
    Ir A    \#pagos    css=#payment-scholarships
    Scroll To Element    css=#payment-rejected
    Captura    11d-celular-pagos-rechazados
