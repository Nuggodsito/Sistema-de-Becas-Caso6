// Centro de notificaciones (campanita) para estudiantes y administradores.
import { api } from "./api.js";
import { escapeHtml, fechaCorta } from "./ui.js";

let temporizador = null;

const CAMPANA = `
    <div class="campana" id="campana">
        <button type="button" class="campana-boton" id="campana-boton" aria-haspopup="true" aria-expanded="false" aria-controls="campana-panel" data-sin-espera>
            <span aria-hidden="true">&#128276;</span><span class="visually-hidden">Notificaciones</span>
            <span class="campana-contador" id="campana-contador" hidden>0</span>
        </button>
        <div class="campana-panel" id="campana-panel" hidden>
            <div class="campana-encabezado"><strong>Notificaciones</strong><button type="button" class="campana-leer" id="campana-leer" data-sin-espera>Marcar todas como leídas</button></div>
            <ul class="campana-lista" id="campana-lista"><li class="campana-vacia">Cargando…</li></ul>
        </div>
    </div>`;

async function actualizar() {
    const contador = document.querySelector("#campana-contador");
    const lista = document.querySelector("#campana-lista");
    if (!contador || !lista || !api.getToken()) return;
    try {
        const datos = await api.notificaciones();
        contador.hidden = datos.no_leidas === 0;
        contador.textContent = datos.no_leidas > 9 ? "9+" : String(datos.no_leidas);
        document.querySelector("#campana-boton")?.setAttribute("aria-label",
            `Notificaciones: ${datos.no_leidas} sin leer`);
        lista.innerHTML = datos.notificaciones.length
            ? datos.notificaciones.map((n) => `<li><button type="button" class="campana-item ${n.leida ? "" : "no-leida"}" data-notificacion="${Number(n.id)}" data-enlace="${escapeHtml(n.enlace || "")}" data-sin-espera>
                <strong>${escapeHtml(n.titulo)}</strong><span>${escapeHtml(n.mensaje)}</span><small>${escapeHtml(fechaCorta(n.fecha, true))}</small></button></li>`).join("")
            : '<li class="campana-vacia">No tienes notificaciones.</li>';
    } catch {
        // Si falla, la campanita queda como estaba; se reintenta en el siguiente ciclo.
    }
}

export function iniciarCampana() {
    const topbar = document.querySelector(".panel-topbar");
    if (!topbar || document.querySelector("#campana")) return;
    topbar.insertAdjacentHTML("beforeend", CAMPANA);
    const boton = document.querySelector("#campana-boton");
    const panel = document.querySelector("#campana-panel");
    const cerrar = () => { panel.hidden = true; boton.setAttribute("aria-expanded", "false"); };
    boton.addEventListener("click", async () => {
        const abrir = panel.hidden;
        panel.hidden = !abrir;
        boton.setAttribute("aria-expanded", String(abrir));
        if (abrir) await actualizar();
    });
    document.addEventListener("click", (event) => {
        if (!event.target.closest("#campana")) cerrar();
    });
    document.addEventListener("keydown", (event) => { if (event.key === "Escape") cerrar(); });
    document.querySelector("#campana-leer").addEventListener("click", async () => {
        await api.marcarNotificacionesLeidas().catch(() => {});
        await actualizar();
    });
    document.querySelector("#campana-lista").addEventListener("click", async (event) => {
        const item = event.target.closest("[data-notificacion]");
        if (!item) return;
        await api.marcarNotificacionesLeidas([Number(item.dataset.notificacion)]).catch(() => {});
        cerrar();
        if (item.dataset.enlace) window.location.hash = item.dataset.enlace;
        await actualizar();
    });
    window.clearInterval(temporizador);
    temporizador = window.setInterval(() => {
        if (!document.querySelector("#campana")) { window.clearInterval(temporizador); return; }
        actualizar();
    }, 60000);
    actualizar();
}
