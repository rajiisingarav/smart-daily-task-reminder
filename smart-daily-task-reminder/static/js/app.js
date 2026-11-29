/* Shared code: API helper, task cards, task dialog, toasts and reminders. */
"use strict";

const CSRF = document.querySelector('meta[name="csrf-token"]').content;

/* ---------- Helpers ---------- */
async function api(url, options = {}) {
  const opts = { method: "GET", ...options };
  opts.headers = { Accept: "application/json", "X-CSRF-Token": CSRF, ...(options.headers || {}) };
  if (opts.body && typeof opts.body !== "string") {
    opts.body = JSON.stringify(opts.body);
    opts.headers["Content-Type"] = "application/json";
  }
  const res = await fetch(url, opts);
  if (res.status === 401) { window.location.href = "/login"; throw new Error("Not logged in"); }
  let data = null;
  try { data = await res.json(); } catch (e) { /* no body */ }
  if (!res.ok) {
    const err = new Error((data && data.error) || "Something went wrong. Try again.");
    err.fields = (data && data.errors) || {};
    throw err;
  }
  return data;
}

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function todayStr() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function dayNumber(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  return Math.round(Date.UTC(y, m - 1, d) / 86400000);
}

function fmtDate(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
}

function fmtTime(hhmm) {
  const [h, m] = hhmm.split(":").map(Number);
  return new Date(2000, 0, 1, h, m).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function debounce(fn, ms) {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}

function toast(message, type = "info") {
  const box = document.getElementById("toasts");
  const el = document.createElement("div");
  el.className = "toast " + type;
  el.textContent = message;
  box.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

/* ---------- Task cards ---------- */
function dueInfo(task, today) {
  const diff = dayNumber(task.due_date) - dayNumber(today);
  let text, cls = "";
  if (task.completed) { text = "Due " + fmtDate(task.due_date); }
  else if (diff < 0) { cls = "overdue"; text = diff === -1 ? "Overdue by 1 day" : `Overdue by ${-diff} days`; }
  else if (diff === 0) { cls = "today"; text = "Due today"; }
  else if (diff === 1) { cls = "soon"; text = "Due tomorrow"; }
  else if (diff < 4) { cls = "soon"; text = "Due " + fmtDate(task.due_date); }
  else { text = "Due " + fmtDate(task.due_date); }
  if (task.due_time) text += " at " + fmtTime(task.due_time);
  return { text, cls };
}

function taskCard(task, today) {
  const due = dueInfo(task, today);
  const done = task.completed;
  return `
  <article class="task priority-${task.priority.toLowerCase()}${done ? " done" : ""}" data-id="${task.id}">
    <button class="check" type="button" data-action="toggle" aria-pressed="${done}"
      aria-label="${done ? "Mark as not completed" : "Mark as completed"}: ${esc(task.title)}">
      <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M5 12.5l4.2 4.2L19 7" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>
    </button>
    <div class="task-body">
      <h3 class="task-title">${esc(task.title)}</h3>
      ${task.description ? `<p class="task-desc">${esc(task.description)}</p>` : ""}
      <div class="task-meta">
        <span class="chip ${due.cls}">${esc(due.text)}</span>
        <span class="chip p-${task.priority.toLowerCase()}">${esc(task.priority)} priority</span>
      </div>
    </div>
    <div class="task-actions">
      <button class="link-btn" type="button" data-action="edit">Edit</button>
      <button class="link-btn danger" type="button" data-action="delete">Delete</button>
    </div>
  </article>`;
}

function renderTasks(container, tasks, emptyHtml) {
  const today = todayStr();
  container.innerHTML = tasks.length ? tasks.map((t) => taskCard(t, today)).join("") : emptyHtml;
}

function tasksChanged() {
  document.dispatchEvent(new CustomEvent("tasks:changed"));
  loadReminders();
}

document.addEventListener("click", async (event) => {
  const openBtn = event.target.closest("[data-open-task]");
  if (openBtn) { openTaskDialog(); return; }

  const btn = event.target.closest("[data-action]");
  if (!btn) return;
  const card = btn.closest(".task");
  const id = card.dataset.id;
  try {
    if (btn.dataset.action === "toggle") {
      const task = await api(`/api/tasks/${id}/toggle`, { method: "POST" });
      toast(task.completed ? "Task completed" : "Task reopened");
      tasksChanged();
    } else if (btn.dataset.action === "edit") {
      openTaskDialog(await api(`/api/tasks/${id}`));
    } else if (btn.dataset.action === "delete") {
      const title = card.querySelector(".task-title").textContent;
      if (confirm(`Delete "${title}"? This cannot be undone.`)) {
        await api(`/api/tasks/${id}`, { method: "DELETE" });
        toast("Task deleted");
        tasksChanged();
      }
    }
  } catch (err) {
    toast(err.message, "error");
  }
});

/* ---------- Add / edit dialog ---------- */
const dialog = document.getElementById("task-dialog");
const form = document.getElementById("task-form");

function clearFormErrors() {
  form.querySelectorAll(".field-error").forEach((el) => { el.textContent = ""; });
  const general = document.getElementById("task-error");
  general.hidden = true;
  general.textContent = "";
}

function openTaskDialog(task) {
  clearFormErrors();
  form.reset();
  document.getElementById("dialog-title").textContent = task ? "Edit task" : "New task";
  document.getElementById("task-id").value = task ? task.id : "";
  document.getElementById("task-title").value = task ? task.title : "";
  document.getElementById("task-description").value = task ? task.description : "";
  document.getElementById("task-due-date").value = task ? task.due_date : todayStr();
  document.getElementById("task-due-time").value = task && task.due_time ? task.due_time : "";
  form.querySelector(`input[name="priority"][value="${task ? task.priority : "Medium"}"]`).checked = true;
  dialog.showModal();
  document.getElementById("task-title").focus();
}

document.getElementById("task-cancel").addEventListener("click", () => dialog.close());
dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearFormErrors();
  const id = document.getElementById("task-id").value;
  const payload = {
    title: document.getElementById("task-title").value,
    description: document.getElementById("task-description").value,
    due_date: document.getElementById("task-due-date").value,
    due_time: document.getElementById("task-due-time").value,
    priority: form.querySelector('input[name="priority"]:checked').value,
  };
  const saveBtn = document.getElementById("task-save");
  saveBtn.disabled = true;
  try {
    await api(id ? `/api/tasks/${id}` : "/api/tasks", { method: id ? "PUT" : "POST", body: payload });
    dialog.close();
    toast(id ? "Task updated" : "Task added");
    tasksChanged();
  } catch (err) {
    let shown = false;
    Object.entries(err.fields || {}).forEach(([field, message]) => {
      const slot = form.querySelector(`[data-error-for="${field}"]`);
      if (slot) { slot.textContent = message; shown = true; }
    });
    if (!shown) {
      const general = document.getElementById("task-error");
      general.textContent = err.message;
      general.hidden = false;
    }
  } finally {
    saveBtn.disabled = false;
  }
});

/* ---------- Reminders (bell + desktop notifications) ---------- */
const bellBtn = document.getElementById("bell-btn");
const bellPanel = document.getElementById("bell-panel");
const bellCount = document.getElementById("bell-count");
const bellList = document.getElementById("bell-list");
const enableBtn = document.getElementById("enable-alerts");

bellBtn.addEventListener("click", () => {
  const open = bellPanel.hidden;
  bellPanel.hidden = !open;
  bellBtn.setAttribute("aria-expanded", String(open));
});
document.addEventListener("click", (e) => {
  if (!bellPanel.hidden && !e.target.closest(".bell-wrap")) {
    bellPanel.hidden = true;
    bellBtn.setAttribute("aria-expanded", "false");
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !bellPanel.hidden) { bellPanel.hidden = true; bellBtn.focus(); }
});

function updateAlertsButton() {
  enableBtn.hidden = !("Notification" in window) || Notification.permission !== "default";
}
enableBtn.addEventListener("click", async () => {
  await Notification.requestPermission();
  updateAlertsButton();
  loadReminders();
});

function sendDesktopAlerts(items) {
  if (!("Notification" in window) || Notification.permission !== "granted") return;
  const key = "notified-" + todayStr();
  let seen = [];
  try { seen = JSON.parse(localStorage.getItem(key) || "[]"); } catch (e) { seen = []; }
  items.filter((n) => n.level !== "soon" && !seen.includes(n.id)).forEach((n) => {
    new Notification(n.title, { body: n.message + " (" + n.priority + " priority)" });
    seen.push(n.id);
  });
  try { localStorage.setItem(key, JSON.stringify(seen)); } catch (e) { /* storage unavailable */ }
}

async function loadReminders() {
  try {
    const data = await api("/api/notifications?today=" + todayStr());
    bellCount.textContent = data.count;
    bellCount.hidden = data.count === 0;
    bellList.innerHTML = data.count
      ? data.notifications.map((n) => `
          <div class="note note-${n.level}">
            <span class="note-dot"></span>
            <div><strong>${esc(n.title)}</strong><span>${esc(n.message)} &middot; ${esc(n.priority)} priority</span></div>
          </div>`).join("")
      : '<p class="muted">You are all caught up. Nothing is due in the next 3 days.</p>';

    if (data.count && !sessionStorage.getItem("reminded")) {
      sessionStorage.setItem("reminded", "1");
      const urgent = data.notifications.filter((n) => n.level !== "soon").length;
      toast(urgent ? `${urgent} task${urgent > 1 ? "s" : ""} overdue or due today` : `${data.count} upcoming deadline${data.count > 1 ? "s" : ""}`);
    }
    sendDesktopAlerts(data.notifications);
  } catch (err) { /* ignore network hiccups */ }
  updateAlertsButton();
}

loadReminders();
setInterval(loadReminders, 60000);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) { loadReminders(); document.dispatchEvent(new CustomEvent("tasks:changed")); }
});
