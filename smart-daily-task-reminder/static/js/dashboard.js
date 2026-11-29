"use strict";

const RING_LENGTH = 263.9;

function pluralTasks(n) { return `${n} task${n === 1 ? "" : "s"}`; }

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

function renderStats(s) {
  const cells = [
    ["Due today", s.today_total, ""], ["Overdue", s.overdue, "stat-overdue"],
    ["Pending", s.pending, ""], ["Completed", s.completed, ""],
  ];
  document.getElementById("stats").innerHTML = cells.map(
    ([label, value, cls]) => `<div class="stat ${cls}"><strong>${value}</strong><span>${label}</span></div>`).join("");
}

function renderHero(s) {
  const pct = s.today_total ? Math.round((s.today_done / s.today_total) * 100) : 0;
  document.getElementById("hero-date").textContent =
    `${greeting()} - ` + new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });
  let title, sub;
  if (!s.today_total) {
    title = "Nothing is due today";
    sub = "Add a task to plan your day.";
  } else if (s.today_done === s.today_total) {
    title = "All done for today";
    sub = `You finished ${pluralTasks(s.today_total)}.`;
  } else {
    title = `${s.today_done} of ${s.today_total} done today`;
    sub = `${pluralTasks(s.today_total - s.today_done)} left to finish.`;
  }
  if (s.overdue) sub += ` ${pluralTasks(s.overdue)} overdue.`;
  document.getElementById("hero-title").textContent = title;
  document.getElementById("hero-sub").textContent = sub;
  document.getElementById("ring-pct").textContent = pct + "%";
  document.getElementById("ring").setAttribute("aria-label", `${pct}% of today's tasks completed`);
  document.getElementById("ring-fg").style.strokeDashoffset = RING_LENGTH * (1 - pct / 100);
}

async function loadDashboard() {
  try {
    const data = await api("/api/dashboard?today=" + todayStr());
    renderStats(data.stats);
    renderHero(data.stats);
    renderTasks(document.getElementById("today-list"), data.today_tasks,
      `<div class="empty"><strong>No tasks for today</strong>Add one to get started.
       <br><button class="btn btn-primary" type="button" data-open-task>Add a task</button></div>`);
    renderTasks(document.getElementById("overdue-list"), data.overdue_tasks,
      '<div class="empty"><strong>Nothing overdue</strong>You are on track.</div>');
    renderTasks(document.getElementById("upcoming-list"), data.upcoming_tasks,
      '<div class="empty"><strong>Nothing coming up</strong>No deadlines in the next 7 days.</div>');
  } catch (err) {
    toast(err.message, "error");
  }
}

document.addEventListener("tasks:changed", loadDashboard);
loadDashboard();
