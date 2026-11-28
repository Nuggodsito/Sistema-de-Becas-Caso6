import { api } from "./api.js";
import { balboas, escapeHtml, fechaCorta, showMessage } from "./ui.js";
import { bancosPanama } from "./bancos-panama.js";

const labels = { borrador: "Borrador incompleto", en_revision: "En revisión", pendiente_aprobacion: "Pendiente de aprobación Senior", aprobada: "Aprobada", rechazada: "Rechazada", requiere_cambios: "Requiere cambios" };
const provinceLabels = {
    bocas_del_toro: "Bocas del Toro", cocle: "Coclé", colon: "Colón", chiriqui: "Chiriquí",
    darien: "Darién", herrera: "Herrera", los_santos: "Los Santos", panama: "Panamá",
    panama_oeste: "Panamá Oeste", veraguas: "Veraguas", guna_yala: "Guna Yala",
    embera_wounaan: "Emberá-Wounaan", ngabe_bugle: "Ngäbe-Buglé",
};

export async function renderStudentPortal(container, adminView = false, focusedApplicationId = null) {
    const target = adminView ? container.querySelector("#admin-applications") : container;
    try {
        let rows;
        let profile = null;
        if (adminView && api.getRole() === "admin_senior") {
            const [applications, juniorTasks] = await Promise.all([
                api.listarSolicitudesAdmin(),
                api.listarTrabajoJunior(),
            ]);
            const taskById = new Map(juniorTasks.map((task) => [Number(task.id), task]));
            rows = applications.map((row) => {
                const juniorTask = taskById.get(Number(row.id));
                return juniorTask
                    ? { ...row, revisores_disponibles: juniorTask.revisores_disponibles }
                    : row;
            });
        } else if (adminView && api.getRole() === "admin_junior") {
            const dashboard = await api.resumenJunior();
            rows = dashboard.solicitudes;
            if (focusedApplicationId !== null) {
                rows = rows.filter((row) => Number(row.id) === focusedApplicationId);
            }
        } else if (adminView) {
            rows = await api.listarSolicitudesAdmin();
        } else {
            [rows, profile] = await Promise.all([api.misSolicitudes(), api.perfilEstudiante()]);
        }
        const becaActiva = Boolean(profile?.beca_activa);
        if (!rows.length) {
            target.innerHTML = adminView && focusedApplicationId !== null
                ? '<p>No se encontró una solicitud asignada a tu cuenta o ya no está disponible.</p><a class="boton-secundario" href="#inicio">Volver al resumen</a>'
                : adminView ? "<p>No tienes solicitudes pendientes asignadas.</p>" : `
                <div class="student-welcome"><div><p class="student-kicker">Portal estudiantil</p><h2>¡Hola, ${escapeHtml(api.getUser()?.nombre || "estudiante")}!</h2><p>Aún no has presentado una solicitud. Puedes elegir el programa que mejor se ajuste a tu situación.</p></div><div class="student-summary-number">0<span>solicitudes</span></div></div>
                <section class="student-applications"><div class="student-section-heading"><div><p class="student-kicker">Mi historial</p><h2>Becas a las que he optado</h2></div></div><div class="student-empty"><div class="empty-icon">＋</div><h3>${becaActiva ? "Ya tienes una beca activa" : "Comienza tu solicitud"}</h3><p>${becaActiva ? "No puedes solicitar otra beca mientras esta siga activa." : "Solo puedes mantener una solicitud activa a la vez."}</p>${becaActiva ? "" : '<a class="boton-primario" href="#solicitar">Solicitar beca</a>'}</div></section>`;
            return;
        }
        if (!adminView) {
            const latest = rows[0];
            const link = document.querySelector('a[href="#solicitar"]');
            if (link) {
                const canApply = !becaActiva && ["rechazada", "borrador", "requiere_cambios"].includes(latest.estado);
                link.classList.toggle("is-disabled", !canApply);
                link.setAttribute("aria-disabled", String(!canApply));
                link.hidden = becaActiva;
                link.title = becaActiva ? "Ya tienes una beca activa." : canApply ? "Presentar solicitud" : "Podrás solicitar otra beca si rechazan la solicitud actual.";
            }
        }
        const activeCount = rows.filter((row) => ["borrador", "en_revision", "pendiente_aprobacion", "requiere_cambios", "aprobada"].includes(row.estado)).length;
        const name = api.getUser()?.nombre || "estudiante";
        target.innerHTML = adminView
            ? `${focusedApplicationId !== null ? '<a class="boton-secundario junior-back-link" href="#inicio">Volver al resumen</a>' : ""}${rows.map(renderAdminCard).join("")}`
            : `
            <section class="student-welcome"><div><p class="student-kicker">Portal estudiantil</p><h2>¡Hola, ${escapeHtml(name)}!</h2><p>${becaActiva ? "Tienes una beca activa." : activeCount ? "Tienes una solicitud activa. Aquí puedes consultar su avance." : "Tu historial de solicitudes de beca está aquí."}</p></div><div class="student-summary-number">${activeCount}<span>${activeCount === 1 ? "activa" : "activas"}</span></div></section>
            <section class="student-applications"><div class="student-section-heading"><div><p class="student-kicker">Tu historial</p><h2>Becas a las que has optado</h2><p>${becaActiva ? "No puedes solicitar otra beca mientras mantengas una activa." : "Solo puedes tener una solicitud activa a la vez. Si es rechazada, podrás optar nuevamente."}</p></div>${!becaActiva && rows[0].estado === "rechazada" ? '<a class="boton-primario" href="#solicitar">Solicitar otra beca</a>' : rows[0].estado === "requiere_cambios" ? '<a class="boton-primario" href="#solicitar">Corregir solicitud</a>' : ""}</div>
                <div class="student-scholarship-grid con-linea-tiempo">${rows.map(renderStudentCard).join("")}</div></section>
            <section class="student-applications" id="mis-pagos-resumen"></section>`;
        if (!adminView) await renderResumenPagos(target.querySelector("#mis-pagos-resumen"));
    } catch (error) {
        target.innerHTML = showMessage(error.message);
    }
}

function labelProgram(value) {
    const names = {
        concurso_general: "Concurso General de Becas",
        concurso_primaria: "Concurso General — Primaria",
        concurso_premedia_media: "Concurso General — Premedia y Media",
        concurso_primer_ingreso: "Concurso General — Universidad, primer ingreso",
        concurso_continuacion: "Concurso General — Universidad, continuación",
        concurso_postgrado: "Concurso General — Postgrado / Maestría",
        puesto_distinguido: "Puesto distinguido",
        exoneracion: "Exoneración para centros particulares",
        deporte: "Beca deportiva",
        bellas_artes: "Beca de bellas artes",
        cultura: "Beca del área cultural",
        pase_u: "PASE-U",
        socioeconomico: "Asistencia socioeconómica",
        discapacidad: "Apoyo por discapacidad",
        vulnerabilidad: "Asistencia por vulnerabilidad / pobreza",
        corregimiento: "Asistencia por corregimiento",
        trabajo_infantil: "Erradicación del trabajo infantil",
        internacional: "Beca internacional",
        servidores_publicos: "Perfeccionamiento profesional para servidores públicos",
        otro: "Otro programa",
    };
    return names[value] || value.replaceAll("_", " ");
}

const ICONO_PASO = { completado: "&#10003;", actual: "&#9679;", pendiente: "", devuelto: "!", rechazado: "&#10005;" };
const TEXTO_PASO = { completado: "Completado", actual: "En curso", pendiente: "Pendiente", devuelto: "Devuelta", rechazado: "Rechazada" };

// Línea de tiempo tipo "rastreo de paquete": Enviada → Junior → Senior → Aprobada → Pagada.
function renderLineaTiempo(linea) {
    if (!linea?.pasos?.length) return "";
    return `<ol class="linea-tiempo" aria-label="Avance de la solicitud">${linea.pasos.map((paso) => `
        <li class="paso paso-${escapeHtml(paso.estado)}">
            <span class="paso-icono" aria-hidden="true">${ICONO_PASO[paso.estado] || ""}</span>
            <div class="paso-texto">
                <strong>${escapeHtml(paso.nombre)}</strong>
                <span class="visually-hidden">${escapeHtml(TEXTO_PASO[paso.estado] || paso.estado)}</span>
                ${paso.fecha ? `<small>${escapeHtml(fechaCorta(paso.fecha, true))}</small>` : ""}
                ${paso.responsable && paso.estado !== "pendiente" ? `<small>${escapeHtml(paso.responsable)}</small>` : ""}
                ${paso.detalle ? `<small class="paso-detalle">${escapeHtml(paso.detalle)}</small>` : ""}
                ${paso.motivo ? `<p class="paso-motivo"><strong>Motivo:</strong> ${escapeHtml(paso.motivo)}</p>` : ""}
            </div>
        </li>`).join("")}</ol>`;
}

function renderHistorialEventos(linea) {
    if (!linea?.eventos?.length) return "";
    return `<details class="payment-timeline"><summary>Ver historial completo (${linea.eventos.length})</summary><ol>${linea.eventos.map((e) => `<li>${escapeHtml(fechaCorta(e.fecha, true))} · ${escapeHtml(e.nombre)}${e.responsable ? ` · ${escapeHtml(e.responsable)}` : ""}${e.motivo ? ` · ${escapeHtml(e.motivo)}` : ""}${e.politica_version ? ` · política v${Number(e.politica_version)}` : ""}</li>`).join("")}</ol></details>`;
}

function renderStudentCard(row) {
    const detailsId = `application-details-${Number(row.id)}`;
    const details = `<div class="student-card-details" id="${detailsId}" hidden><p><strong>Fecha:</strong> ${escapeHtml(row.fecha_solicitud || "Sin fecha")}</p><p><strong>Documentos adjuntos:</strong> ${Number(row.documentos?.length || 0)}</p>${row.observaciones_admin ? `<p><strong>Observación:</strong> ${escapeHtml(row.observaciones_admin)}</p>` : "<p>No hay observaciones del administrador.</p>"}${row.estado === "borrador" ? '<a class="boton-secundario" href="#solicitar">Continuar solicitud</a>' : row.estado === "requiere_cambios" ? '<a class="boton-secundario" href="#solicitar">Corregir solicitud</a>' : ""}</div>`;
    return `<article class="student-scholarship-card"><div class="scholarship-illustration" aria-hidden="true"><span>IFARHU</span><b>${escapeHtml(labelProgram(row.programa_solicitado).slice(0, 1))}</b></div><div class="student-card-body"><h3>${escapeHtml(labelProgram(row.programa_solicitado))}</h3><span class="application-status status-${escapeHtml(row.estado)}">${labels[row.estado] || escapeHtml(row.estado)}</span>${renderLineaTiempo(row.linea_tiempo)}${renderHistorialEventos(row.linea_tiempo)}<div class="student-card-actions"><span class="status-indicator"><i></i> Estado</span><button type="button" class="boton-info" aria-expanded="false" aria-controls="${detailsId}" data-info-toggle="${detailsId}">Información</button></div>${details}</div></article>`;
}

const ESTADO_PAGO = { pendiente: "Pendiente", pagado_simulado: "Pagado", fallido_simulado: "Fallido", cancelado: "Cancelado" };

async function renderResumenPagos(destino) {
    if (!destino) return;
    try {
        const pagos = await api.pagosEstudiante();
        if (!pagos.length) { destino.remove(); return; }
        const pagado = pagos.filter((p) => p.estado === "pagado_simulado").reduce((s, p) => s + Number(p.monto), 0);
        destino.innerHTML = `<div class="student-section-heading"><div><p class="student-kicker">Transparencia</p><h2>Historial de pagos</h2><p>Has recibido ${balboas(pagado)} en ${pagos.filter((p) => p.estado === "pagado_simulado").length} pago(s).</p></div></div>
            <div class="tabla-scroll"><table class="tabla-pagos"><thead><tr><th>Periodo</th><th>Monto</th><th>Fecha</th><th>Estado</th><th>Referencia</th></tr></thead><tbody>${pagos.map((p) => `<tr><td data-etiqueta="Periodo" class="sin-corte">${escapeHtml(p.periodo || "")}</td><td data-etiqueta="Monto" class="sin-corte">${escapeHtml(balboas(p.monto))}</td><td data-etiqueta="Fecha">${escapeHtml(fechaCorta(p.fecha_pago))}</td><td data-etiqueta="Estado"><span class="application-status estado-pago-${escapeHtml(p.estado)}">${escapeHtml(ESTADO_PAGO[p.estado] || p.estado)}</span></td><td data-etiqueta="Referencia">${escapeHtml(p.referencia_simulacion || "—")}</td></tr>`).join("")}</tbody></table></div>`;
    } catch {
        destino.remove();
    }
}

export async function renderStudentProfile(container) {
    try {
        const student = await api.perfilEstudiante();
        const fields = [
            ["Nombre completo", `${student.nombre || ""} ${student.apellido || ""}`.trim()],
            ["Cédula", student.cedula], ["Correo", student.correo], ["Teléfono", student.telefono],
            ["Provincia de residencia", provinceLabels[student.provincia] || student.provincia],
            ["Centro IFARHU", student.centro_atencion],
            ["Fecha de nacimiento", student.fecha_nacimiento], ["Sexo", student.sexo],
            ["Centro educativo", student.centro_educativo || student.universidad],
            ["Nivel educativo", student.nivel_educativo], ["Carrera", student.carrera],
        ];
        container.innerHTML = `<section class="student-welcome"><div><p class="student-kicker">Datos personales</p><h2>Mi perfil</h2><p>Información asociada a tu cuenta estudiantil.</p></div></section><div class="student-profile-grid">${fields.map(([label, value]) => `<article><span>${escapeHtml(label)}</span><strong>${escapeHtml(value || "No registrado")}</strong></article>`).join("")}</div>`;
        const [account, payments] = await Promise.all([api.cuentaBancariaEstudiante(), api.pagosEstudiante()]);
        const existingBank = account?.banco && !bancosPanama.includes(account.banco)
            ? `<option value="${escapeHtml(account.banco)}" selected>${escapeHtml(account.banco)} (registrado)</option>` : "";
        const bankOptions = bancosPanama.map((bank) => `<option value="${escapeHtml(bank)}" ${account?.banco === bank ? "selected" : ""}>${escapeHtml(bank)}</option>`).join("");
        container.insertAdjacentHTML("beforeend", `<section class="student-account-section">
            <h2>Cuenta bancaria</h2>
            <p>Esta informacion se usa en la simulacion academica de pagos.</p>
            <p>Cuenta activa: ${account ? `${escapeHtml(account.banco)} / ${escapeHtml(account.tipo_cuenta)} / ${escapeHtml(account.numero_mascara)}` : "Sin registrar"}</p>
            <form id="student-bank-account-form" class="student-bank-form">
                <label>Banco<select name="banco" required><option value="" disabled selected>Selecciona tu banco</option>${existingBank}${bankOptions}</select></label>
                <label>Tipo de cuenta<select name="tipo_cuenta" required><option value="" disabled selected>Selecciona</option><option value="ahorro">Ahorro</option><option value="corriente">Corriente</option><option value="otro">Otro</option></select></label>
                <label>Numero de cuenta<input name="numero_cuenta" maxlength="50" autocomplete="off" required></label>
                <label>Titular<input name="titular" maxlength="150" required></label>
                <label class="student-bank-sole-owner"><input type="checkbox" name="titular_unico_confirmado" required><span>Confirmo que soy el unico titular de la cuenta.</span></label>
                <button class="boton-primario">Guardar cuenta</button>
                <span id="bank-account-feedback" aria-live="polite"></span>
            </form>
            <a class="boton-secundario" href="#cuenta-bancaria">Gestionar certificación bancaria PDF</a>
            <h3>Historial de pagos</h3>
            <div class="student-payment-history">${payments.length ? payments.map((payment) => `<article class="payment-card"><div><strong>${escapeHtml(payment.tipo_beca || "Beca")}</strong><p>${escapeHtml(payment.periodo || "Sin periodo")} / $${escapeHtml(payment.monto)} / ${escapeHtml(payment.fecha_pago)}</p><p>Estado: ${escapeHtml(payment.estado)}</p>${payment.referencia_simulacion ? `<p>Referencia: ${escapeHtml(payment.referencia_simulacion)}</p>` : ""}${payment.historial?.length ? `<details class="payment-timeline"><summary>Ver trazabilidad (${payment.historial.length})</summary><ol>${payment.historial.map((event) => `<li>${escapeHtml(event.fecha_evento || "")} - ${escapeHtml(event.estado_anterior || "Inicio")} - ${escapeHtml(event.estado_nuevo)}${event.nota ? ` - ${escapeHtml(event.nota)}` : ""}</li>`).join("")}</ol></details>` : ""}</div></article>`).join("") : "<p>Aun no hay pagos registrados.</p>"}</div>
        </section>`);
        const bankForm = container.querySelector("#student-bank-account-form");
        bankForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            const button = bankForm.querySelector("button"); button.disabled = true;
            try { const values = Object.fromEntries(new FormData(bankForm)); values.titular_unico_confirmado = bankForm.elements.titular_unico_confirmado.checked; await api.guardarCuentaBancariaEstudiante(values); await renderStudentProfile(container); }
            catch (error) { container.querySelector("#bank-account-feedback").innerHTML = showMessage(error.message); button.disabled = false; }
        });
    } catch (error) { container.innerHTML = showMessage(error.message); }
}

function renderAdminCard(row) {
    const student = row.estudiante || {};
    const role = api.getRole();
    const currentAdminId = Number(api.getUser()?.id);
    const canReview = role === "admin_junior" && row.estado === "en_revision"
        && Number(row.junior_asignado_id) === currentAdminId;
    // Sprint 10: cualquier Senior decide lo que remitió un Junior.
    const canDecide = role === "admin_senior" && row.estado === "pendiente_aprobacion";
    const canReassignJunior = role === "admin_senior" && row.estado === "en_revision";
    const replacementReviewers = row.revisores_disponibles || [];
    const unassigned = !row.junior_asignado_id;
    const replacementOptions = replacementReviewers.map((reviewer) =>
        '<option value="' + Number(reviewer.id) + '">' +
        escapeHtml(reviewer.nombre_completo || reviewer.usuario) +
        " &middot; " + Number(reviewer.carga_abierta || 0) + " solicitudes abiertas</option>"
    ).join("");
    const documentList = (row.documentos || []).map((doc) => `<li><button type="button" class="boton-secundario open-application-document" data-document-id="${Number(doc.id)}">${escapeHtml(doc.tipo_documento)}</button>${canReview ? doc.estado === "verificado" ? '<span class="application-status">Verificado</span>' : `<button type="button" class="boton-info verify-application-document" data-document-id="${Number(doc.id)}">Marcar verificado</button>` : doc.estado === "verificado" ? '<span class="application-status">Verificado</span>' : ""}</li>`).join("");
    const controls = canReview ? `<label>Resultado de revisión <select class="application-state"><option value="en_revision">Mantener en revisión</option><option value="requiere_cambios">Devolver al estudiante para correcciones</option><option value="pendiente_aprobacion">Enviar al Admin Senior</option></select></label>
        <label>Observaciones <textarea class="application-notes" rows="2">${escapeHtml(row.observaciones_admin || "")}</textarea></label>
        <button type="button" class="boton-primario save-application">Guardar revisión</button>`
        : canDecide ? `<label>Decisión del Admin Senior <select class="application-state"><option value="" disabled selected>Seleccione una decisión</option><option value="aprobada">Aprobar beca</option><option value="rechazada">Rechazar solicitud</option></select></label>
        <label>Observaciones <textarea class="application-notes" rows="2">${escapeHtml(row.observaciones_admin || "")}</textarea></label>
        <button type="button" class="boton-primario save-application">Registrar decisión</button>`
        : canReassignJunior ? (
            '<div class="junior-reassignment">' +
            '<label>' + (unassigned ? "Asignar a un Junior" : "Reasignar a otro Junior") + '<select class="junior-reassignment-select" ' + (replacementReviewers.length ? "required" : "disabled") + '>' +
            '<option value="" disabled selected>Seleccione un Junior disponible</option>' + replacementOptions +
            '</select></label>' +
            '<label>Motivo (opcional)<input type="text" maxlength="500" class="junior-reassignment-reason" placeholder="Ej. redistribucion de carga"></label>' +
            '<p class="junior-work-eligibility">' + (replacementReviewers.length ? "Puedes elegir a cualquier Junior; los que están de vacaciones no aparecen." : "No hay Juniors disponibles: todos están de vacaciones.") + '</p>' +
            '<button type="button" class="' + (unassigned ? "boton-primario" : "boton-secundario") + ' reassign-junior-application" ' + (replacementReviewers.length ? "" : "disabled") + '>' + (unassigned ? "Asignar" : "Reasignar") + '</button>' +
            '</div>'
        )
        : "<p><strong>Estado:</strong> " + escapeHtml(labels[row.estado] || row.estado) + "</p>";
    const profileFields = [
        ["Nombre completo", `${student.nombre || ""} ${student.apellido || ""}`.trim()],
        ["Cédula", student.cedula],
        ["Correo", student.correo],
        ["Teléfono", student.telefono],
        ["Provincia", provinceLabels[student.provincia] || student.provincia],
        ["Centro educativo", student.centro_educativo || student.universidad],
        ["Nivel educativo", student.nivel_educativo],
        ["Carrera", student.carrera],
    ].filter(([, value]) => value);
    const studentProfile = `<details class="junior-request-profile"><summary>Ver perfil del estudiante</summary><dl>${profileFields.map(([label, value]) => `<div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd></div>`).join("")}</dl></details>`;
    return `<article class="application-card" data-app="${Number(row.id)}"><div><h3>Solicitud #${Number(row.id)} · ${escapeHtml(labelProgram(row.programa_solicitado))}</h3>
        <p><strong>${escapeHtml(student.nombre || "")} ${escapeHtml(student.apellido || "")}</strong> · ${escapeHtml(student.cedula || "")}</p>
        <p>${escapeHtml(student.correo || "")} · Presentada: ${escapeHtml(row.fecha_solicitud || "")}</p>
        ${api.getRole() === "admin_junior" ? studentProfile : ""}
        ${row.estado === "en_revision" ? `<p><strong>Junior asignado:</strong> ${row.junior_asignado ? escapeHtml(row.junior_asignado.nombre_completo || row.junior_asignado.usuario) : "Sin asignar: un Senior debe asignarla a un Junior."}</p>` : ""}
        ${row.estado === "pendiente_aprobacion" ? "<p><strong>Decisión:</strong> pendiente; cualquier administrador Senior puede aprobarla o rechazarla.</p>" : ""}
        <p><strong>Centro:</strong> ${escapeHtml(student.centro_atencion || "Sin centro asignado")}</p>
        <div><strong>Documentos:</strong>${documentList ? `<ul class="application-document-list">${documentList}</ul>` : " ninguno"}</div>
        ${controls}<span class="application-feedback" aria-live="polite"></span></div></article>`;
}

document.addEventListener("click", async (event) => {
    const manualReassignButton = event.target.closest(".reassign-junior-application");
    if (manualReassignButton) {
        const card = manualReassignButton.closest("[data-app]");
        const feedback = document.querySelector("#admin-application-message");
        const reviewerId = Number(card.querySelector(".junior-reassignment-select").value);
        if (!reviewerId) {
            card.querySelector(".application-feedback").innerHTML = showMessage("Selecciona un Junior disponible.");
            return;
        }

        manualReassignButton.disabled = true;
        try {
            const result = await api.reasignarJunior(
                Number(card.dataset.app),
                reviewerId,
                card.querySelector(".junior-reassignment-reason").value
            );
            await renderStudentPortal(document.querySelector("#view-content"), true);
            feedback.innerHTML = showMessage(result.mensaje, "exito");
        } catch (error) {
            await renderStudentPortal(document.querySelector("#view-content"), true);
            feedback.innerHTML = showMessage(error.message);
        }
        return;
    }

    const openDocument = event.target.closest(".open-application-document");
    if (openDocument) {
        openDocument.disabled = true;
        try { await api.abrirDocumento(Number(openDocument.dataset.documentId)); }
        catch (error) { openDocument.insertAdjacentHTML("afterend", showMessage(error.message)); }
        finally { openDocument.disabled = false; }
        return;
    }
    const verifyDocument = event.target.closest(".verify-application-document");
    if (verifyDocument) {
        verifyDocument.disabled = true;
        try {
            await api.verificarDocumento(Number(verifyDocument.dataset.documentId));
            verifyDocument.replaceWith(Object.assign(document.createElement("span"), { className: "application-status", textContent: "Verificado" }));
        } catch (error) {
            verifyDocument.insertAdjacentHTML("afterend", showMessage(error.message));
            verifyDocument.disabled = false;
        }
        return;
    }
    const infoButton = event.target.closest("[data-info-toggle]");
    if (infoButton) {
        const details = document.getElementById(infoButton.dataset.infoToggle);
        const expanded = infoButton.getAttribute("aria-expanded") === "true";
        infoButton.setAttribute("aria-expanded", String(!expanded));
        details.hidden = expanded;
        infoButton.textContent = expanded ? "Información" : "Ocultar información";
        return;
    }
    const button = event.target.closest(".save-application");
    if (!button) return;
    const card = button.closest("[data-app]");
    const feedback = card.querySelector(".application-feedback");
    const nextState = card.querySelector(".application-state").value;
    if (!nextState) {
        feedback.innerHTML = showMessage("Seleccione el resultado de la revisión.");
        return;
    }
    button.disabled = true;
    try {
        const result = await api.actualizarSolicitud(Number(card.dataset.app), nextState,
            card.querySelector(".application-notes").value);
        feedback.innerHTML = showMessage(nextState === "pendiente_aprobacion" ? "Solicitud enviada a los administradores Senior para su decisión." : nextState === "requiere_cambios" ? "Solicitud devuelta al estudiante para correcciones." : nextState === "aprobada" ? "Beca aprobada." : nextState === "rechazada" ? "Solicitud rechazada." : "Revisión guardada.", "exito");
        card.querySelectorAll("select, textarea, button").forEach((control) => { control.disabled = true; });
    } catch (error) { feedback.innerHTML = showMessage(error.message); }
    finally { button.disabled = false; }
});
