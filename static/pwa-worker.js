/* Network-only. Never store documents, tokens, API responses, HTML or user data.
   Only the exact app launch path is handled; all other requests (including SSO
   redirects, callbacks, downloads, uploads and modules) use native browser fetch. */
self.addEventListener("fetch", event => {
    const request = event.request;
    const url = new URL(request.url);
    const scope = new URL(self.registration.scope);
    if (request.method !== "GET" || request.mode !== "navigate" ||
        url.origin !== scope.origin || url.pathname !== scope.pathname ||
        url.search) return;
    event.respondWith(fetch(request, {cache: "no-store"}).catch(() =>
        new Response("<!doctype html><html lang=\"fr\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>Connexion indisponible</title><h1>Serveur indisponible</h1><p>Reconnectez-vous au réseau de votre organisation, puis actualisez cette page.</p></html>", {
            status: 503,
            headers: {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store",
                      "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'"}
        })
    ));
});
