const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {test} = require("node:test");
const vm = require("node:vm");

function loadWorker(network) {
    let handle;
    const self = {
        registration: {scope: "https://stackbridge.local/import-document/"},
        addEventListener(name, callback) {
            assert.equal(name, "fetch");
            handle = callback;
        }
    };
    vm.runInNewContext(readFileSync("static/pwa-worker.js", "utf8"), {
        self, URL, Response, fetch: network,
        get caches() { throw new Error("Cache Storage must never be accessed"); }
    });
    return request => {
        let response;
        handle({request, respondWith(promise) { response = promise; }});
        return response;
    };
}

test("worker handles only the exact launch navigation, with no HTTP cache", async () => {
    const root = "https://stackbridge.local/import-document/";
    const response = new Response("live");
    const handle = loadWorker((request, options) => {
        assert.equal(request.url, root);
        assert.equal(options.cache, "no-store");
        return Promise.resolve(response);
    });
    const request = {method: "GET", mode: "navigate", url: root};
    assert.equal(await handle(request), response);
    for (const suffix of ["auth/login", "auth/oidc/callback", "api/documents",
        "flow/", "intelligence/", "collaboration/", "learn/", "?code=secret"]) {
        assert.equal(handle({...request, url: root + suffix}), undefined);
    }
    assert.equal(handle({...request, method: "POST"}), undefined);
    assert.equal(handle({...request, mode: "cors"}), undefined);
    assert.equal(handle({...request, url: "https://keycloak.local/"}), undefined);
    assert.equal(handle({...request, url: "https://stackbridge.local/other/"}), undefined);
});

test("offline launch produces a generic no-store response", async () => {
    const handle = loadWorker(() => Promise.reject(new Error("network unavailable")));
    const response = await handle({method: "GET", mode: "navigate",
        url: "https://stackbridge.local/import-document/"});
    assert.equal(response.status, 503);
    assert.equal(response.headers.get("cache-control"), "no-store");
    assert.match(await response.text(), /Serveur indisponible/);
});

test("install button follows the native prompt and uses the prefix scope", async () => {
    const listeners = {};
    let click, registration, prompted = false, prevented = false;
    const button = {hidden: true, addEventListener(name, callback) { click = callback; }};
    const manifest = {href: "https://stackbridge.local/prefix/manifest.webmanifest"};
    const window = {
        isSecureContext: true,
        matchMedia: () => ({matches: false, addEventListener() {}}),
        addEventListener: (name, callback) => { listeners[name] = callback; }
    };
    vm.runInNewContext(readFileSync("static/pwa-install.js", "utf8"), {
        window, URL, console,
        document: {querySelector: selector => selector.includes("manifest") ? manifest : button},
        navigator: {serviceWorker: {register(url, options) {
            registration = [url, options.scope];
            return Promise.resolve();
        }}}
    });
    assert.deepEqual(registration, ["https://stackbridge.local/prefix/service-worker.js",
        "https://stackbridge.local/prefix/"]);
    assert.equal(button.hidden, true);
    listeners.beforeinstallprompt({
        preventDefault() { prevented = true; },
        prompt() { prompted = true; return Promise.resolve(); },
        userChoice: Promise.resolve({outcome: "accepted"})
    });
    assert.equal(prevented, true);
    assert.equal(button.hidden, false);
    await click();
    assert.equal(prompted, true);
    assert.equal(button.hidden, true);
    listeners.appinstalled();
    assert.equal(button.hidden, true);
});
