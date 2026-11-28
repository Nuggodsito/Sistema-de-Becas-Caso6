import { api } from "./api.js";
import { renderActiveAdmin, renderRegistroCuenta } from "./auth.js";
import { renderHome } from "./inicio.js";
import { renderStudents } from "./estudiantes.js";
import { renderRegister } from "./registrar-estudiante.js";
import { renderStudentPortal, renderStudentProfile } from "./portal-estudiante.js";
import { renderAdministradores } from "./administradores.js";
import { renderJuniorWork } from "./seguimiento-junior.js";
import { renderPayments } from "./pagos.js";
import { renderCertificaciones, renderCertificadoEstudiante } from "./certificaciones.js";
import { renderDuplicados, renderIndicadores, renderPoliticas, renderTransparenciaPublica } from "./gobierno.js";
import { iniciarCampana } from "./notificaciones.js";
import { renderStudentBankAccount } from "./cuenta-bancaria.js";
import { aplicarPolitica, instalarAvisos, loadView, showMessage } from "./ui.js";

const app = document.querySelector("#app");
instalarAvisos();

function navigate(view) {
    if (window.location.hash !== view) window.history.pushState(null, "", view);
    render(view);
}

// El marco del panel (menú, encabezado, aviso de vacaciones) se carga una sola
// vez por sesión; al cambiar de pantalla solo se reemplaza el contenido.
async function renderShell(role) {
    const shellKey = `${role}:${api.getUser()?.id ?? ""}`;
    if (app.dataset.shell === shellKey && document.querySelector("#view-content")) return;
    app.innerHTML = await loadView(role === "student" ? "views/shell-estudiante.html" : "views/shell.html");
    app.dataset.shell = shellKey;
    app.classList.remove("is-vacation-readonly");
    renderActiveAdmin();
    iniciarCampana();
    const paymentLink = document.querySelector("#senior-payments-link");
    if (paymentLink) paymentLink.hidden = api.getRole() !== "admin_senior";
    if (role !== "student") {
        // Sin await: la pantalla se muestra sin esperar esta consulta.
        const banner = document.querySelector("#availability-banner");
        api.miDisponibilidad().then((availability) => {
            if (availability.acceso_limitado) {
                app.classList.add("is-vacation-readonly");
                banner.textContent = availability.mensaje;
                banner.hidden = false;
            }
        }).catch((error) => {
            if (error.status === 403) {
                banner.textContent = error.message;
                banner.hidden = false;
            }
        });
    }
    document.querySelector("#logout-button").addEventListener("click", () => {
        api.clearSession();
        delete app.dataset.shell;
        navigate("#publico");
    });
}

async function renderPrivateView(view, role) {
    await renderShell(role);
    // Contenedor nuevo en cada pantalla: así no se acumulan los eventos de las
    // pantallas anteriores (el marco del panel se reutiliza).
    const previous = document.querySelector("#view-content");
    const content = previous.cloneNode(false);
    previous.replaceWith(content);
    if (role === "student") {
        const activeNav = view === "#perfil-estudiante" ? "profile" : view === "#solicitar" ? "apply" : view === "#cuenta-bancaria" ? "bank-account" : "home";
        updatePanelNavigation("student", activeNav, view);
        if (view === "#solicitar") {
            let applications;
            try {
                applications = await api.misSolicitudes();
            } catch (error) {
                content.innerHTML = `<h2>Solicitar beca</h2>${showMessage(`No se pudo consultar el estado de tus solicitudes: ${error.message}. Verifica que el backend esté encendido y vuelve a intentarlo.`)}`;
                return;
            }
            const latest = applications[0];
            if (latest && !["rechazada", "borrador", "requiere_cambios"].includes(latest.estado)) {
                content.innerHTML = '<div class="student-welcome"><h2>Tu solicitud está en proceso</h2><p>Solo puedes mantener una solicitud activa a la vez. Si el IFARHU la rechaza, podrás presentar otra solicitud.</p></div>';
                await renderStudentPortal(content);
                return;
            }
            content.innerHTML = await loadView("views/registrar-estudiante.html");
            await renderRegister(null, true);
        } else if (view === "#cuenta-bancaria") {
            await renderStudentBankAccount(content);
        } else if (view === "#perfil-estudiante") {
            content.innerHTML = '<div class="student-welcome"><h2>Mi perfil</h2><p>Cargando tus datos...</p></div>';
            await renderStudentProfile(content);
        } else {
            await renderStudentPortal(content);
            await renderCertificadoEstudiante(content);
        }
        return;
    }
    const solicitationMatch = view.match(/^#solicitudes(?:\/(\d+))?$/);
    const adminNav = view === "#estudiantes" ? "students"
        : view === "#registrar" || view.startsWith("#editar-estudiante/") ? "register"
        : solicitationMatch ? "applications"
        : view === "#administradores" ? "administrators"
        : view === "#revision-junior" ? "junior-work"
        : view === "#pagos" ? "payments"
        : view === "#certificaciones" ? "certificates"
        : view === "#indicadores" ? "indicators"
        : view === "#politicas" ? "policies"
        : view === "#duplicados" ? "duplicates" : "home";
    updatePanelNavigation("admin", adminNav, view);
    const editMatch = view.match(/^#editar-estudiante\/(\d+)$/);
    if (view === "#registrar" || editMatch) {
        content.innerHTML = await loadView("views/registrar-estudiante.html");
        await renderRegister(editMatch ? Number(editMatch[1]) : null);
    } else if (view === "#estudiantes") {
        content.innerHTML = await loadView("views/estudiantes.html");
        await renderStudents();
    } else if (solicitationMatch) {
        content.innerHTML = '<h2>Solicitudes de beca</h2><div id="admin-application-message" aria-live="polite"></div><div id="admin-applications">Cargando solicitudes...</div>';
        await renderStudentPortal(
            content,
            true,
            solicitationMatch[1] ? Number(solicitationMatch[1]) : null,
        );
    } else if (view === "#administradores" && role === "admin_senior") {
        content.innerHTML = await loadView("views/administradores.html");
        await renderAdministradores(content);
    } else if (view === "#revision-junior" && role === "admin_senior") {
        content.innerHTML = await loadView("views/seguimiento-junior.html");
        await renderJuniorWork(content);
    } else if (view === "#pagos" && role === "admin_senior") {
        await renderPayments(content);
    } else if (view === "#certificaciones") {
        await renderCertificaciones(content);
    } else if (view === "#indicadores" && role === "admin_senior") {
        await renderIndicadores(content);
    } else if (view === "#politicas" && role === "admin_senior") {
        await renderPoliticas(content);
    } else if (view === "#duplicados" && role === "admin_senior") {
        await renderDuplicados(content);
    } else {
        content.innerHTML = await loadView("views/inicio.html");
        await renderHome();
    }
}

function updatePanelNavigation(role, activeItem, view) {
    const links = document.querySelectorAll(role === "student" ? "[data-student-nav]" : "[data-admin-nav]");
    links.forEach((link) => {
        const active = link.dataset[role === "student" ? "studentNav" : "adminNav"] === activeItem;
        link.classList.toggle("active", active);
        if (active) link.setAttribute("aria-current", "page");
        else link.removeAttribute("aria-current");
    });
    const title = document.querySelector("#panel-page-title");
    if (title) {
        const titles = role === "student"
            ? { home: "Inicio", profile: "Mi perfil", apply: "Solicitar beca", "bank-account": "Cuenta bancaria" }
            : { home: "Resumen", students: "Estudiantes", register: "Registrar estudiante", applications: "Solicitudes", administrators: "Administradores", "junior-work": "Asignar solicitudes", payments: "Pagos simulados", certificates: "Certificaciones migratorias", indicators: "Indicadores", policies: "Políticas y reglas", duplicates: "Alertas de duplicados" };
        title.textContent = view.startsWith("#editar-estudiante/") ? "Actualizar estudiante" : titles[activeItem];
    }
}

async function render(view = window.location.hash || "#publico") {
    if (!api.getToken()) {
        if (view === "#login") {
            // Use the standalone login page at the repository root as the only login entry point.
            window.location.replace("/login.html");
            return;
        }
        delete app.dataset.shell;
        if (view === "#registro") return renderRegistroCuenta(app);
        app.innerHTML = await loadView("views/publico.html");
        renderTransparenciaPublica();
        // #noticias y #transparencia son secciones de la misma página.
        const seccion = ["#noticias", "#transparencia"].includes(view) ? document.querySelector(view) : null;
        seccion?.scrollIntoView({ behavior: "smooth", block: "start" });
        return;
    }
    const role = api.getRole();
    const allowed = role === "student" ? ["#portal-estudiante", "#perfil-estudiante", "#solicitar", "#cuenta-bancaria"]
        : ["#inicio", "#estudiantes", "#registrar", "#solicitudes", "#certificaciones", ...(role === "admin_senior" ? ["#administradores", "#revision-junior", "#pagos", "#indicadores", "#politicas", "#duplicados"] : [])];
    if (!allowed.includes(view)
        && !/^#solicitudes\/\d+$/.test(view)
        && !/^#editar-estudiante\/\d+$/.test(view)) {
        view = role === "student" ? "#portal-estudiante" : "#inicio";
        window.history.replaceState(null, "", view);
    }
    await renderPrivateView(view, role);
}

app.addEventListener("click", (event) => {
    const link = event.target.closest('a[href^="#"]');
    if (!link) return;
    const view = link.getAttribute("href");
    if (!["#publico", "#login", "#registro", "#inicio", "#estudiantes", "#registrar", "#solicitudes", "#administradores", "#revision-junior", "#pagos", "#certificaciones", "#indicadores", "#politicas", "#duplicados", "#portal-estudiante", "#perfil-estudiante", "#solicitar", "#cuenta-bancaria"].includes(view)
        && !/^#solicitudes\/\d+$/.test(view)
        && !/^#editar-estudiante\/\d+$/.test(view)) return;
    event.preventDefault();
    navigate(view);
});

// Solo hashchange: al cambiar el # el navegador dispara también popstate, y
// escuchar los dos dibujaba la pantalla dos veces (clics procesados doble).
window.addEventListener("hashchange", () => render());
window.addEventListener("auth-expired", () => navigate("#login"));
if (!window.location.hash) {
    window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}#publico`);
}
// La política vigente se carga antes de dibujar: límites y requisitos salen de ahí.
api.politicaVigente().then(aplicarPolitica).catch(() => {}).finally(() => render(window.location.hash || "#publico"));
