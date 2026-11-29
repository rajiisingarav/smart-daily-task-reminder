"use strict";

const filters = {
  q: document.getElementById("f-q"),
  status: document.getElementById("f-status"),
  priority: document.getElementById("f-priority"),
  due: document.getElementById("f-due"),
  sort: document.getElementById("f-sort"),
};
const listEl = document.getElementById("task-list");
const countEl = document.getElementById("result-count");

function filtersActive() {
  return filters.q.value.trim() !== "" || filters.status.value !== "all" ||
    filters.priority.value !== "all" || filters.due.value !== "all";
}

async function loadTasks() {
  const params = new URLSearchParams({
    q: filters.q.value.trim(), status: filters.status.value, priority: filters.priority.value,
    due: filters.due.value, sort: filters.sort.value, today: todayStr(),
  });
  try {
    const data = await api("/api/tasks?" + params.toString());
    countEl.textContent = `${data.count} task${data.count === 1 ? "" : "s"}`;
    const empty = filtersActive()
      ? '<div class="empty"><strong>No tasks match these filters</strong>Try a different search or clear the filters.</div>'
      : `<div class="empty"><strong>No tasks yet</strong>Create your first task to get started.
         <br><button class="btn btn-primary" type="button" data-open-task>Add a task</button></div>`;
    renderTasks(listEl, data.tasks, empty);
  } catch (err) {
    toast(err.message, "error");
  }
}

filters.q.addEventListener("input", debounce(loadTasks, 250));
["status", "priority", "due", "sort"].forEach((k) => filters[k].addEventListener("change", loadTasks));
document.getElementById("f-reset").addEventListener("click", () => {
  filters.q.value = "";
  filters.status.value = filters.priority.value = filters.due.value = "all";
  filters.sort.value = "due";
  loadTasks();
});
document.addEventListener("tasks:changed", loadTasks);
loadTasks();
