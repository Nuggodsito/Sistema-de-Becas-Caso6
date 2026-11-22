import { api } from "./api.js?v=20261118f";
import { MAX_UPLOAD_BYTES, MAX_UPLOAD_MB, loadView, showMessage } from "./ui.js";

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
        const juniorWorkLink = document.querySelector("#senior-junior-work-link");
        if (juniorWorkLink) juniorWorkLink.hidden = api.getRole() !== "admin_senior";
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
        centerSelect.replaceChildren(new Option("Seleccione su centro IFARHU", ""));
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
        const data = Object.fromEntries(new FormData(form));
        data.cedula = normalizeStudentIdentifier(data.cedula);
        const identification = analyzeStudentIdentifier(data.cedula);
        if (!identification.valid) {
            message.innerHTML = showMessage(
                "Use una cédula con prefijo 1–13 o un carné con prefijo PE, N, AV o E."
            );
            return;
        }
        if (!/^[\p{L}]+(?:[ '\u2019-][\p{L}]+)*$/u.test(data.nombre.trim())
            || !/^[\p{L}]+(?:[ '\u2019-][\p{L}]+)*$/u.test(data.apellido.trim())) {
            message.innerHTML = showMessage("Nombre y apellido solo pueden contener letras, espacios, apóstrofes y guiones.");
            return;
        }
        if (identification.prefix === "E") {
            const years = Number(data.anios_residencia);
            if (!Number.isInteger(years) || years <= 10 || years > 120) {
                message.innerHTML = showMessage("Para el prefijo E, indique más de 10 años de residencia en Panamá.");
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
    return String(value || "").replace(/\s+/g, "").toLocaleUpperCase();
}

function identificationPrefix(value) {
    const text = normalizeStudentIdentifier(value);
    const match = text.match(/^(PE|N|AV|E)(?:-|(?=\d)|$)/);
    if (match) return match[1];
    const numeric = text.match(/^(\d{1,2})-/);
    if (numeric) return String(Number(numeric[1]));
    return /^\d{8}$/.test(text) ? String(Number(text[0])) : null;
}

function analyzeStudentIdentifier(value) {
    const text = normalizeStudentIdentifier(value);
    if (/^\d{8}$/.test(text)) {
        return { valid: true, prefix: String(Number(text[0])) };
    }
    const numeric = text.match(/^(\d{1,2})-(\d{1,4})-(\d{1,6})$/);
    if (numeric
        && Number(numeric[1]) >= 1
        && Number(numeric[1]) <= 13
        && text.replaceAll("-", "").length === 8) {
        return { valid: true, prefix: String(Number(numeric[1])) };
    }
    const prefixed = text.match(/^(PE|N|AV|E)-?(\d+(?:[./-][A-Z0-9]+)*)$/);
    if (prefixed && text.length <= 20 && prefixed[2].replace(/[./-]/g, "").length >= 3) {
        return { valid: true, prefix: prefixed[1] };
    }
    return { valid: false, prefix: identificationPrefix(text) };
}
