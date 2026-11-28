*** Settings ***
Library    RequestsLibrary
Library    Collections
Library    String
Suite Setup    Create Session    api    ${BASE_URL}
Suite Teardown    Delete All Sessions

*** Variables ***
${BASE_URL}    %{API_BASE_URL=http://127.0.0.1:5000}
${SENIOR_USER}    %{ROBOT_ADMIN_USER=robot-senior}
${SENIOR_PASSWORD}    %{ROBOT_ADMIN_PASSWORD=robot-ci-admin-password}
${JUNIOR_USER}    robot-junior-a
${JUNIOR_PASSWORD}    robot-ci-junior-password
${STUDENT_USER}    %{ROBOT_STUDENT_USER=robot-student-3@example.test}
${STUDENT_PASSWORD}    %{ROBOT_STUDENT_PASSWORD=robot-ci-student-password}

*** Keywords ***
Login As
    [Arguments]    ${user}    ${password}
    ${payload}=    Create Dictionary    usuario=${user}    contrasena=${password}
    ${response}=    POST On Session    api    /auth/login    json=${payload}    expected_status=200
    RETURN    ${response.json()}[token]

Bearer Headers
    [Arguments]    ${token}
    ${headers}=    Create Dictionary    Authorization=Bearer ${token}
    RETURN    ${headers}

Find Row By Key
    [Arguments]    ${rows}    ${key}    ${value}
    ${parts}=    Split String    ${key}    .
    FOR    ${row}    IN    @{rows}
        ${actual}=    Get From Dictionary    ${row}    ${parts}[0]
        IF    len($parts) > 1
            ${actual}=    Get From Dictionary    ${actual}    ${parts}[1]
        END
        IF    $actual == $value
            RETURN    ${row}
        END
    END
    Fail    No row found with ${key}=${value}

Bogota Date
    ${today}=    Evaluate    __import__('datetime').datetime.now(__import__('zoneinfo').ZoneInfo('America/Bogota')).date().isoformat()
    RETURN    ${today}

*** Test Cases ***
Health and authentication are available
    ${health}=    GET On Session    api    /health    expected_status=200
    Should Be Equal    ${health.json()}[status]    ok
    ${token}=    Login As    ${SENIOR_USER}    ${SENIOR_PASSWORD}
    Should Not Be Empty    ${token}
    ${bad}=    Create Dictionary    usuario=missing-user    contrasena=wrong-password
    POST On Session    api    /auth/login    json=${bad}    expected_status=401

Junior cannot access senior-only administration or payment management
    ${token}=    Login As    ${JUNIOR_USER}    ${JUNIOR_PASSWORD}
    ${headers}=    Bearer Headers    ${token}
    GET On Session    api    /administradores    headers=${headers}    expected_status=403
    GET On Session    api    /pagos/gestion    headers=${headers}    expected_status=403

Senior can manually reassign an application to an eligible Junior
    ${token}=    Login As    ${SENIOR_USER}    ${SENIOR_PASSWORD}
    ${headers}=    Bearer Headers    ${token}
    ${response}=    GET On Session    api    /solicitudes/en-revision    headers=${headers}    expected_status=200
    ${application}=    Find Row By Key    ${response.json()}    convocatoria    robot-manual-reassignment
    ${application_id}=    Get From Dictionary    ${application}    id
    ${admins}=    GET On Session    api    /administradores    headers=${headers}    expected_status=200
    ${junior}=    Find Row By Key    ${admins.json()}    usuario    robot-junior-b
    ${junior_id}=    Get From Dictionary    ${junior}    id
    ${payload}=    Create Dictionary    junior_id=${junior_id}    motivo=Prueba automatizada CI
    ${updated}=    PATCH On Session    api    /solicitudes/${application_id}/junior    json=${payload}    headers=${headers}    expected_status=200
    Should Be Equal As Integers    ${updated.json()}[solicitud][junior_asignado_id]    ${junior_id}

Vacation start automatically removes Junior from assignment eligibility
    ${token}=    Login As    ${SENIOR_USER}    ${SENIOR_PASSWORD}
    ${headers}=    Bearer Headers    ${token}
    ${admins}=    GET On Session    api    /administradores    headers=${headers}    expected_status=200
    ${junior}=    Find Row By Key    ${admins.json()}    usuario    robot-junior-a
    ${junior_id}=    Get From Dictionary    ${junior}    id
    ${today}=    Bogota Date
    ${vacation}=    Create Dictionary    fecha_inicio=${today}    fecha_fin=${today}    motivo=Prueba Robot CI
    POST On Session    api    /administradores/${junior_id}/vacaciones    json=${vacation}    headers=${headers}    expected_status=201
    ${work}=    GET On Session    api    /solicitudes/en-revision    headers=${headers}    expected_status=200
    ${application}=    Find Row By Key    ${work.json()}    convocatoria    robot-vacation
    Should Not Be Equal As Integers    ${application}[junior_asignado_id]    ${junior_id}
    ${reviewers}=    Get From Dictionary    ${application}    revisores_disponibles
    FOR    ${reviewer}    IN    @{reviewers}
        Should Not Be Equal As Integers    ${reviewer}[id]    ${junior_id}
    END

Student bank details are masked and payments are auditable simulations
    ${student_token}=    Login As    ${STUDENT_USER}    ${STUDENT_PASSWORD}
    ${student_headers}=    Bearer Headers    ${student_token}
    ${account}=    Create Dictionary    banco=Banco Robot    tipo_cuenta=ahorro    numero_cuenta=123456789012    titular=Robot Student    titular_unico_confirmado=true
    ${certificate_content}=    Set Variable    %PDF-1.4 Robot CI bank certificate
    ${certificate}=    Create List    certificacion.pdf    ${certificate_content}    application/pdf
    ${files}=    Create Dictionary    certificacion=${certificate}
    POST On Session    api    /estudiante/cuenta-bancaria    data=${account}    files=${files}    headers=${student_headers}    expected_status=201
    ${masked}=    GET On Session    api    /estudiante/cuenta-bancaria    headers=${student_headers}    expected_status=200
    Should Not Contain    ${masked.json()}    numero_cuenta
    Should Contain    ${masked.json()}[numero_mascara]    ****

    ${senior_token}=    Login As    ${SENIOR_USER}    ${SENIOR_PASSWORD}
    ${senior_headers}=    Bearer Headers    ${senior_token}
    ${management}=    GET On Session    api    /pagos/gestion    headers=${senior_headers}    expected_status=200
    ${scholarship}=    Find Row By Key    ${management.json()}[becas_activas]    estudiante.cedula    8-999-1003
    ${student_id}=    Get From Dictionary    ${scholarship}[estudiante]    id
    ${review}=    Create Dictionary    estado=verificada    observacion=Certificacion valida para Robot CI
    ${verified}=    PATCH On Session    api    /estudiantes/${student_id}/cuenta-bancaria/revision    json=${review}    headers=${senior_headers}    expected_status=200
    Should Be Equal    ${verified.json()}[certificacion_estado]    verificada
    ${scholarship_id}=    Get From Dictionary    ${scholarship}[beca]    id
    ${today}=    Bogota Date
    ${payment_payload}=    Create Dictionary    beca_id=${scholarship_id}    monto=125.50    fecha_pago=${today}    periodo=Robot CI
    ${created}=    POST On Session    api    /pagos    json=${payment_payload}    headers=${senior_headers}    expected_status=201
    ${payment_id}=    Get From Dictionary    ${created.json()}    id
    ${simulate}=    Create Dictionary    resultado=exitoso
    ${paid}=    POST On Session    api    /pagos/${payment_id}/simular    json=${simulate}    headers=${senior_headers}    expected_status=200
    Should Be Equal    ${paid.json()}[estado]    pagado_simulado
    Should Contain    ${paid.json()}[referencia_simulacion]    SIM-
    ${student_history}=    GET On Session    api    /estudiante/pagos    headers=${student_headers}    expected_status=200
    Should Be Equal    ${student_history.json()}[0][estado]    pagado_simulado
    Should Be Equal    ${student_history.json()}[0][historial][0][estado_nuevo]    pagado_simulado

    # Sprint 10: un solo pago por beca y periodo; el segundo va al mes siguiente.
    ${next_month}=    Evaluate    (__import__('datetime').date.fromisoformat('${today}').replace(day=1) + __import__('datetime').timedelta(days=32)).isoformat()
    ${next_payload}=    Create Dictionary    beca_id=${scholarship_id}    monto=125.50    fecha_pago=${next_month}
    ${repeated}=    POST On Session    api    /pagos    json=${payment_payload}    headers=${senior_headers}    expected_status=422
    Should Contain    ${repeated.json()}[error]    periodo
    ${cancelled_payment}=    POST On Session    api    /pagos    json=${next_payload}    headers=${senior_headers}    expected_status=201
    ${cancelled_id}=    Get From Dictionary    ${cancelled_payment.json()}    id
    ${cancelled}=    POST On Session    api    /pagos/${cancelled_id}/cancelar    headers=${senior_headers}    expected_status=200
    Should Be Equal    ${cancelled.json()}[estado]    cancelado

# --- Sprint 10 -------------------------------------------------------------

Any Senior assigns an unassigned application to a Junior from any office
    [Documentation]    La revisión no depende de la sede: Senior, Junior y estudiante están en tres oficinas distintas.
    ${token}=    Login As    robot-senior-b    ${SENIOR_PASSWORD}
    ${headers}=    Bearer Headers    ${token}
    ${work}=    GET On Session    api    /solicitudes/en-revision    headers=${headers}    expected_status=200
    ${application}=    Find Row By Key    ${work.json()}    convocatoria    robot-sin-asignar
    Should Be Equal    ${application}[junior_asignado]    ${None}
    ${junior}=    Find Row By Key    ${application}[revisores_disponibles]    usuario    robot-junior-d
    ${payload}=    Create Dictionary    junior_id=${junior}[id]
    ${assigned}=    PATCH On Session    api    /solicitudes/${application}[id]/junior    json=${payload}    headers=${headers}    expected_status=200
    Should Contain    ${assigned.json()}[mensaje]    asignada
    ${junior_token}=    Login As    robot-junior-d    robot-ci-junior-password
    ${junior_headers}=    Bearer Headers    ${junior_token}
    ${summary}=    GET On Session    api    /solicitudes/resumen-junior    headers=${junior_headers}    expected_status=200
    Find Row By Key    ${summary.json()}[solicitudes]    convocatoria    robot-sin-asignar

HU-45 Junior rejects a migration certificate with a reason the student can read
    ${token}=    Login As    robot-junior-b    robot-ci-junior-password
    ${headers}=    Bearer Headers    ${token}
    ${pending}=    GET On Session    api    /certificaciones-migratorias    headers=${headers}    expected_status=200
    ${certificate}=    Find Row By Key    ${pending.json()}    estudiante.cedula    E-8-1004
    ${no_reason}=    Create Dictionary    decision=rechazar
    PATCH On Session    api    /certificaciones-migratorias/${certificate}[id]    json=${no_reason}    headers=${headers}    expected_status=400
    ${with_reason}=    Create Dictionary    decision=rechazar    motivo=La certificación está vencida.
    PATCH On Session    api    /certificaciones-migratorias/${certificate}[id]    json=${with_reason}    headers=${headers}    expected_status=200
    ${student_token}=    Login As    robot-student-4@example.test    ${STUDENT_PASSWORD}
    ${student_headers}=    Bearer Headers    ${student_token}
    ${mine}=    GET On Session    api    /estudiante/certificacion-migratoria    headers=${student_headers}    expected_status=200
    Should Be Equal    ${mine.json()}[certificacion][estado]    rechazado
    Should Be Equal    ${mine.json()}[certificacion][observacion]    La certificación está vencida.

HU-48 Five failed logins lock the account and the lock is audited
    ${bad}=    Create Dictionary    usuario=robot-junior-c    contrasena=clave-incorrecta
    FOR    ${attempt}    IN RANGE    4
        POST On Session    api    /auth/login    json=${bad}    expected_status=401
    END
    POST On Session    api    /auth/login    json=${bad}    expected_status=429
    ${good}=    Create Dictionary    usuario=robot-junior-c    contrasena=robot-ci-junior-password
    ${sixth}=    POST On Session    api    /auth/login    json=${good}    expected_status=429
    Should Contain    ${sixth.json()}[error]    bloqueada
    ${token}=    Login As    ${SENIOR_USER}    ${SENIOR_PASSWORD}
    ${headers}=    Bearer Headers    ${token}
    ${params}=    Create Dictionary    accion=bloqueo_sesion
    ${audit}=    GET On Session    api    /auditoria    params=${params}    headers=${headers}    expected_status=200
    Find Row By Key    ${audit.json()}[registros]    administrador.usuario    robot-junior-c

HU-49 Senior downloads a dated database backup
    ${token}=    Login As    ${SENIOR_USER}    ${SENIOR_PASSWORD}
    ${headers}=    Bearer Headers    ${token}
    ${backup}=    GET On Session    api    /administradores/respaldo    headers=${headers}    expected_status=200
    Should Match Regexp    ${backup.headers}[Content-Disposition]    respaldo_\\d{8}_\\d{6}\\.sql
    Should Contain    ${backup.text}    INSERT INTO "administradores"
