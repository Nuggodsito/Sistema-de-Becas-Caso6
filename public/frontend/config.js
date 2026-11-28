// En local (localhost, 127.0.0.1 o archivo abierto directo) se llama al Flask de
// desarrollo. En Vercel se usa "/api", que vercel.json reenvía al backend, así
// el navegador ve un solo dominio y no hace falta CORS.
(function () {
    const isLocal = ["localhost", "127.0.0.1", ""].includes(window.location.hostname);
    window.APP_CONFIG = {
        apiBaseUrl: isLocal ? "http://127.0.0.1:5000" : "/api",
        // Debe coincidir con MAX_UPLOAD_MB del backend (Vercel no acepta más de 4.5 MB).
        maxUploadMb: 4
    };
})();
