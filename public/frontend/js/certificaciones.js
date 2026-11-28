// HU-45: revisión de la certificación migratoria (estudiantes con prefijo E).
import { api } from "./api.js";
import { MAX_UPLOAD_BYTES, MAX_UPLOAD_MB, escapeHtml, showMessage } from "./ui.js";

const ESTADOS = {
    pendiente: "Pendiente de revisión",
    verificado: "Aprobada",
    rechazado: "Rechazada",
};

function fecha(valor) {
    return valor ? new Date(valor).toLocaleString("es-PA", { dateStyle: "medium", timeStyle: "short" }) : "";
}

// --- Panel administrativo -------------------------------------------------

export async function renderCertificaciones(container) {
    const esJunior = api.getRole() === "admin_junior";
    container.innerHTML = `
        <section class="certificaciones-page">
            <div class="encabezado-pagina">
                <h2>Certificaciones migratorias</h2>
                <p>${esJunior
                    ? "Revisa la certificación de los estudiantes con prefijo E. Para rechazarla, escribe el motivo: el estudiante lo verá en su portal."
                    : "Consulta las certificaciones migratorias. Las aprueba o rechaza un administrador Junior."}</p>
            </div>
            <div class="certificaciones-filtro" role="group" aria-label="Filtrar por estado">
                <button type="button" class="boton-primario" data-filtro="pendiente">Pendientes</button>
                <button type="button" class="boton-secundario" data-filtro="todas">Todas</button>
            </div>
            <div id="certificaciones-mensaje" aria-live="polite"></div>
            <div id="certificaciones-lista"><p>Cargando certificaciones...</p></div>
        </section>`;
    let filtro = "pendiente";
    const lista = container.querySelector("#certificaciones-lista");
    const mensaje = container.querySelector("#certificaciones-mensaje");

    async function cargar() {
        try {
            const filas = await api.listarCertificados(filtro);
            lista.innerHTML = filas.length
                ? filas.map((fila) => tarjeta(fila, esJunior)).join("")
                : `<div class="junior-work-empty"><h3>${filtro === "pendiente" ? "No hay certificaciones pendientes" : "Aún no hay certificaciones"}</h3><p>Las que suban los estudiantes con prefijo E aparecerán aquí.</p></div>`;
        } catch (error) {
            lista.innerHTML = showMessage(error.message);
        }
    }

    container.addEventListener("click", async (event) => {
        const filtroBoton = event.target.closest("[data-filtro]");
        if (filtroBoton) {
            filtro = filtroBoton.dataset.filtro;
            container.querySelectorAll("[data-filtro]").forEach((boton) => {
                boton.className = boton === filtroBoton ? "boton-primario" : "boton-secundario";
            });
            mensaje.innerHTML = "";
            await cargar();
            return;
        }
        const ver = event.target.closest("[data-ver-certificado]");
        if (ver) {
            try { await api.abrirDocumento(Number(ver.dataset.verCertificado)); }
            catch (error) { mensaje.innerHTML = showMessage(error.message); }
            return;
        }
        const decidir = event.target.closest("[data-decision]");
        if (!decidir) return;
        const card = decidir.closest("[data-certificado]");
        const motivo = card.querySelector("[data-motivo]").value.trim();
        if (decidir.dataset.decision === "rechazar" && motivo.length < 5) {
            card.querySelector("[data-motivo]").focus();
            mensaje.innerHTML = showMessage("Para rechazar, escribe el motivo (al menos 5 caracteres). El estudiante lo verá en su portal.");
            return;
        }
        try {
            const resultado = await api.revisarCertificado(Number(card.dataset.certificado), decidir.dataset.decision, motivo);
            mensaje.innerHTML = showMessage(resultado.mensaje, "exito");
            await cargar();
        } catch (error) {
            mensaje.innerHTML = showMessage(error.message);
        }
    });

    await cargar();
}

function tarjeta(fila, esJunior) {
    const est = fila.estudiante || {};
    const pendiente = fila.estado === "pendiente";
    const revision = fila.revisado_por
        ? `<p><strong>Revisada por:</strong> ${escapeHtml(fila.revisado_por.nombre_completo || fila.revisado_por.usuario)} · ${escapeHtml(fecha(fila.fecha_revision))}</p>`
        : "";
    const motivo = fila.observacion ? `<p><strong>Motivo:</strong> ${escapeHtml(fila.observacion)}</p>` : "";
    const acciones = esJunior && pendiente ? `
        <label>Motivo (obligatorio para rechazar)
            <textarea data-motivo rows="2" maxlength="500" placeholder="Ej. el documento está vencido o no se lee"></textarea>
        </label>
        <div class="certificado-acciones">
            <button type="button" class="boton-primario" data-decision="aprobar">Aprobar</button>
            <button type="button" class="boton-peligro" data-decision="rechazar">Rechazar</button>
        </div>` : `<textarea data-motivo hidden></textarea>`;
    return `<article class="application-card certificado-card" data-certificado="${Number(fila.id)}">
        <h3>${escapeHtml(est.nombre || "")} ${escapeHtml(est.apellido || "")} · ${escapeHtml(est.cedula || "")}</h3>
        <p><span class="application-status status-cert-${escapeHtml(fila.estado)}">${escapeHtml(ESTADOS[fila.estado] || fila.estado)}</span></p>
        <p>${escapeHtml(est.correo || "")} · Residencia declarada: ${est.anios_residencia != null ? Number(est.anios_residencia) + " años" : "sin dato"}</p>
        <p><strong>Subida:</strong> ${escapeHtml(fecha(fila.fecha_carga))}</p>
        ${revision}${motivo}
        <button type="button" class="boton-secundario" data-ver-certificado="${Number(fila.id)}">Ver certificación</button>
        ${acciones}
    </article>`;
}

// --- Portal del estudiante ------------------------------------------------

export async function renderCertificadoEstudiante(container) {
    let datos;
    try {
        datos = await api.miCertificacion();
    } catch {
        return; // Si falla, el resto del portal sigue funcionando.
    }
    if (!datos.requerida) return;
    const cert = datos.certificacion;
    const estado = cert ? cert.estado : "faltante";
    const puedeSubir = !cert || estado === "rechazado";
    const caja = document.createElement("section");
    caja.className = `application-card certificado-estudiante cert-${estado}`;
    caja.innerHTML = `
        <h3>Certificación migratoria</h3>
        <p><span class="application-status status-cert-${escapeHtml(estado)}">${escapeHtml(ESTADOS[estado] || "No enviada")}</span></p>
        ${estado === "pendiente" ? "<p>Un administrador Junior la revisará pronto.</p>" : ""}
        ${estado === "verificado" ? "<p>Tu certificación fue aprobada. No necesitas hacer nada más.</p>" : ""}
        ${estado === "rechazado" ? `<p><strong>Motivo del rechazo:</strong> ${escapeHtml(cert.observacion || "")}</p><p>Corrige lo indicado y sube una nueva certificación.</p>` : ""}
        ${puedeSubir ? `<form class="certificado-subir">
            <label>Nueva certificación (PDF, PNG o JPG; máximo ${MAX_UPLOAD_MB} MB)
                <input type="file" name="archivo" accept=".pdf,.png,.jpg,.jpeg" required>
            </label>
            <button type="submit" class="boton-primario">Enviar certificación</button>
            <div class="certificado-mensaje" aria-live="polite"></div>
        </form>` : ""}`;
    container.prepend(caja);
    const form = caja.querySelector("form");
    form?.addEventListener("submit", async (event) => {
        event.preventDefault();
        const archivo = form.elements.archivo.files[0];
        const mensaje = form.querySelector(".certificado-mensaje");
        if (!archivo) return;
        if (archivo.size > MAX_UPLOAD_BYTES) {
            mensaje.innerHTML = showMessage(`El archivo supera el límite de ${MAX_UPLOAD_MB} MB.`);
            return;
        }
        try {
            const resultado = await api.subirMiCertificacion(archivo);
            caja.remove();
            await renderCertificadoEstudiante(container);
            container.querySelector(".certificado-estudiante")
                ?.insertAdjacentHTML("beforeend", showMessage(resultado.mensaje, "exito"));
        } catch (error) {
            mensaje.innerHTML = showMessage(error.message);
        }
    });
}
