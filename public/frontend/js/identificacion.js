// Regla única de cédulas panameñas en el navegador.
// Es la misma que identificacion.py en el servidor: si cambias una, cambia la otra.
//
//   8-123-4567   panameño (provincia 1 a 13)      PE-12-345   nacido en el extranjero
//   8AV-123-456  antes de la vigencia (o AV-...)  E-8-211273  extranjero residente
//   2PI-12-345   indígena                         N-12-3456   naturalizado
//   81234567     8 dígitos seguidos (antiguo)     PE-1234567  carné con número seguido

export const MENSAJE_CEDULA = "Cédula no válida. Use provincia-tomo-asiento: 8-123-4567 (provincia 1 a 13), "
    + "8AV-123-456, 2PI-12-345, PE-12-345, E-8-123456 o N-12-3456.";

const CEDULA = /^(?:(1[0-3]|[1-9])(AV|PI)?|(PE|E|N|AV))-(\d{1,4})-(\d{1,6})$/;
const COMPACTA = /^[1-9]\d{7}$/;
const CARNE = /^(PE|N|AV|E)-?(\d+(?:[./-][A-Z0-9]+)*)$/;

export function normalizarCedula(value) {
    return String(value || "").replace(/\s+/g, "").replace(/[‐-―−]/g, "-").toLocaleUpperCase();
}

export function cedulaValida(value) {
    const text = normalizarCedula(value);
    if (!text || text.length > 20) return false;
    if (CEDULA.test(text) || COMPACTA.test(text)) return true;
    const carne = text.match(CARNE);
    return Boolean(carne) && carne[2].replace(/[./-]/g, "").length >= 3;
}

// "E", "PE", "N", "AV", "PI" o el número de provincia ("8"); null si no se reconoce.
export function prefijoCedula(value) {
    const text = normalizarCedula(value);
    const partes = text.match(CEDULA);
    if (partes) return partes[3] || partes[2] || String(Number(partes[1]));
    if (COMPACTA.test(text)) return String(Number(text[0]));
    // Mientras se escribe ("E-", "PE"), el prefijo ya sirve para mostrar los campos de residencia.
    const inicio = text.match(/^(PE|N|AV|E)(?:-|(?=\d)|$)/);
    return inicio ? inicio[1] : null;
}
