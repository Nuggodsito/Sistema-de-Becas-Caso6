// El frontend y la API comparten dominio: la API está bajo /api, tanto en
// Vercel como en local (flask --app app run sirve las dos cosas).
window.APP_CONFIG = {
    apiBaseUrl: "/api",
    // Debe coincidir con MAX_UPLOAD_MB del backend (Vercel no acepta más de 4.5 MB).
    maxUploadMb: 4
};
