// Reglas de la política vigente (pantalla "Políticas y reglas" del Senior).
// app.js las carga al abrir la página; los módulos que las importan ven el
// valor actualizado (las exportaciones de ES modules son "vivas").
export let MAX_UPLOAD_MB = window.APP_CONFIG?.maxUploadMb ?? 4;
export let MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024;
export let ANIOS_RESIDENCIA = 11;
export let POLITICA = null;

export function aplicarPolitica(politica) {
    POLITICA = politica;
    const valores = politica?.valores || {};
    if (Number.isInteger(valores.max_archivo_mb)) {
        MAX_UPLOAD_MB = valores.max_archivo_mb;
        MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024;
    }
    if (Number.isInteger(valores.anios_residencia_minimos)) ANIOS_RESIDENCIA = valores.anios_residencia_minimos;
}

// Formato de dinero en balboas.
export function balboas(valor) {
    const numero = Number(valor || 0);
    return "B/. " + numero.toLocaleString("es-PA", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

// Fechas en hora de Panamá y en formato claro ("28 nov 2026, 2:15 p. m.").
// - "2026-10-31" (sin hora) es una fecha del calendario: no se mueve de día.
// - "2026-10-31T19:21:00" (sin zona) viene del servidor en hora universal.
export function fechaCorta(valor, conHora = false) {
    if (!valor) return "";
    const texto = String(valor);
    let fecha;
    if (/^\d{4}-\d{2}-\d{2}$/.test(texto)) {
        const [anio, mes, dia] = texto.split("-").map(Number);
        fecha = new Date(Date.UTC(anio, mes - 1, dia, 12));
        conHora = false;
    } else {
        const sinZona = /T\d{2}:\d{2}/.test(texto) && !/(Z|[+-]\d{2}:?\d{2})$/i.test(texto);
        fecha = new Date(sinZona ? `${texto}Z` : texto);
    }
    if (Number.isNaN(fecha.getTime())) return texto;
    return fecha.toLocaleString("es-PA", {
        day: "numeric", month: "short", year: "numeric", timeZone: "America/Panama",
        ...(conHora ? { hour: "numeric", minute: "2-digit" } : {}),
    });
}

// Las plantillas HTML se piden una vez por pestaña y luego salen de memoria.
const plantillas = new Map();
export function loadView(path) {
    if (!plantillas.has(path)) {
        plantillas.set(path, fetch(path).then((response) => {
            if (!response.ok) throw new Error("No se pudo cargar la pantalla.");
            return response.text();
        }).catch((error) => {
            plantillas.delete(path);
            throw error;
        }));
    }
    return plantillas.get(path);
}

export function escapeHtml(value) {
    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

export function showMessage(message, type = "error") {
    return `<p class="mensaje-${type}" role="alert">${escapeHtml(message)}</p>`;
}

// Primera opción de un menú: texto guía que no se puede elegir ("Seleccione…").
export function opcionGuia(texto) {
    const option = new Option(texto, "", true, true);
    option.disabled = true;
    return option;
}

// ---------------------------------------------------------------------------
// Avisos visibles y botones "Enviando…" (se instalan una vez desde app.js).
//
// - Todo mensaje .mensaje-exito / .mensaje-error que aparezca en la página se
//   repite en una notificación flotante y, si quedó fuera de la vista, la página
//   se desplaza hasta él. Así el usuario siempre sabe si su envío funcionó.
// - Al enviar un formulario o pulsar un botón que llama a la API, ese botón se
//   desactiva y dice "Enviando…" hasta que terminan las peticiones.
// ---------------------------------------------------------------------------
const TEXTO_OCUPADO_FORM = "Enviando…";
const TEXTO_OCUPADO_BOTON = "Procesando…";

let ultimoAviso = { texto: "", momento: 0 };

export function mostrarAviso(texto, tipo = "exito") {
    const ahora = Date.now();
    if (!texto || (texto === ultimoAviso.texto && ahora - ultimoAviso.momento < 1500)) return;
    ultimoAviso = { texto, momento: ahora };
    let zona = document.querySelector("#avisos-flotantes");
    if (!zona) {
        zona = document.createElement("div");
        zona.id = "avisos-flotantes";
        zona.className = "avisos-flotantes";
        zona.setAttribute("aria-live", "polite");
        document.body.append(zona);
    }
    const aviso = document.createElement("div");
    aviso.className = `aviso-flotante aviso-${tipo === "error" ? "error" : "exito"}`;
    aviso.setAttribute("role", tipo === "error" ? "alert" : "status");
    aviso.innerHTML = `<span>${escapeHtml(texto)}</span><button type="button" aria-label="Cerrar aviso">&times;</button>`;
    aviso.querySelector("button").addEventListener("click", () => aviso.remove());
    zona.append(aviso);
    window.setTimeout(() => aviso.remove(), tipo === "error" ? 9000 : 6000);
}

function fueraDeVista(elemento) {
    const caja = elemento.getBoundingClientRect();
    return caja.bottom < 0 || caja.top > window.innerHeight;
}

function revisarMensaje(nodo) {
    if (!(nodo instanceof HTMLElement) || nodo.closest("#avisos-flotantes")) return;
    const mensajes = nodo.matches(".mensaje-exito, .mensaje-error")
        ? [nodo] : [...nodo.querySelectorAll(".mensaje-exito, .mensaje-error")];
    for (const mensaje of mensajes) {
        mostrarAviso(mensaje.textContent.trim(), mensaje.classList.contains("mensaje-error") ? "error" : "exito");
        if (fueraDeVista(mensaje)) mensaje.scrollIntoView({ behavior: "smooth", block: "center" });
    }
}

// Los textos de las pantallas muestran los valores de la política vigente.
function rellenarReglas(nodo) {
    if (!(nodo instanceof HTMLElement)) return;
    nodo.querySelectorAll("[data-anios-residencia]").forEach((el) => { el.textContent = ANIOS_RESIDENCIA; });
    nodo.querySelectorAll("[data-max-mb]").forEach((el) => { el.textContent = MAX_UPLOAD_MB; });
    nodo.querySelectorAll("[data-min-residencia]").forEach((el) => {
        el.min = ANIOS_RESIDENCIA;
        el.placeholder = `Mínimo ${ANIOS_RESIDENCIA} años`;
    });
}

let disparador = null;
const ocupados = new Set();
let liberar = null;

// El estado "desactivado" se toma al momento del clic: si la pantalla desactiva
// el botón por su cuenta antes de llamar a la API, al final vuelve a quedar usable.
function marcarOcupado(boton, deshabilitadoAlClic) {
    if (!boton || ocupados.has(boton) || boton.dataset.sinEspera !== undefined) return;
    boton.dataset.textoOriginal = boton.innerHTML;
    boton.dataset.deshabilitadoAntes = String(deshabilitadoAlClic);
    boton.textContent = boton.type === "submit" ? TEXTO_OCUPADO_FORM : TEXTO_OCUPADO_BOTON;
    boton.disabled = true;
    boton.setAttribute("aria-busy", "true");
    ocupados.add(boton);
}

function liberarBotones() {
    for (const boton of ocupados) {
        if (boton.isConnected) {
            boton.innerHTML = boton.dataset.textoOriginal;
            boton.disabled = boton.dataset.deshabilitadoAntes === "true";
            boton.removeAttribute("aria-busy");
        }
        delete boton.dataset.textoOriginal;
        delete boton.dataset.deshabilitadoAntes;
    }
    ocupados.clear();
}

export function instalarAvisos() {
    if (window.__avisosInstalados) return;
    window.__avisosInstalados = true;
    new MutationObserver((cambios) => {
        for (const cambio of cambios) {
            cambio.addedNodes.forEach(revisarMensaje);
            cambio.addedNodes.forEach(rellenarReglas);
        }
    }).observe(document.body, { childList: true, subtree: true });

    document.addEventListener("submit", (event) => {
        const boton = event.submitter || event.target.querySelector('button[type="submit"], button:not([type])');
        disparador = { boton, momento: Date.now(), deshabilitado: Boolean(boton?.disabled) };
    }, true);
    document.addEventListener("click", (event) => {
        const boton = event.target.closest("button");
        if (boton && boton.type !== "submit") disparador = { boton, momento: Date.now(), deshabilitado: boton.disabled };
    }, true);

    // Si una petición empieza justo después del clic o envío, ese botón queda "ocupado".
    window.addEventListener("api-ocupada", () => {
        window.clearTimeout(liberar);
        if (disparador && Date.now() - disparador.momento < 1500) marcarOcupado(disparador.boton, disparador.deshabilitado);
    });
    // Se libera cuando no queda ninguna petición; la pausa cubre pasos encadenados
    // (por ejemplo, guardar el borrador y luego subir cada archivo).
    window.addEventListener("api-libre", (event) => {
        if (event.detail > 0) return;
        window.clearTimeout(liberar);
        liberar = window.setTimeout(() => {
            liberarBotones();
            disparador = null;
        }, 300);
    });
}
