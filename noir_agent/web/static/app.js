// NoirAgent UI. Agent output is untrusted: it is only ever written as plain text (textContent), never parsed as HTML.
(function () {
  "use strict";

  var csrf = document.querySelector('meta[name="csrf-token"]').getAttribute("content");
  var form = document.getElementById("run-form");
  var taskInput = document.getElementById("task");
  var runBtn = document.getElementById("run-btn");
  var cancelBtn = document.getElementById("cancel-btn");
  var msg = document.getElementById("form-msg");
  var statusEl = document.getElementById("status");
  var eventsEl = document.getElementById("events");
  var endNote = document.getElementById("end-note");

  var lastSeq = 0;
  var currentRun = "";
  var timer = null;
  var KNOWN_KINDS = ["start", "iteration", "assistant", "tool_call", "tool_result", "final", "error", "watchdog",
    "recovery", "retry", "context_pruned", "cancel_requested", "end"];
  var LABELS = { tool_call: "tool call", tool_result: "tool result", context_pruned: "context", cancel_requested: "cancel" };

  function api(path, options) {
    options = options || {};
    options.headers = Object.assign({ "X-CSRF-Token": csrf }, options.headers || {});
    options.credentials = "same-origin";
    return fetch(path, options).then(function (res) {
      if (res.status === 401) { window.location.href = "/login"; throw new Error("auth"); }
      return res.json().then(function (body) { return { status: res.status, body: body }; });
    });
  }

  function setText(id, value) { document.getElementById(id).textContent = value; }

  function describe(ev) {
    switch (ev.kind) {
      case "start": return { main: "Task: " + (ev.task || "") };
      case "iteration": return { main: "Step " + ev.n };
      case "assistant": case "final": return { main: ev.text || "" };
      case "tool_call": return { main: ev.name || "", sub: ev.arguments || "" };
      case "tool_result": return { main: (ev.name || "") + (ev.ok ? " returned" : " failed") + " in " + ev.ms + " ms", sub: ev.preview || "" };
      case "context_pruned": return { main: "Removed " + ev.removed + " older messages to fit the context budget" };
      case "retry": return { main: "Retrying after a transient error: " + (ev.reason || "") };
      case "recovery": return { main: ev.message || "Recovering" };
      case "watchdog": return { main: ev.message || "Watchdog triggered" };
      case "cancel_requested": return { main: "Cancellation requested (" + (ev.reason || "user") + ")" };
      case "error": return { main: ev.message || "Error" };
      case "end": return { main: "Run ended: " + (ev.status || "") + (ev.reason ? " (" + ev.reason + ")" : "") };
      default: return { main: "" };
    }
  }

  function addEvent(ev) {
    var kind = KNOWN_KINDS.indexOf(ev.kind) >= 0 ? ev.kind : "other";
    var li = document.createElement("li");
    li.className = "event event-" + kind + (ev.kind === "tool_result" && !ev.ok ? " bad" : "");
    var t = document.createElement("span"); t.className = "t"; t.textContent = ev.time || "";
    var k = document.createElement("span"); k.className = "k"; k.textContent = LABELS[kind] || kind;
    var m = document.createElement("span"); m.className = "m";
    var d = describe(ev);
    m.textContent = d.main;
    if (d.sub) { var s = document.createElement("span"); s.className = "sub"; s.textContent = d.sub; m.appendChild(s); }
    li.appendChild(t); li.appendChild(k); li.appendChild(m);
    eventsEl.appendChild(li);
  }

  function render(state) {
    if (state.run_id !== currentRun) { currentRun = state.run_id; lastSeq = 0; eventsEl.textContent = ""; }
    state.events.forEach(function (ev) { addEvent(ev); lastSeq = Math.max(lastSeq, ev.seq); });

    var status = /^[a-z_]+$/.test(state.status) ? state.status : "idle";
    statusEl.textContent = status.replace("_", " ");
    statusEl.className = "status status-" + status;
    var u = state.usage || {};
    setText("stat-step", state.iteration + " / " + state.max_iterations);
    setText("stat-requests", String(u.requests || 0));
    setText("stat-input", String(u.input_tokens || 0));
    setText("stat-output", String(u.output_tokens || 0));
    setText("stat-cache", (u.cache_read_tokens || 0) + " / " + (u.cache_write_tokens || 0));
    setText("stat-cost", "$" + Number(u.estimated_cost_usd || 0).toFixed(4));
    endNote.textContent = state.status === "running" || state.status === "idle" ? "" :
      (state.stop_reason ? "Stopped: " + state.stop_reason + "." : "") + (state.error ? " " + state.error : "");

    var running = state.status === "running";
    runBtn.disabled = running; cancelBtn.disabled = !running;
    if (running && !timer) { timer = window.setInterval(poll, 1000); }
    if (!running && timer) { window.clearInterval(timer); timer = null; }
  }

  function poll() {
    api("/api/state?since=" + lastSeq).then(function (r) { if (r.status === 200) { render(r.body); } }).catch(function () {});
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    msg.textContent = "";
    var task = taskInput.value.trim();
    if (!task) { msg.textContent = "Enter a task first."; return; }
    runBtn.disabled = true;
    api("/api/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ task: task }) })
      .then(function (r) {
        if (r.status === 202) { currentRun = ""; lastSeq = 0; poll(); }  // a new run restarts event numbering
        else { msg.textContent = r.body.error || "Could not start the run."; runBtn.disabled = false; }
      })
      .catch(function () { msg.textContent = "Request failed."; runBtn.disabled = false; });
  });

  cancelBtn.addEventListener("click", function () {
    cancelBtn.disabled = true;
    api("/api/cancel", { method: "POST" }).then(poll).catch(function () {});
  });

  document.getElementById("examples").addEventListener("click", function (e) {
    var chip = e.target.closest(".chip");
    if (chip) { taskInput.value = chip.getAttribute("data-task") || ""; taskInput.focus(); }
  });

  poll();
})();
