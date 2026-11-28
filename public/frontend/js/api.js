const TOKEN_KEY = "becas_token";
const ADMIN_KEY = "becas_admin";
const USER_KEY = "becas_user";
const ROLE_KEY = "becas_role";

// Avisa a la interfaz cuándo hay peticiones en curso (botón "Enviando…", ui.js).
let peticionesEnCurso = 0;
async function fetchConAviso(...args) {
    peticionesEnCurso += 1;
    window.dispatchEvent(new CustomEvent("api-ocupada", { detail: peticionesEnCurso }));
    try {
        return await window.fetch(...args);
    } finally {
        peticionesEnCurso -= 1;
        window.dispatchEvent(new CustomEvent("api-libre", { detail: peticionesEnCurso }));
    }
}

// Catálogos que casi no cambian: se piden una vez por pestaña.
const catalogos = new Map();
function catalogo(path) {
    if (!catalogos.has(path)) {
        catalogos.set(path, request(path).catch((error) => {
            catalogos.delete(path);
            throw error;
        }));
    }
    return catalogos.get(path);
}

function getToken() {
    return sessionStorage.getItem(TOKEN_KEY);
}

function getAdmin() {
    const value = sessionStorage.getItem(ADMIN_KEY);
    return value ? JSON.parse(value) : null;
}
function getUser() {
    const value = sessionStorage.getItem(USER_KEY);
    return value ? JSON.parse(value) : null;
}
function getRole() { return sessionStorage.getItem(ROLE_KEY) || "admin"; }

function saveSession(data) {
    sessionStorage.setItem(TOKEN_KEY, data.token);
    const user = data.usuario || data.administrador;
    sessionStorage.setItem(USER_KEY, JSON.stringify(user));
    sessionStorage.setItem(ROLE_KEY, data.rol || "admin");
    if (data.rol?.startsWith("admin_")) sessionStorage.setItem(ADMIN_KEY, JSON.stringify(user));
}

function clearSession() {
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(ADMIN_KEY);
    sessionStorage.removeItem(USER_KEY);
    sessionStorage.removeItem(ROLE_KEY);
}

async function request(path, options = {}) {
    const headers = new Headers(options.headers || {});
    const token = getToken();

    if (token) {
        headers.set("Authorization", `Bearer ${token}`);
    }

    if (options.body && !(options.body instanceof FormData)) {
        headers.set("Content-Type", "application/json");
    }

    const response = await fetchConAviso(`${window.APP_CONFIG.apiBaseUrl}${path}`, {
        ...options,
        headers
    });

    let data = null;
    try {
        data = await response.json();
    } catch {
        data = null;
    }

    if (response.status === 401) {
        clearSession();
        window.dispatchEvent(new CustomEvent("auth-expired"));
    }

    if (!response.ok) {
        const error = new Error(data?.error || "No se pudo completar la solicitud.");
        error.status = response.status;
        throw error;
    }

    return data;
}

async function requestBlob(path) {
    const headers = new Headers();
    const token = getToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const response = await fetchConAviso(`${window.APP_CONFIG.apiBaseUrl}${path}`, { headers });
    if (!response.ok) {
        let data = null;
        try { data = await response.json(); } catch { data = null; }
        const error = new Error(data?.error || "No se pudo descargar el archivo.");
        error.status = response.status;
        throw error;
    }
    return response.blob();
}
export const api = {
    getToken,
    getAdmin,
    getUser,
    getRole,
    clearSession,
    async login(usuario, contrasena) {
        const data = await request("/auth/login", {
            method: "POST",
            body: JSON.stringify({ usuario, contrasena })
        });
        saveSession(data);
        return data;
    },
    registrarCuentaEstudiante(datos, certificacionMigratoria = null) {
        if (!certificacionMigratoria) {
            return request("/auth/registro-estudiante", {
                method: "POST",
                body: JSON.stringify(datos),
            });
        }
        const body = new FormData();
        Object.entries(datos).forEach(([field, value]) => body.append(field, String(value)));
        body.append("constancia_migratoria", certificacionMigratoria);
        return request("/auth/registro-estudiante", { method: "POST", body });
    },
    listarCentrosAtencion() { return catalogo("/centros-atencion"); },
    listarAdministradores() { return request("/administradores"); },
    listarAuditoria(filtros = {}) {
        const query = new URLSearchParams(
            Object.entries(filtros).filter(([, value]) => value !== "" && value != null)
        );
        const search = query.toString();
        return request(`/auditoria${search ? `?${search}` : ""}`);
    },
    exportarAuditoria(filtros = {}) {
        const query = new URLSearchParams(
            Object.entries(filtros).filter(([, value]) => value !== "" && value != null)
        );
        const search = query.toString();
        return requestBlob(`/auditoria/exportar${search ? `?${search}` : ""}`);
    },
    miDisponibilidad() { return request("/administradores/mi-disponibilidad"); },
    // Políticas, transparencia, indicadores, notificaciones y duplicados
    politicaVigente() { return request("/politica/vigente"); },
    historialPoliticas() { return request("/politicas"); },
    cambiarPolitica(valores, motivo) {
        return request("/politicas", { method: "POST", body: JSON.stringify({ valores, motivo }) });
    },
    transparencia() { return request("/transparencia"); },
    indicadores() { return request("/indicadores"); },
    notificaciones() { return request("/notificaciones"); },
    marcarNotificacionesLeidas(ids) {
        return request("/notificaciones/leidas", { method: "POST", body: JSON.stringify(ids ? { ids } : {}) });
    },
    alertasDuplicado(estado = "pendiente") {
        return request(`/alertas-duplicado?estado=${encodeURIComponent(estado)}`);
    },
    analizarDuplicados() { return request("/alertas-duplicado/analizar", { method: "POST" }); },
    revisarAlerta(id, estado, nota) {
        return request(`/alertas-duplicado/${id}`, { method: "PATCH", body: JSON.stringify({ estado, nota }) });
    },
    // HU-45: certificación migratoria
    listarCertificados(estado = "pendiente") {
        return request(`/certificaciones-migratorias?estado=${encodeURIComponent(estado)}`);
    },
    revisarCertificado(id, decision, motivo) {
        return request(`/certificaciones-migratorias/${id}`, {
            method: "PATCH", body: JSON.stringify({ decision, motivo }),
        });
    },
    miCertificacion() { return request("/estudiante/certificacion-migratoria"); },
    subirMiCertificacion(archivo) {
        const body = new FormData();
        body.append("archivo", archivo);
        return request("/estudiante/certificacion-migratoria", { method: "POST", body });
    },
    // HU-49: respaldo descargable (el nombre trae la fecha y hora del servidor)
    async descargarRespaldo() {
        const response = await fetchConAviso(`${window.APP_CONFIG.apiBaseUrl}/administradores/respaldo`, {
            headers: { Authorization: `Bearer ${getToken()}` },
        });
        if (!response.ok) {
            let data = null;
            try { data = await response.json(); } catch { data = null; }
            throw new Error(data?.error || "No se pudo generar el respaldo.");
        }
        const name = (response.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/)?.[1]
            || "respaldo.sql";
        const url = URL.createObjectURL(await response.blob());
        const link = document.createElement("a");
        link.href = url;
        link.download = name;
        document.body.append(link);
        link.click();
        link.remove();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
        return name;
    },
    listarAusencias() { return request("/administradores/ausencias"); },
    programarVacaciones(id, datos) {
        return request(`/administradores/${id}/vacaciones`, { method: "POST", body: JSON.stringify(datos) });
    },
    cancelarVacaciones(id) {
        return request(`/administradores/ausencias/${id}/cancelar`, { method: "PATCH", body: JSON.stringify({}) });
    },
    actualizarEstadoAdministrador(id, activo) {
        return request(`/administradores/${id}/activo`, { method: "PATCH", body: JSON.stringify({ activo }) });
    },
    crearAdministrador(datos) {
        return request("/administradores", { method: "POST", body: JSON.stringify(datos) });
    },
    verificarDocumento(id) {
        return request(`/documentos/${id}/estado`, { method: "PATCH", body: JSON.stringify({ estado: "verificado" }) });
    },
    async abrirDocumento(id) {
        const tab = window.open("about:blank", "_blank");
        try {
            const response = await fetchConAviso(`${window.APP_CONFIG.apiBaseUrl}/documentos/${id}/archivo`, {
                headers: { Authorization: `Bearer ${getToken()}` },
            });
            if (!response.ok) {
                let data = null;
                try { data = await response.json(); } catch { /* respuesta sin JSON */ }
                throw new Error(data?.error || "No se pudo abrir el archivo.");
            }
            const objectUrl = URL.createObjectURL(await response.blob());
            if (tab) tab.location = objectUrl;
            else {
                const link = document.createElement("a");
                link.href = objectUrl;
                link.target = "_blank";
                link.rel = "noopener";
                link.click();
            }
            setTimeout(() => URL.revokeObjectURL(objectUrl), 60_000);
        } catch (error) {
            tab?.close();
            throw error;
        }
    },
    pagosGestion() { return request("/pagos/gestion"); },
    crearPago(datos) { return request("/pagos", { method: "POST", body: JSON.stringify(datos) }); },
    simularPago(id, resultado) { return request(`/pagos/${id}/simular`, { method: "POST", body: JSON.stringify({ resultado }) }); },
    cancelarPago(id) { return request(`/pagos/${id}/cancelar`, { method: "POST", body: JSON.stringify({}) }); },
    cuentaBancariaEstudiante() { return request("/estudiante/cuenta-bancaria"); },
    guardarCuentaConCertificacion(datos) { return request("/estudiante/cuenta-bancaria", { method: "POST", body: datos }); },
    descargarCertificacionEstudiante() { return requestBlob("/estudiante/cuenta-bancaria/certificacion"); },
    descargarCertificacionSenior(studentId) { return requestBlob(`/estudiantes/${studentId}/cuenta-bancaria/certificacion`); },
    eliminarCertificacionBancaria() { return request("/estudiante/cuenta-bancaria/certificacion", { method: "DELETE" }); },
    revisarCertificacionBancaria(studentId, estado, observacion = "") {
        return request(`/estudiantes/${studentId}/cuenta-bancaria/revision`, {
            method: "PATCH", body: JSON.stringify({ estado, observacion })
        });
    },
    guardarCuentaBancariaEstudiante(datos) { return request("/estudiante/cuenta-bancaria", { method: "PUT", body: JSON.stringify(datos) }); },
    pagosEstudiante() { return request("/estudiante/pagos"); },
    perfilEstudiante() { return request("/estudiante/perfil"); },
    misSolicitudes() { return request("/estudiante/solicitudes"); },
    crearSolicitud(estudiante) {
        return request("/estudiante/solicitudes", { method: "POST", body: JSON.stringify({ estudiante }) });
    },
    crearBorrador(estudiante) {
        return request("/estudiante/solicitudes/borradores", { method: "POST", body: JSON.stringify({ estudiante }) });
    },
    actualizarBorrador(id, estudiante, parcial = false) {
        return request(`/estudiante/solicitudes/${id}`, {
            method: "PUT",
            body: JSON.stringify({ estudiante, parcial })
        });
    },
    enviarSolicitud(id) { return request(`/estudiante/solicitudes/${id}/enviar`, { method: "POST", body: JSON.stringify({}) }); },
    subirDocumentoSolicitud(solicitudId, tipoDocumentoId, archivo) {
        const body = new FormData();
        body.append("tipo_documento_id", tipoDocumentoId);
        body.append("archivo", archivo);
        return request(`/estudiante/solicitudes/${solicitudId}/documentos`, { method: "POST", body });
    },
    eliminarDocumentoSolicitud(solicitudId, documentoId) {
        return request(`/estudiante/solicitudes/${solicitudId}/documentos/${documentoId}`, { method: "DELETE" });
    },
    listarSolicitudesAdmin() { return request("/solicitudes"); },
    resumenJunior() { return request("/solicitudes/resumen-junior"); },
    listarTrabajoJunior() { return request("/solicitudes/en-revision"); },
    reasignarJunior(id, juniorId, motivo) {
        return request("/solicitudes/" + id + "/junior", {
            method: "PATCH",
            body: JSON.stringify({ junior_id: juniorId, motivo })
        });
    },
    actualizarSolicitud(id, estado, observaciones_admin) {
        return request(`/solicitudes/${id}`, { method: "PATCH", body: JSON.stringify({ estado, observaciones_admin }) });
    },
    listarEstudiantes() {
        return request("/estudiantes");
    },
    obtenerEstudiante(id) {
        return request(`/estudiantes/${id}`);
    },
    actualizarEstudiante(id, estudiante) {
        return request(`/estudiantes/${id}`, {
            method: "PUT",
            body: JSON.stringify(estudiante)
        });
    },
    listarUniversidades() {
        return catalogo("/universidades");
    },
    listarProgramasBeca() {
        return catalogo("/programas-beca");
    },
    listarTiposDocumento() {
        return catalogo("/tipos-documento");
    },
    registrarEstudiante(estudiante) {
        return request("/estudiantes", {
            method: "POST",
            body: JSON.stringify(estudiante)
        });
    },
    subirDocumento(estudianteId, tipoDocumentoId, archivo) {
        const body = new FormData();
        body.append("estudiante_id", estudianteId);
        body.append("tipo_documento_id", tipoDocumentoId);
        body.append("archivo", archivo);
        return request("/documentos", { method: "POST", body });
    },
    listarDocumentos(estudianteId) {
        return request(`/estudiantes/${estudianteId}/documentos`);
    },
    reemplazarDocumento(documentoId, archivo) {
        const body = new FormData();
        body.append("archivo", archivo);
        return request(`/documentos/${documentoId}`, { method: "PUT", body });
    },
    eliminarDocumento(documentoId) {
        return request(`/documentos/${documentoId}`, { method: "DELETE" });
    }
};
