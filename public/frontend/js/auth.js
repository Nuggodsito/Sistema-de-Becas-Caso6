import { api } from "./api.js";
import { ANIOS_RESIDENCIA, opcionGuia, MAX_UPLOAD_BYTES, MAX_UPLOAD_MB, loadView, showMessage } from "./ui.js";
import { MENSAJE_CEDULA, cedulaValida, normalizarCedula, prefijoCedula } from "./identificacion.js";

export function renderActiveAdmin() {
    const admin = api.getUser() || api.getAdmin();
    const element = document.querySelector("#usuario-activo");
    if (element) {
        const nombre = admin?.nombre_completo || [admin?.nombre, admin?.apellido].filter(Boolean).join(" ") || admin?.usuario || "Usuario";
        element.textContent = nombre;
        const sidebarName = document.querySelector("#student-sidebar-name");
        if (sidebarName) sidebarName.textContent = [admin?.nombre, admin?.apellido].filter(Boolean).join(" ") || admin?.correo || "Estudiante";
        const adminName = document.querySelector("#admin-sidebar-name");
        if (adminName) adminName.textContent = nombre;
        const roleLabel = document.querySelector("#admin-sidebar-role");
        if (roleLabel) roleLabel.textContent = api.getRole() === "admin_senior" ? "Administrador Senior" : "Administrador Junior";
        const managerLink = document.querySelector("#admin-managers-link");
        if (managerLink) managerLink.hidden = api.getRole() !== "admin_senior";
        for (const id of ["#senior-junior-work-link", "#senior-indicators-link", "#senior-policies-link", "#senior-duplicates-link"]) {
            const link = document.querySelector(id);
            if (link) link.hidden = api.getRole() !== "admin_senior";
        }
        const initials = document.querySelector("#panel-user-initials");
        if (initials) {
            const parts = nombre.trim().split(/\s+/).filter(Boolean);
            initials.textContent = parts.slice(0, 2).map((part) => part[0]).join("").toLocaleUpperCase() || "US";
        }
    }
}

export async function renderRegistroCuenta(app) {
    app.innerHTML = await loadView("views/registro-cuenta.html?v=20261118f");
    const form = document.querySelector("#account-form");
    const message = document.querySelector("#account-message");
    const centerSelect = document.querySelector("#centro-atencion-cuenta");
    const identificationInput = document.querySelector("#cedula-cuenta");
    const migrationSection = document.querySelector("#residencia-e-cuenta");
    const residenceYearsInput = document.querySelector("#anios-residencia-cuenta");
    const migrationCertificateInput = document.querySelector("#certificacion-cuenta");
    const updateMigrationRequirements = () => {
        const prefix = identificationPrefix(identificationInput.value);
        const requiresMigrationProof = prefix === "E";
        migrationSection.hidden = !requiresMigrationProof;
        residenceYearsInput.required = requiresMigrationProof;
        if (!requiresMigrationProof) {
            residenceYearsInput.value = "";
            migrationCertificateInput.value = "";
        }
    };
    identificationInput.addEventListener("input", () => {
        identificationInput.value = normalizeStudentIdentifier(identificationInput.value);
        updateMigrationRequirements();
    });
    updateMigrationRequirements();
    try {
        const centers = await api.listarCentrosAtencion();
        centerSelect.replaceChildren(opcionGuia("Seleccione su centro IFARHU"));
        const provinceNames = provinceLabels();
        const groups = new Map();
        for (const center of centers) {
            if (!groups.has(center.provincia)) {
                const group = document.createElement("optgroup");
                group.label = provinceNames[center.provincia] || center.provincia;
                groups.set(center.provincia, group);
                centerSelect.append(group);
            }
            groups.get(center.provincia).append(new Option(center.nombre, String(center.id)));
        }
    } catch (error) {
        centerSelect.replaceChildren(new Option("No se pudieron cargar los centros", ""));
        message.innerHTML = showMessage(`No se pudo cargar el catálogo de centros de atención: ${error.message}`);
    }

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        // Sin mensaje viejo en pantalla mientras se procesa el nuevo envío.
        message.innerHTML = "";
        const data = Object.fromEntries(new FormData(form));
        data.cedula = normalizeStudentIdentifier(data.cedula);
        const identification = analyzeStudentIdentifier(data.cedula);
        if (!identification.valid) {
            message.innerHTML = showMessage(MENSAJE_CEDULA);
            return;
        }
        if (!/^[\p{L}]+(?:[ '\u2019-][\p{L}]+)*$/u.test(data.nombre.trim())
            || !/^[\p{L}]+(?:[ '\u2019-][\p{L}]+)*$/u.test(data.apellido.trim())) {
            message.innerHTML = showMessage("Nombre y apellido solo pueden contener letras, espacios, apóstrofes y guiones.");
            return;
        }
        if (identification.prefix === "E") {
            const years = Number(data.anios_residencia);
            if (!Number.isInteger(years) || years < ANIOS_RESIDENCIA || years > 120) {
                message.innerHTML = showMessage(`Para el prefijo E, indique al menos ${ANIOS_RESIDENCIA} años de residencia en Panamá (política vigente).`);
                return;
            }
            data.anios_residencia = years;
        } else {
            delete data.anios_residencia;
        }
        const migrationCertificate = data.constancia_migratoria;
        delete data.constancia_migratoria;
        if (migrationCertificate?.size > MAX_UPLOAD_BYTES) {
            message.innerHTML = showMessage(`La certificación migratoria supera el límite de ${MAX_UPLOAD_MB} MB.`);
            return;
        }
        if (!/^\d{8}$/.test(data.telefono.replace(/[-\s]/g, ""))) {
            message.innerHTML = showMessage("El teléfono debe tener exactamente 8 dígitos.");
            return;
        }
        if (data.contrasena !== data.confirmar_contrasena) {
            message.innerHTML = showMessage("Las contraseñas no coinciden.");
            return;
        }
        data.centro_atencion_id = Number(data.centro_atencion_id);
        delete data.confirmar_contrasena;
        const button = form.querySelector("button[type=submit]");
        button.disabled = true;
        try {
            const result = await api.registrarCuentaEstudiante(
                data,
                migrationCertificate?.size ? migrationCertificate : null,
            );
            message.innerHTML = showMessage(`${result.mensaje} Ya puedes iniciar sesión.`, "exito");
            form.reset();
            updateMigrationRequirements();
        } catch (error) {
            message.innerHTML = showMessage(error.message);
        } finally {
            button.disabled = false;
        }
    });
}

function provinceLabels() {
    return {
        bocas_del_toro: "Bocas del Toro", cocle: "Coclé", colon: "Colón", chiriqui: "Chiriquí",
        darien: "Darién", herrera: "Herrera", los_santos: "Los Santos", panama: "Panamá",
        panama_oeste: "Panamá Oeste", veraguas: "Veraguas", guna_yala: "Guna Yala",
        embera_wounaan: "Emberá-Wounaan", ngabe_bugle: "Ngäbe-Buglé",
    };
}

function normalizeStudentIdentifier(value) {
    return normalizarCedula(value);
}

function identificationPrefix(value) {
    return prefijoCedula(value);
}

function analyzeStudentIdentifier(value) {
    return { valid: cedulaValida(value), prefix: prefijoCedula(value) };
}
