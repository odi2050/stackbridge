(() => {
    "use strict";
    const manifest = document.querySelector('link[rel="manifest"]');
    const button = document.querySelector("[data-pwa-install]");
    if (!manifest || !button || !window.isSecureContext) return;

    let promptEvent = null;
    const standalone = () => window.matchMedia("(display-mode: standalone)").matches ||
        navigator.standalone === true;
    const hide = () => { promptEvent = null; button.hidden = true; };

    window.addEventListener("beforeinstallprompt", event => {
        if (standalone()) return;
        event.preventDefault();
        promptEvent = event;
        button.hidden = false;
    });
    button.addEventListener("click", async () => {
        if (!promptEvent) return;
        const event = promptEvent;
        hide();
        try {
            await event.prompt();
            await event.userChoice;
        } catch (error) {
            console.warn("Installation PWA indisponible:", error);
        }
    });
    window.addEventListener("appinstalled", hide);
    window.matchMedia("(display-mode: standalone)").addEventListener("change", event => {
        if (event.matches) hide();
    });

    if ("serviceWorker" in navigator) {
        const scope = new URL(".", manifest.href);
        const worker = new URL("service-worker.js", scope);
        navigator.serviceWorker.register(worker.href, {scope: scope.href})
            .catch(error => console.warn("Service worker PWA indisponible:", error));
    }
})();
