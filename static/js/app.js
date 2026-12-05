// Small helpers shared by every page. Pages talk to the server only through /api.
(function () {
  const region = () => document.getElementById("toasts");

  function toast(message, kind) {
    const el = document.createElement("div");
    el.className = "toast" + (kind === "error" ? " error" : "");
    el.setAttribute("role", kind === "error" ? "alert" : "status");
    el.textContent = message;
    region().appendChild(el);
    setTimeout(() => el.remove(), kind === "error" ? 6000 : 3200);
  }

  async function api(method, url, body) {
    const options = { method, headers: { Accept: "application/json" }, credentials: "same-origin" };
    if (body instanceof FormData) {
      options.body = body;
    } else if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetch(url, options);
    } catch (err) {
      throw Object.assign(new Error("Can't reach the server. Check your connection and try again."), { status: 0 });
    }
    if (res.status === 204) return null;
    let data = null;
    try { data = await res.json(); } catch (_) { /* not JSON */ }
    if (!res.ok) {
      const message = (data && data.error) || `Request failed (${res.status})`;
      throw Object.assign(new Error(message), { status: res.status, data });
    }
    return data;
  }

  async function withBusy(button, task) {
    if (button) { button.disabled = true; button.setAttribute("aria-busy", "true"); }
    try { return await task(); }
    finally { if (button) { button.disabled = false; button.removeAttribute("aria-busy"); } }
  }

  function formData(form) {
    const data = {};
    new FormData(form).forEach((value, key) => { data[key] = typeof value === "string" ? value.trim() : value; });
    return data;
  }

  function showFormError(form, message) {
    let box = form.querySelector(".form-error");
    if (!box) {
      box = document.createElement("div");
      box.className = "alert error form-error";
      box.setAttribute("role", "alert");
      form.prepend(box);
    }
    box.textContent = message;
    box.hidden = !message;
  }

  function confirmThen(message, task) {
    if (window.confirm(message)) return task();
  }

  window.Klaro = { api, toast, withBusy, formData, showFormError, confirmThen };
})();
