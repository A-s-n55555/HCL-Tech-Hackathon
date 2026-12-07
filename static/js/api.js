// Shared fetch helper. STAND-IN written by M2 (owner M1).
// api.get(url) / api.post(url, body) -> {ok, status, data}; adds X-CSRFToken from the csrftoken cookie.
(function () {
  function csrfToken() {
    const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }
  async function request(method, url, body) {
    const opts = { method, headers: { Accept: "application/json" }, credentials: "same-origin" };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.headers["X-CSRFToken"] = csrfToken();
      opts.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetch(url, opts);
    } catch (e) {
      return { ok: false, status: 0, data: { error: { code: "NETWORK", message: "Network error. Try again." } } };
    }
    let data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    return { ok: res.ok, status: res.status, data };
  }
  window.api = { get: (u) => request("GET", u), post: (u, b) => request("POST", u, b || {}) };
})();
