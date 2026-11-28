// Pantallas del Admin Senior: Indicadores, Políticas y reglas, Alertas de duplicados.
import { api } from "./api.js";
import { aplicarPolitica, balboas, escapeHtml, fechaCorta, showMessage } from "./ui.js";

// --- Gráfico de barras horizontales (una sola serie, valor escrito al lado) ---

function barras(titulo, filas, { formato = (v) => String(v), nota = "" } = {}) {
    const maximo = Math.max(1, ...filas.map((f) => f.valor));
    const cuerpo = filas.length
        ? filas.map((f) => {
            const ancho = f.valor ? Math.max(2, Math.round((f.valor / maximo) * 100)) : 0;
            const texto = `${f.nombre}: ${formato(f.valor)}${f.extra ? ` (${f.extra})` : ""}`;
            return `<div class="barra-fila" tabindex="0" data-tooltip="${escapeHtml(texto)}" aria-label="${escapeHtml(texto)}">
                <span class="barra-nombre">${escapeHtml(f.nombre)}${f.extra ? ` <small>${escapeHtml(f.extra)}</small>` : ""}</span>
                <span class="barra-pista"><span class="barra-relleno" style="width:${ancho}%"></span></span>
                <span class="barra-valor">${escapeHtml(formato(f.valor))}</span>
            </div>`;
        }).join("")
        : '<p class="indicador-vacio">Sin datos todavía.</p>';
    const tabla = filas.length
        ? `<details class="indicador-tabla"><summary>Ver como tabla</summary><table><thead><tr><th>Categoría</th><th>Valor</th></tr></thead><tbody>${filas.map((f) => `<tr><td>${escapeHtml(f.nombre)}</td><td>${escapeHtml(formato(f.valor))}</td></tr>`).join("")}</tbody></table></details>`
        : "";
    return `<section class="indicador-grafico"><h3>${escapeHtml(titulo)}</h3>${nota ? `<p class="indicador-nota">${escapeHtml(nota)}</p>` : ""}<div class="barras">${cuerpo}</div>${tabla}</section>`;
}

function tarjeta(etiqueta, valor, detalle = "") {
    return `<article class="kpi"><span class="kpi-etiqueta">${escapeHtml(etiqueta)}</span><strong class="kpi-valor">${escapeHtml(valor)}</strong>${detalle ? `<span class="kpi-detalle">${escapeHtml(detalle)}</span>` : ""}</article>`;
}

function duracion(horas) {
    if (horas == null) return "Sin datos";
    if (horas < 48) return `${horas.toLocaleString("es-PA", { maximumFractionDigits: 1 })} h`;
    return `${(horas / 24).toLocaleString("es-PA", { maximumFractionDigits: 1 })} días`;
}

export async function renderIndicadores(container) {
    container.innerHTML = '<section class="gobierno-page"><div class="encabezado-pagina"><h2>Indicadores del sistema</h2><p>Cómo avanza la revisión, cuánto se paga y qué errores detiene el sistema antes de que lleguen al estudiante.</p></div><div id="indicadores-contenido"><p>Cargando indicadores...</p></div></section>';
    const destino = container.querySelector("#indicadores-contenido");
    try {
        const d = await api.indicadores();
        const recibidas = d.solicitudes_por_estado.filter((e) => e.estado !== "borrador").reduce((s, e) => s + e.cantidad, 0);
        destino.innerHTML = `
            <div class="kpis">
                ${tarjeta("Solicitudes recibidas", recibidas.toLocaleString("es-PA"), `${d.sin_asignar} sin asignar`)}
                ${tarjeta("Tiempo promedio hasta la decisión", duracion(d.tiempo_promedio_decision_horas), `${d.solicitudes_decididas} solicitudes decididas`)}
                ${tarjeta("Pagos realizados", d.pagos.realizados.toLocaleString("es-PA"), balboas(d.pagos.monto_pagado))}
                ${tarjeta("Pagos bloqueados por el sistema", d.pagos.bloqueados.toLocaleString("es-PA"), "errores evitados antes de pagar")}
                ${tarjeta("Posibles duplicados", d.duplicados.pendientes.toLocaleString("es-PA"), `por revisar · ${d.duplicados.revisadas + d.duplicados.descartadas} ya revisados`)}
                ${tarjeta("Política vigente", `v${d.politica.version}`, d.politica.fecha ? `desde ${fechaCorta(d.politica.fecha)}` : "")}
            </div>
            <div class="indicadores-graficos">
                ${barras("Solicitudes por estado", d.solicitudes_por_estado.filter((e) => e.estado !== "borrador").map((e) => ({ nombre: e.nombre, valor: e.cantidad })))}
                ${barras("Carga de trabajo por Junior", d.carga_junior.map((j) => ({ nombre: j.nombre, valor: j.abiertas, extra: j.en_vacaciones ? "de vacaciones" : "" })), { nota: "Solicitudes en revisión asignadas a cada uno." })}
                ${barras("Pagos bloqueados por motivo", d.pagos.bloqueos_por_motivo.map((m) => ({ nombre: m.nombre, valor: m.cantidad })), { nota: "Cada intento puede tener más de un motivo." })}
                ${barras("Posibles duplicados por tipo", d.duplicados.por_tipo.map((t) => ({ nombre: t.nombre, valor: t.cantidad })))}
            </div>
            <p class="indicador-nota">Tiempo promedio hasta la asignación a un Junior: ${escapeHtml(duracion(d.tiempo_promedio_asignacion_horas))}. Pagos pendientes: ${d.pagos.pendientes}; fallidos: ${d.pagos.fallidos}.</p>`;
    } catch (error) {
        destino.innerHTML = showMessage(error.message);
    }
}

// --- Políticas y reglas ---------------------------------------------------

export async function renderPoliticas(container) {
    container.innerHTML = '<section class="gobierno-page"><div class="encabezado-pagina"><h2>Políticas y reglas</h2><p>Cambia aquí las reglas del programa sin tocar el código. Cada cambio crea una versión nueva y las validaciones del sistema la aplican de inmediato.</p></div><div id="politica-mensaje" aria-live="polite"></div><div id="politica-contenido"><p>Cargando política vigente...</p></div></section>';
    const destino = container.querySelector("#politica-contenido");
    const mensaje = container.querySelector("#politica-mensaje");

    async function cargar() {
        const [vigente, historial] = await Promise.all([api.politicaVigente(), api.historialPoliticas()]);
        aplicarPolitica(vigente);
        const v = vigente.valores;
        const montos = vigente.programas.map((p) => `<label class="politica-monto"><span>${escapeHtml(p.nombre)}</span><span class="campo-moneda">B/.<input type="number" name="monto" data-programa="${escapeHtml(p.id)}" min="0.01" step="0.01" value="${escapeHtml(v.montos[p.id])}" required></span></label>`).join("");
        const documentos = vigente.programas.map((p) => {
            const elegidos = new Set(v.documentos_por_programa[p.id] || []);
            return `<details class="politica-docs"><summary>${escapeHtml(p.nombre)} <small>(${elegidos.size} documentos)</small></summary><div class="politica-docs-lista">${vigente.documentos.filter((d) => d !== "Certificación bancaria").map((d) => `<label><input type="checkbox" data-doc-programa="${escapeHtml(p.id)}" value="${escapeHtml(d)}" ${elegidos.has(d) ? "checked" : ""} ${d === "Identificación del estudiante" ? "disabled" : ""}> ${escapeHtml(d)}</label>`).join("")}</div></details>`;
        }).join("");
        destino.innerHTML = `
            <p class="politica-vigente"><span class="application-status status-aprobada">Vigente: v${vigente.version}</span> desde ${escapeHtml(fechaCorta(vigente.creada_en, true))} · por ${escapeHtml(vigente.creada_por)} · ${escapeHtml(vigente.motivo || "")}</p>
            <form id="politica-form" class="tarjeta-formulario politica-form" novalidate>
                <h3>Reglas generales</h3>
                <div class="fila-campos">
                    <label class="grupo-campo">Años mínimos de residencia para extranjeros (prefijo E)<input type="number" name="anios_residencia_minimos" min="0" max="50" step="1" value="${Number(v.anios_residencia_minimos)}" required></label>
                    <label class="grupo-campo">Límite de tamaño por archivo (MB)<input type="number" name="max_archivo_mb" min="1" max="4" step="1" value="${Number(v.max_archivo_mb)}" required><small>Máximo 4 MB: Vercel no acepta envíos de más de 4.5 MB.</small></label>
                    <label class="grupo-campo">Periodicidad de pago<select name="periodicidad_pago">${Object.entries(vigente.periodicidades).map(([clave, nombre]) => `<option value="${clave}" ${clave === v.periodicidad_pago ? "selected" : ""}>${escapeHtml(nombre)}</option>`).join("")}</select><small>Define el periodo de cada pago; solo se permite un pago por beca y periodo.</small></label>
                </div>
                <h3>Monto de cada pago por programa</h3>
                <div class="politica-montos">${montos}</div>
                <h3>Documentos requeridos por programa</h3>
                <p class="indicador-nota">Además de estos, el sistema pide siempre los que dependen del estudiante: identificación del representante si es menor de edad, certificación migratoria si es extranjero, boletín o créditos según su nivel y formulario de discapacidad si aplica.</p>
                <div class="politica-docs-grupo">${documentos}</div>
                <label class="grupo-campo">Motivo del cambio (obligatorio)<textarea name="motivo" rows="2" maxlength="500" required placeholder="Ej. Resolución N.° 45 de 2026 que ajusta el monto de PASE-U"></textarea></label>
                <button type="submit" class="boton-primario">Guardar nueva versión</button>
            </form>
            <section class="politica-historial"><h3>Historial de versiones</h3>${historial.map((h) => `
                <article class="application-card politica-version"><h4>Versión ${Number(h.version)} <small>${escapeHtml(fechaCorta(h.creada_en, true))} · ${escapeHtml(h.creada_por)}</small></h4><p>${escapeHtml(h.motivo || "")}</p>${h.cambios.length ? `<div class="tabla-scroll"><table class="politica-cambios"><thead><tr><th>Regla</th><th>Antes</th><th>Ahora</th></tr></thead><tbody>${h.cambios.map((c) => `<tr><td>${escapeHtml(c.etiqueta)}</td><td>${escapeHtml(c.anterior ?? "—")}</td><td><strong>${escapeHtml(c.nuevo)}</strong></td></tr>`).join("")}</tbody></table></div>` : "<p>Valores iniciales del sistema.</p>"}</article>`).join("")}</section>`;
        const form = destino.querySelector("#politica-form");
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            const valores = {
                montos: Object.fromEntries([...form.querySelectorAll("[data-programa]")].map((i) => [i.dataset.programa, i.value])),
                anios_residencia_minimos: Number(form.elements.anios_residencia_minimos.value),
                max_archivo_mb: Number(form.elements.max_archivo_mb.value),
                periodicidad_pago: form.elements.periodicidad_pago.value,
                documentos_por_programa: Object.fromEntries(vigente.programas.map((p) => [p.id,
                    ["Identificación del estudiante", ...[...form.querySelectorAll(`[data-doc-programa="${p.id}"]:checked:not(:disabled)`)].map((c) => c.value)]])),
            };
            try {
                const resultado = await api.cambiarPolitica(valores, form.elements.motivo.value);
                await cargar();
                mensaje.innerHTML = showMessage(resultado.mensaje, "exito");
            } catch (error) {
                mensaje.innerHTML = showMessage(error.message);
            }
        });
    }
    try { await cargar(); } catch (error) { destino.innerHTML = showMessage(error.message); }
}

// --- Alertas de duplicados ------------------------------------------------

const ESTADO_ALERTA = { pendiente: "Pendiente", revisada: "Revisada", descartada: "Descartada" };

export async function renderDuplicados(container) {
    container.innerHTML = `<section class="gobierno-page">
        <div class="encabezado-pagina"><h2>Alertas de duplicados</h2><p>El sistema compara automáticamente cuentas bancarias, teléfonos y nombres con fecha de nacimiento. La cédula y el correo ya no pueden repetirse.</p></div>
        <div class="certificaciones-filtro" role="group" aria-label="Filtrar alertas">
            ${Object.entries({ pendiente: "Pendientes", revisada: "Revisadas", descartada: "Descartadas", todas: "Todas" }).map(([clave, nombre], i) => `<button type="button" class="${i ? "boton-secundario" : "boton-primario"}" data-filtro="${clave}">${nombre}</button>`).join("")}
            <button type="button" class="boton-secundario" data-analizar>Analizar ahora</button>
        </div>
        <div id="duplicados-mensaje" aria-live="polite"></div>
        <div id="duplicados-lista"><p>Cargando alertas...</p></div></section>`;
    let filtro = "pendiente";
    const lista = container.querySelector("#duplicados-lista");
    const mensaje = container.querySelector("#duplicados-mensaje");
    async function cargar() {
        try {
            const alertas = await api.alertasDuplicado(filtro);
            lista.innerHTML = alertas.length ? alertas.map((a) => `
                <article class="application-card alerta-duplicado" data-alerta="${Number(a.id)}">
                    <h3>${escapeHtml(a.tipo_nombre)} <span class="application-status estado-alerta-${escapeHtml(a.estado)}">${escapeHtml(ESTADO_ALERTA[a.estado] || a.estado)}</span></h3>
                    <p><strong>Dato repetido:</strong> ${escapeHtml(a.dato)} · detectada ${escapeHtml(fechaCorta(a.detectada_en, true))}</p>
                    <ul class="alerta-estudiantes">${a.estudiantes.map((e) => `<li><strong>${escapeHtml(e.nombre)}</strong> · ${escapeHtml(e.cedula)} · ${escapeHtml(e.correo || "")}</li>`).join("")}</ul>
                    ${a.estado === "pendiente" ? `<label>Nota de revisión (obligatoria)<textarea data-nota rows="2" maxlength="500" placeholder="Ej. Verificado: son hermanos que comparten el teléfono de la casa"></textarea></label>
                    <div class="certificado-acciones"><button type="button" class="boton-primario" data-revisar="revisada">Marcar como revisada</button><button type="button" class="boton-secundario" data-revisar="descartada">Descartar (no es duplicado)</button></div>`
                    : `<p><strong>${escapeHtml(ESTADO_ALERTA[a.estado])} por:</strong> ${escapeHtml(a.revisado_por || "")} · ${escapeHtml(fechaCorta(a.revisado_en, true))}</p><p><strong>Nota:</strong> ${escapeHtml(a.nota || "")}</p>`}
                </article>`).join("")
                : `<div class="junior-work-empty"><h3>No hay alertas ${filtro === "todas" ? "" : escapeHtml((ESTADO_ALERTA[filtro] || "").toLowerCase() + "s")}</h3><p>Las coincidencias aparecen aquí apenas se registran o actualizan los datos.</p></div>`;
        } catch (error) { lista.innerHTML = showMessage(error.message); }
    }
    container.addEventListener("click", async (event) => {
        const boton = event.target.closest("[data-filtro]");
        if (boton) {
            filtro = boton.dataset.filtro;
            container.querySelectorAll("[data-filtro]").forEach((b) => { b.className = b === boton ? "boton-primario" : "boton-secundario"; });
            mensaje.innerHTML = "";
            await cargar();
            return;
        }
        if (event.target.closest("[data-analizar]")) {
            try { mensaje.innerHTML = showMessage((await api.analizarDuplicados()).mensaje, "exito"); await cargar(); }
            catch (error) { mensaje.innerHTML = showMessage(error.message); }
            return;
        }
        const revisar = event.target.closest("[data-revisar]");
        if (!revisar) return;
        const card = revisar.closest("[data-alerta]");
        const nota = card.querySelector("[data-nota]").value.trim();
        if (nota.length < 5) {
            card.querySelector("[data-nota]").focus();
            mensaje.innerHTML = showMessage("Escribe en la nota qué revisaste (al menos 5 caracteres).");
            return;
        }
        try {
            const resultado = await api.revisarAlerta(Number(card.dataset.alerta), revisar.dataset.revisar, nota);
            mensaje.innerHTML = showMessage(resultado.mensaje, "exito");
            await cargar();
        } catch (error) { mensaje.innerHTML = showMessage(error.message); }
    });
    await cargar();
}

// --- Transparencia en el portal público (sin iniciar sesión) --------------

export async function renderTransparenciaPublica() {
    const destino = document.querySelector("#transparencia-cifras");
    if (!destino) return;
    try {
        const t = await api.transparencia();
        destino.innerHTML = [
            tarjeta("Solicitudes recibidas", t.solicitudes_recibidas.toLocaleString("es-PA")),
            tarjeta("Becas aprobadas", t.becas_aprobadas.toLocaleString("es-PA"), `${t.becas_activas} becas activas`),
            tarjeta("Pagos realizados", t.pagos_realizados.toLocaleString("es-PA")),
            tarjeta("Monto total pagado", balboas(t.monto_total_pagado)),
        ].join("");
        const programas = t.aprobadas_por_programa.slice(0, 3).map((p) => `${p.programa} (${p.cantidad})`).join(", ");
        document.querySelector("#transparencia-nota").textContent =
            `Reglas vigentes: política v${t.politica_version}${t.politica_fecha ? ` del ${fechaCorta(t.politica_fecha)}` : ""}.`
            + (programas ? ` Programas con más becas aprobadas: ${programas}.` : "")
            + ` Actualizado: ${fechaCorta(t.actualizado, true)}.`;
    } catch {
        destino.innerHTML = "<p>Las cifras no están disponibles en este momento.</p>";
    }
}
