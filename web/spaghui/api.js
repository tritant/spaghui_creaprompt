// ComfyUI `api` facade for the CreaPrompt pack. Bridge routes live below /creaprompt;
// server events (PromptServer.send_sync) are read from a bounded HTTP event log.


const ROOT = "/creaprompt";
const bridgeFetch = (...args) => fetch(...args);
const STANDARD = new Set(["GET", "HEAD", "POST"]);

function bodyIsEmpty(body) {
  return body === undefined || body === null || body === "";
}

class ComfyApi extends EventTarget {
  constructor() {
    super();
    this.api_host = location.host;
    this.api_base = ROOT;
    this.initialClientId = null;
    this.clientId = sessionStorage.getItem("clientId") || `spaghui-${Math.random().toString(36).slice(2)}`;
    this.user = "";
    this.socket = null;
    this._sequence = -1;
    this._session = null;
    this._polling = false;
    this._registered = new Set();
    this.dispatchServerEvent = (type, detail) => this.dispatchCustomEvent(type, detail);
  }

  apiURL(route) {
    const path = route.startsWith("/") ? route : `/${route}`;
    // Pack routes keep their original paths; ComfyUI core routes (/view ...) live below the pack.
    return path.startsWith(`${ROOT}/`) ? path : `${ROOT}${path}`;
  }

  fileURL(route) {
    return `${ROOT}${route.startsWith("/") ? route : `/${route}`}`;
  }

  internalURL(route) {
    return `${ROOT}/internal${route.startsWith("/") ? route : `/${route}`}`;
  }

  async fetchApi(route, options = {}) {
    return bridgeFetch(this.apiURL(route), prepareRequest(options));
  }

  addEventListener(type, callback, options) {
    super.addEventListener(type, callback, options);
    this._registered.add(type);
    this.startPolling();
  }

  dispatchCustomEvent(type, detail) {
    this.dispatchEvent(new CustomEvent(type, { detail: detail ?? null }));
  }

  startPolling() {
    if (this._polling) return;
    this._polling = true;
    if (!this._pollTask) this._pollTask = this._poll().finally(() => {
      this._pollTask = null;
      if (this._polling) { this._polling = false; this.startPolling(); }
    });
  }

  stopPolling() { this._polling = false; }

  async _poll() {
    // Short polls, not long polls: a browser opens at most 6 connections per host, and one
    // long poll held by each converted pack on the page (plus SpaghUI's own) used them all,
    // leaving the packs' other requests queued for seconds. Each poll answers at once; the
    // pause grows while nothing happens and shrinks as soon as events arrive.
    let delay = 0;
    let quiet = 0;
    while (this._polling) {
      try {
        const response = await fetch(`${ROOT}/__events?after=${this._sequence}`,
          { cache: "no-store" });
        if (!this._polling) return;
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const data = await response.json();
        if (this._session !== data.session) {
          // Server restarted: do not replay an older log; start from its current end.
          const first = this._session === null;
          this._session = data.session;
          this._sequence = data.sequence;
          if (!first) this.dispatchCustomEvent("reconnected", null);
          continue;
        }
        if (data.lost) this.dispatchCustomEvent("spaghui_bridge_events_lost", { after: this._sequence });
        for (const event of data.events) {
          this._sequence = Math.max(this._sequence, event.seq);
          try {
            this.dispatchServerEvent(event.type, event.detail);
          } catch (error) {
            console.error(`[Comfy bridge] listener for ${event.type} failed`, error);
          }
        }
        this._sequence = Math.max(this._sequence, data.sequence);
        delay = 0;
        quiet = data.events.length ? 0 : Math.min(quiet + 1, 6);
        const pause = typeof document !== "undefined" && document.hidden ? 5000 : quiet ? 250 * quiet + 250 : 150;
        await new Promise(resolve => setTimeout(resolve, pause));
      } catch (error) {
        delay = Math.min(5000, delay ? delay * 2 : 500);
        await new Promise(resolve => setTimeout(resolve, delay));
      }
    }
  }

  async getNodeDefs() {
    const response = await fetch(`${ROOT}/__object_info`, { cache: "no-store" });
    return response.json();
  }

  async getExtensions() {
    return [];
  }

  async getEmbeddings() {
    return [];
  }

  async getSettings() {
    return {};
  }

  async getSetting() {
    return undefined;
  }

  async storeSetting() {
    return undefined;
  }

  async queuePrompt() {
    throw new Error("Queue the workflow with SpaghUI's Run button.");
  }

  async interrupt() {
    try {
      const response = await fetch("/api/runs/current", { cache: "no-store" });
      const run = await response.json();
      if (run?.id) {
        await fetch(`/api/runs/${run.id}/stop`, {
          method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
        });
      }
    } catch (error) {
      console.warn("[Comfy bridge] interrupt failed", error);
    }
  }

  async getQueue() {
    return { Running: [], Pending: [] };
  }

  async getHistory() {
    return { History: [] };
  }

  async getSystemStats() {
    return { system: { os: navigator.platform, comfyui_version: "spaghui-bridge" }, devices: [] };
  }
}

export function prepareRequest(options = {}) {
  const prepared = { ...options };
  const headers = new Headers(options.headers || {});
  let method = String(options.method || "GET").toUpperCase();
  if (!STANDARD.has(method)) {
    headers.set("X-HTTP-Method-Override", method);
    method = "POST";
  }
  if (method === "POST" && bodyIsEmpty(options.body)) {
    // SpaghUI's native server requires a non-empty POST body.
    prepared.body = "{}";
    headers.set("X-Comfy-Empty-Body", "1");
    if (!headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  }
  prepared.method = method;
  prepared.headers = headers;
  return prepared;
}

export const api = new ComfyApi();
if (typeof window !== 'undefined') {
  window.addEventListener('pagehide', () => api.stopPolling());
  window.addEventListener('pageshow', () => { if (api._registered.size) api.startPolling(); });
}
export { ComfyApi };
export default api;

// SpaghUI's server answers GET and POST only. The original CreaPrompt script calls its
// routes with fetch() directly (DELETE for a preset): send other methods as a POST
// carrying X-HTTP-Method-Override, as fetchApi does.
const PACK_ROUTES = "/custom_nodes/creaprompt/";
if (!globalThis.fetch.__creaMethods) {
  const nativeFetch = globalThis.fetch;
  const patched = function (input, init) {
    try {
      const raw = input instanceof Request ? input.url : String(input);
      const url = new URL(raw, location.href);
      if (url.origin === location.origin && url.pathname.startsWith(PACK_ROUTES)
          && !STANDARD.has(String(init?.method || "GET").toUpperCase())) {
        return nativeFetch.call(this, url.href, prepareRequest(init));
      }
    } catch { /* fall through to the browser's fetch */ }
    return nativeFetch.call(this, input, init);
  };
  patched.__creaMethods = true;
  globalThis.fetch = patched;
}
