*** Settings ***
Library    RequestsLibrary
Library    OperatingSystem
Suite Setup    Crear sesión API
Suite Teardown    Delete All Sessions

*** Variables ***
${BASE_URL}    %{API_BASE_URL=http://localhost:5000}
${ADMIN_USER}    %{ROBOT_ADMIN_USER=}
${ADMIN_PASSWORD}    %{ROBOT_ADMIN_PASSWORD=}

*** Keywords ***
Crear sesión API
    Create Session    api    ${BASE_URL}

Login token
    Should Not Be Empty    ${ADMIN_USER}    Configura ROBOT_ADMIN_USER en el entorno
    Should Not Be Empty    ${ADMIN_PASSWORD}    Configura ROBOT_ADMIN_PASSWORD en el entorno
    ${payload}=    Create Dictionary    usuario=${ADMIN_USER}    contrasena=${ADMIN_PASSWORD}
    ${response}=    POST On Session    api    /auth/login    json=${payload}    expected_status=200
    ${json}=    Set Variable    ${response.json()}
    RETURN    ${json}[token]

*** Test Cases ***
Login exitoso
    ${token}=    Login token
    Should Not Be Empty    ${token}

Login fallido
    ${payload}=    Create Dictionary    usuario=usuario-invalido    contrasena=incorrecta
    ${response}=    POST On Session    api    /auth/login    json=${payload}    expected_status=401
    Should Be Equal    ${response.json()}[error]    Credenciales inválidas.

Rutas administrativas requieren token
    ${response}=    GET On Session    api    /estudiantes    expected_status=401
    Should Contain    ${response.json()}[error]    token

Registro de estudiante y cédula duplicada
    ${token}=    Login token
    ${headers}=    Create Dictionary    Authorization=Bearer ${token}
    ${cedula}=    Evaluate    'ROBOT' + __import__('uuid').uuid4().hex[:12]
    ${payload}=    Create Dictionary    cedula=${cedula}    nombre=Robot    apellido=Test
    ${created}=    POST On Session    api    /estudiantes    json=${payload}    headers=${headers}    expected_status=201
    Should Be Equal    ${created.json()}[cedula]    ${cedula}
    ${duplicate}=    POST On Session    api    /estudiantes    json=${payload}    headers=${headers}    expected_status=409
    Should Contain    ${duplicate.json()}[error]    cédula

Pago con beca inexistente
    ${token}=    Login token
    ${headers}=    Create Dictionary    Authorization=Bearer ${token}
    ${payload}=    Create Dictionary    beca_id=2147483647    monto=10.00    fecha_pago=2026-01-01
    ${response}=    POST On Session    api    /pagos    json=${payload}    headers=${headers}    expected_status=400
    Should Contain    ${response.json()}[error]    beca

Flujo de beca y pago
    ${token}=    Login token
    ${headers}=    Create Dictionary    Authorization=Bearer ${token}
    ${cedula}=    Evaluate    'ROBOT' + __import__('uuid').uuid4().hex[:12]
    ${student_payload}=    Create Dictionary    cedula=${cedula}    nombre=Robot    apellido=Flujo
    ${student}=    POST On Session    api    /estudiantes    json=${student_payload}    headers=${headers}    expected_status=201
    ${student_id}=    Set Variable    ${student.json()}[id]
    ${types}=    GET On Session    api    /tipos-beca    headers=${headers}    expected_status=200
    Should Not Be Empty    ${types.json()}
    ${award}=    Create Dictionary    estudiante_id=${student_id}    tipo_beca_id=${types.json()}[0][id]    fecha_otorgamiento=2026-09-26
    ${scholarship}=    POST On Session    api    /becas    json=${award}    headers=${headers}    expected_status=201
    ${scholarship_id}=    Set Variable    ${scholarship.json()}[id]
    ${scholarship_state}=    Create Dictionary    estado=inactiva
    PATCH On Session    api    /becas/${scholarship_id}/estado    json=${scholarship_state}    headers=${headers}    expected_status=200
    ${scholarships}=    GET On Session    api    /estudiantes/${student_id}/becas    headers=${headers}    expected_status=200
    Should Be Equal    ${scholarships.json()}[0][estado]    inactiva
    ${payment_payload}=    Create Dictionary    beca_id=${scholarship_id}    monto=125.50    fecha_pago=2026-10-01
    ${payment}=    POST On Session    api    /pagos    json=${payment_payload}    headers=${headers}    expected_status=201
    ${payment_id}=    Set Variable    ${payment.json()}[id]
    ${payment_state}=    Create Dictionary    estado=pagado
    PATCH On Session    api    /pagos/${payment_id}/estado    json=${payment_state}    headers=${headers}    expected_status=200
    ${history}=    GET On Session    api    /estudiantes/${student_id}/pagos    headers=${headers}    expected_status=200
    Should Be Equal    ${history.json()}[0][estado]    pagado

Carga y verificación de documento
    ${token}=    Login token
    ${headers}=    Create Dictionary    Authorization=Bearer ${token}
    ${cedula}=    Evaluate    'ROBOT' + __import__('uuid').uuid4().hex[:12]
    ${student_payload}=    Create Dictionary    cedula=${cedula}    nombre=Robot    apellido=Documento
    ${student}=    POST On Session    api    /estudiantes    json=${student_payload}    headers=${headers}    expected_status=201
    ${student_id}=    Set Variable    ${student.json()}[id]
    ${types}=    GET On Session    api    /tipos-documento    headers=${headers}    expected_status=200
    Should Not Be Empty    ${types.json()}
    ${form}=    Create Dictionary    estudiante_id=${student_id}    tipo_documento_id=${types.json()}[0][id]
    ${files}=    Evaluate    {"archivo": ("robot-prueba.pdf", b"%PDF-1.4 archivo de prueba", "application/pdf")}
    ${document}=    POST On Session    api    /documentos    data=${form}    files=${files}    headers=${headers}    expected_status=201
    ${document_id}=    Set Variable    ${document.json()}[id]
    ${verified}=    Create Dictionary    estado=verificado
    ${verified_response}=    PATCH On Session    api    /documentos/${document_id}/estado    json=${verified}    headers=${headers}    expected_status=200
    Should Be Equal    ${verified_response.json()}[estado]    verificado
    ${documents}=    GET On Session    api    /estudiantes/${student_id}/documentos    headers=${headers}    expected_status=200
    Should Be Equal    ${documents.json()}[0][estado]    verificado
