/* pwsec — vanilla JS client. No build step, no dependencies. */

(() => {
  "use strict";

  const $ = (sel) => document.querySelector(sel);

  // ---------- helpers ----------

  async function call(path, body) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const text = await res.text();
    let data;
    try { data = JSON.parse(text); } catch { data = { raw: text }; }
    if (!res.ok) throw Object.assign(new Error("api error"), { data, status: res.status });
    return data;
  }

  function setRunning(outEl, label = "running") {
    outEl.className = "output running";
    outEl.textContent = `// ${label}...`;
  }

  function setError(outEl, err) {
    outEl.className = "output err";
    const msg = err.data?.detail || err.message || "unknown error";
    outEl.textContent = `// error: ${msg}`;
  }

  // Render a JSON-like object as colored key/value lines. No external libs.
  function renderKV(obj, indent = 0) {
    const pad = "  ".repeat(indent);
    let out = "";
    for (const [k, v] of Object.entries(obj)) {
      if (v !== null && typeof v === "object" && !Array.isArray(v)) {
        out += `${pad}${k}:\n${renderKV(v, indent + 1)}`;
      } else {
        const cls = colorClassFor(k, v);
        const value = Array.isArray(v) ? JSON.stringify(v) : String(v);
        out += `${pad}<span class="k">${k}</span>: <span class="${cls}">${escapeHtml(value)}</span>\n`;
      }
    }
    return out;
  }

  function colorClassFor(key, value) {
    if (key === "strength") {
      if (value === "weak") return "v-err";
      if (value === "medium") return "v-warn";
      return "v-strong";
    }
    if (key === "found") return value === true ? "v-err" : "v-strong";
    return "v";
  }

  function escapeHtml(s) {
    return s.replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  }

  function setSuccess(outEl, data) {
    outEl.className = "output ok";
    outEl.innerHTML = renderKV(data);
  }

  function lockForm(form, lock) {
    [...form.elements].forEach((el) => { el.disabled = lock; });
  }

  // ---------- bind: hostname badge ----------

  fetch("/metrics")
    .then((r) => r.json())
    .then((d) => { $("#host").textContent = d.hostname || "unknown"; })
    .catch(() => { $("#host").textContent = "offline"; });

  // ---------- bind: /api/analyze ----------

  $("#formAnalyze").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const out = $("#outAnalyze");
    const password = $("#pw1").value;
    lockForm(form, true);
    setRunning(out, "computing entropy");
    try {
      const data = await call("/api/analyze", { password });
      setSuccess(out, data);
    } catch (err) {
      setError(out, err);
    } finally {
      lockForm(form, false);
    }
  });

  // ---------- bind: /api/benchmark ----------

  $("#formBench").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const out = $("#outBench");
    const cost = parseInt($("#cost").value, 10);
    const iterations = parseInt($("#iter").value, 10);
    lockForm(form, true);
    setRunning(out, `bcrypt cost=${cost} x${iterations} — be patient`);
    try {
      const data = await call("/api/benchmark", { cost, iterations });
      setSuccess(out, data);
    } catch (err) {
      setError(out, err);
    } finally {
      lockForm(form, false);
    }
  });

  // ---------- bind: /api/crack ----------

  $("#formCrack").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const out = $("#outCrack");
    const password = $("#pw3").value;
    lockForm(form, true);
    setRunning(out, "scanning dictionary");
    try {
      const data = await call("/api/crack", { password });
      setSuccess(out, data);
    } catch (err) {
      setError(out, err);
    } finally {
      lockForm(form, false);
    }
  });

  // ---------- bind: /metrics ----------

  $("#btnMetrics").addEventListener("click", async () => {
    const out = $("#outMetrics");
    setRunning(out, "fetching metrics");
    try {
      const res = await fetch("/metrics");
      const data = await res.json();
      setSuccess(out, data);
      $("#host").textContent = data.hostname || "unknown";
    } catch (err) {
      setError(out, err);
    }
  });
})();
