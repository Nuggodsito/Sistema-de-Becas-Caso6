import { api } from "./api.js";
import { showMessage } from "./ui.js";

export async function renderHome() {
    const content = document.querySelector("#home-content");
    try {
        const estudiantes = await api.listarEstudiantes();
        content.innerHTML = `
            <p>Conexión exitosa con la API.</p>
            <p>Estudiantes registrados: <strong>${estudiantes.length}</strong></p>`;
    } catch (error) {
        content.innerHTML = showMessage(error.message);
    }

    if (api.getRole() === "admin_senior") {
        content.insertAdjacentHTML("beforeend", `
            <section id="audit-panel" class="audit-panel" aria-labelledby="audit-title">
                <div class="audit-heading">
                    <div>
                        <p class="audit-eyebrow">TRAZABILIDAD INSTITUCIONAL</p>
                        <h2 id="audit-title">Auditoría de actividad</h2>
                        <p>Registro de solo lectura de los administradores de tu centro.</p>
                    </div>
                    <span class="audit-readonly">Solo lectura</span>
                </div>
                <form id="audit-filters" class="audit-filters">
                    <label>Administrador
                        <select name="administrador_id"><option value="">Todos</option></select>
                    </label>
                    <label>Acción
                        <select name="accion">
                            <option value="">Todas</option>
                            <option value="creacion">Creación</option>
                            <option value="edicion">Edición</option>
                            <option value="eliminacion">Eliminación</option>
                            <option value="aprobacion">Aprobación</option>
                            <option value="rechazo">Rechazo</option>
                            <option value="inicio_sesion">Inicio de sesión</option>
                        </select>
                    </label>
                    <label>Desde<input name="desde" type="date"></label>
                    <label>Hasta<input name="hasta" type="date"></label>
                    <label>Beneficiario
                        <input name="beneficiario" type="search" placeholder="Nombre o cédula">
                    </label>
                    <div class="audit-filter-actions">
                        <button class="boton-primario" type="submit">Filtrar</button>
                        <button class="boton-secundario" type="reset">Limpiar</button>
                    </div>
                </form>
                <p id="audit-message" class="audit-message" role="status">Cargando actividad...</p>
                <div class="audit-table-wrap">
                    <table class="audit-table">
                        <thead><tr>
                            <th>Fecha y hora</th><th>Administrador</th><th>Acción</th>
                            <th>Módulo y registro</th><th>Beneficiario</th><th>Contexto</th><th>Cambios</th>
                        </tr></thead>
                        <tbody id="audit-rows"></tbody>
                    </table>
                </div>
                <div class="audit-pagination">
                    <span id="audit-count"></span>
                    <div>
                        <button id="audit-previous" class="boton-secundario" type="button">Anterior</button>
                        <span id="audit-page"></span>
                        <button id="audit-next" class="boton-secundario" type="button">Siguiente</button>
                    </div>
                </div>
            </section>`);
        await renderAuditPanel(content.querySelector("#audit-panel"));
    }
}

const ACTION_LABELS = {
    creacion: "Creación",
    edicion: "Edición",
    eliminacion: "Eliminación",
    aprobacion: "Aprobación",
    rechazo: "Rechazo",
    inicio_sesion: "Inicio de sesión",
};

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (character) => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[character]);
}

function changesMarkup(record) {
    const previous = record.valores_anteriores || {};
    const next = record.valores_nuevos || {};
    const fields = [...new Set([...Object.keys(previous), ...Object.keys(next)])]
        .filter((field) => JSON.stringify(previous[field]) !== JSON.stringify(next[field]));
    if (!fields.length) return "<span>Sin cambios de campos</span>";
    return `<details class="audit-details">
        <summary>Ver ${fields.length} campo(s)</summary>
        <div class="audit-change-list">${fields.map((field) => `
            <div class="audit-change">
                <strong>${escapeHtml(field)}</strong>
                <span><b>Anterior:</b> ${escapeHtml(JSON.stringify(previous[field] ?? null))}</span>
                <span><b>Nuevo:</b> ${escapeHtml(JSON.stringify(next[field] ?? null))}</span>
            </div>`).join("")}</div>
    </details>`;
}

function auditRow(record) {
    const admin = record.administrador || {};
    const subject = record.registro || {};
    const beneficiary = record.beneficiario?.nombre || "—";
    const role = admin.rol === "senior" ? "Senior" : "Junior";
    const when = record.fecha ? new Date(record.fecha).toLocaleString("es-PA") : "—";
    return `<tr>
        <td>${escapeHtml(when)}</td>
        <td>${escapeHtml(admin.nombre || admin.usuario)}<small>${escapeHtml(role)} · ${escapeHtml(admin.usuario)}</small></td>
        <td><span class="audit-action audit-action-${escapeHtml(record.accion)}">${escapeHtml(ACTION_LABELS[record.accion] || record.accion)}</span></td>
        <td>${escapeHtml(record.modulo)}<small>${escapeHtml(subject.tipo)} #${escapeHtml(subject.id)}</small></td>
        <td>${escapeHtml(beneficiary)}</td>
        <td>${escapeHtml(record.direccion_ip || "IP no disponible")}<small>${escapeHtml(record.navegador || "Navegador no disponible")}</small></td>
        <td>${changesMarkup(record)}</td>
    </tr>`;
}

async function renderAuditPanel(panel) {
    const form = panel.querySelector("#audit-filters");
    const message = panel.querySelector("#audit-message");
    const tbody = panel.querySelector("#audit-rows");
    const count = panel.querySelector("#audit-count");
    const pageLabel = panel.querySelector("#audit-page");
    let page = 1;
    let totalPages = 1;
    let administratorOptionsLoaded = false;

    async function loadAudit(nextPage = 1) {
        page = nextPage;
        const filters = Object.fromEntries(new FormData(form));
        Object.assign(filters, { pagina: page, limite: 25 });
        message.textContent = "Cargando actividad...";
        try {
            const result = await api.listarAuditoria(filters);
            if (!administratorOptionsLoaded) {
                const select = form.elements.administrador_id;
                for (const administrator of result.administradores) {
                    const name = administrator.nombre || administrator.usuario;
                    select.add(new Option(`${name} (${administrator.rol})`, administrator.id));
                }
                administratorOptionsLoaded = true;
            }
            tbody.innerHTML = result.registros.map(auditRow).join("")
                || '<tr><td colspan="7">No hay acciones para los filtros seleccionados.</td></tr>';
            totalPages = Math.max(1, Math.ceil(result.total / result.limite));
            count.textContent = `${result.total} registro(s)`;
            pageLabel.textContent = `Página ${result.pagina} de ${totalPages}`;
            panel.querySelector("#audit-previous").disabled = page <= 1;
            panel.querySelector("#audit-next").disabled = page >= totalPages;
            message.textContent = "";
        } catch (error) {
            tbody.replaceChildren();
            count.textContent = "";
            pageLabel.textContent = "";
            message.innerHTML = showMessage(`No se pudo cargar la auditoría: ${error.message}`);
        }
    }

    form.addEventListener("submit", (event) => {
        event.preventDefault();
        loadAudit(1);
    });
    form.addEventListener("reset", () => window.setTimeout(() => loadAudit(1), 0));
    panel.querySelector("#audit-previous").addEventListener("click", () => loadAudit(page - 1));
    panel.querySelector("#audit-next").addEventListener("click", () => loadAudit(page + 1));
    await loadAudit();
}
