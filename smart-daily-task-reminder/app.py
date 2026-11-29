"""Smart Daily Task Reminder System - Flask backend.

Run with:  python app.py
"""
import os
import re
import secrets
from datetime import date, datetime, timedelta
from functools import wraps

from flask import (Flask, abort, flash, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import database

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
os.makedirs(INSTANCE_DIR, exist_ok=True)

PRIORITIES = ("High", "Medium", "Low")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def load_secret_key():
    """Use SECRET_KEY from the environment, or create one and keep it in instance/."""
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    key_file = os.path.join(INSTANCE_DIR, "secret_key")
    if not os.path.exists(key_file):
        with open(key_file, "w", encoding="utf-8") as f:
            f.write(secrets.token_hex(32))
    with open(key_file, encoding="utf-8") as f:
        return f.read().strip()


app = Flask(__name__)
app.config.update(
    SECRET_KEY=load_secret_key(),
    # TASKS_DB lets the automated tests use a temporary database.
    DATABASE=os.environ.get("TASKS_DB", os.path.join(INSTANCE_DIR, "tasks.db")),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)
database.init_app(app)

with app.app_context():
    database.init_db()
    database.seed_demo_data()


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def api_error(message, status=400, errors=None):
    body = {"error": message}
    if errors:
        body["errors"] = errors
    return jsonify(body), status


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith("/api/"):
                return api_error("Please log in to continue.", 401)
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def client_today():
    """The user's 'today'. The browser sends it so time zones are respected."""
    try:
        return date.fromisoformat(request.args.get("today", ""))
    except ValueError:
        return date.today()


def task_to_dict(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"],
        "priority": row["priority"],
        "due_date": row["due_date"],
        "due_time": row["due_time"],
        "completed": bool(row["completed"]),
        "completed_at": row["completed_at"],
        "created_at": row["created_at"],
    }


def get_user_task(task_id):
    row = database.get_db().execute(
        "SELECT * FROM tasks WHERE id = ? AND user_id = ?",
        (task_id, session["user_id"]),
    ).fetchone()
    return row


def validate_task(data):
    """Validate task JSON. Returns (clean_data, errors)."""
    errors = {}

    def text(key):
        value = data.get(key)
        return value.strip() if isinstance(value, str) else ""

    title = text("title")
    description = text("description")
    priority = text("priority") or "Medium"
    due_date = text("due_date")
    due_time = text("due_time") or None

    if not title:
        errors["title"] = "Enter a task title."
    elif len(title) > 120:
        errors["title"] = "Keep the title under 120 characters."
    if len(description) > 1000:
        errors["description"] = "Keep the description under 1000 characters."
    if priority not in PRIORITIES:
        errors["priority"] = "Choose High, Medium or Low."
    try:
        date.fromisoformat(due_date)
    except ValueError:
        errors["due_date"] = "Choose a valid due date."
    if due_time:
        try:
            datetime.strptime(due_time, "%H:%M")
        except ValueError:
            errors["due_time"] = "Use a valid time."

    clean = {
        "title": title,
        "description": description,
        "priority": priority,
        "due_date": due_date,
        "due_time": due_time,
    }
    return clean, errors


def like_pattern(term):
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


PRIORITY_ORDER = "CASE priority WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END"
TIME_ORDER = "COALESCE(due_time, '23:59')"


def format_time(value):
    return datetime.strptime(value, "%H:%M").strftime("%I:%M %p").lstrip("0")


# --------------------------------------------------------------------------
# Security: CSRF protection for every state-changing request
# --------------------------------------------------------------------------
@app.before_request
def csrf_protect():
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
        expected = session.get("csrf_token", "")
        if not expected or not secrets.compare_digest(sent, expected):
            if request.path.startswith("/api/"):
                return api_error("Your session expired. Refresh the page and try again.", 400)
            abort(400)


@app.context_processor
def inject_globals():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return {"csrf_token": session["csrf_token"], "user_name": session.get("user_name", "")}


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    form = {"name": "", "email": ""}
    if request.method == "POST":
        form["name"] = request.form.get("name", "").strip()
        form["email"] = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")
        problems = []

        if not 2 <= len(form["name"]) <= 60:
            problems.append("Enter your name (2 to 60 characters).")
        if not EMAIL_RE.match(form["email"]):
            problems.append("Enter a valid email address.")
        if len(password) < 6:
            problems.append("Use a password with at least 6 characters.")
        if password != confirm:
            problems.append("The two passwords do not match.")

        db = database.get_db()
        if not problems and db.execute(
                "SELECT id FROM users WHERE email = ?", (form["email"],)).fetchone():
            problems.append("An account with this email already exists. Log in instead.")

        if problems:
            for p in problems:
                flash(p, "error")
        else:
            cur = db.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (form["name"], form["email"], generate_password_hash(password)),
            )
            db.commit()
            session.clear()
            session["user_id"] = cur.lastrowid
            session["user_name"] = form["name"]
            session["csrf_token"] = secrets.token_hex(16)
            return redirect(url_for("dashboard"))

    return render_template("register.html", form=form)


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    email = ""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = database.get_db().execute(
            "SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["csrf_token"] = secrets.token_hex(16)
            return redirect(url_for("dashboard"))
        flash("The email or password is incorrect.", "error")

    return render_template("login.html", email=email,
                           demo_email=database.DEMO_EMAIL,
                           demo_password=database.DEMO_PASSWORD)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")


@app.route("/tasks")
@login_required
def tasks_page():
    return render_template("tasks.html")


# --------------------------------------------------------------------------
# JSON API
# --------------------------------------------------------------------------
@app.route("/api/tasks", methods=["GET", "POST"])
@login_required
def tasks_collection():
    db = database.get_db()
    user_id = session["user_id"]

    if request.method == "POST":
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return api_error("Send the task as JSON.")
        clean, errors = validate_task(data)
        if errors:
            return api_error("Fix the highlighted fields.", 400, errors)
        cur = db.execute(
            """INSERT INTO tasks (user_id, title, description, priority, due_date, due_time)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (user_id, clean["title"], clean["description"], clean["priority"],
             clean["due_date"], clean["due_time"]),
        )
        db.commit()
        return jsonify(task_to_dict(get_user_task(cur.lastrowid))), 201

    # ---- GET: search, filter and sort -------------------------------------
    today = client_today()
    sql = "SELECT * FROM tasks WHERE user_id = ?"
    params = [user_id]

    q = request.args.get("q", "").strip()
    if q:
        sql += " AND (title LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\')"
        params += [like_pattern(q)] * 2

    status = request.args.get("status", "all")
    if status == "pending":
        sql += " AND completed = 0"
    elif status == "completed":
        sql += " AND completed = 1"
    elif status == "overdue":
        sql += " AND completed = 0 AND due_date < ?"
        params.append(today.isoformat())

    priority = request.args.get("priority", "all")
    if priority in PRIORITIES:
        sql += " AND priority = ?"
        params.append(priority)

    due = request.args.get("due", "all")
    if due == "today":
        sql += " AND due_date = ?"
        params.append(today.isoformat())
    elif due == "week":
        sql += " AND due_date BETWEEN ? AND ?"
        params += [today.isoformat(), (today + timedelta(days=6)).isoformat()]

    sort = request.args.get("sort", "due")
    if sort == "priority":
        sql += f" ORDER BY completed, {PRIORITY_ORDER}, due_date, {TIME_ORDER}"
    elif sort == "newest":
        sql += " ORDER BY id DESC"
    else:
        sql += f" ORDER BY completed, due_date, {TIME_ORDER}, {PRIORITY_ORDER}"

    rows = db.execute(sql, params).fetchall()
    return jsonify({"tasks": [task_to_dict(r) for r in rows], "count": len(rows)})


@app.route("/api/tasks/<int:task_id>", methods=["GET", "PUT", "DELETE"])
@login_required
def task_item(task_id):
    row = get_user_task(task_id)
    if row is None:
        return api_error("That task was not found.", 404)
    db = database.get_db()

    if request.method == "GET":
        return jsonify(task_to_dict(row))

    if request.method == "DELETE":
        db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        db.commit()
        return jsonify({"deleted": task_id})

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return api_error("Send the task as JSON.")
    clean, errors = validate_task(data)
    if errors:
        return api_error("Fix the highlighted fields.", 400, errors)
    db.execute(
        """UPDATE tasks SET title = ?, description = ?, priority = ?,
           due_date = ?, due_time = ? WHERE id = ?""",
        (clean["title"], clean["description"], clean["priority"],
         clean["due_date"], clean["due_time"], task_id),
    )
    db.commit()
    return jsonify(task_to_dict(get_user_task(task_id)))


@app.route("/api/tasks/<int:task_id>/toggle", methods=["POST"])
@login_required
def toggle_task(task_id):
    row = get_user_task(task_id)
    if row is None:
        return api_error("That task was not found.", 404)
    db = database.get_db()
    if row["completed"]:
        db.execute("UPDATE tasks SET completed = 0, completed_at = NULL WHERE id = ?", (task_id,))
    else:
        db.execute(
            "UPDATE tasks SET completed = 1, completed_at = ? WHERE id = ?",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), task_id),
        )
    db.commit()
    return jsonify(task_to_dict(get_user_task(task_id)))


@app.route("/api/dashboard")
@login_required
def dashboard_data():
    db = database.get_db()
    uid = session["user_id"]
    today = client_today()
    today_s = today.isoformat()
    week_s = (today + timedelta(days=7)).isoformat()

    stats_row = db.execute(
        """SELECT COUNT(*) AS total,
                  COALESCE(SUM(completed), 0) AS completed,
                  COALESCE(SUM(completed = 0), 0) AS pending,
                  COALESCE(SUM(completed = 0 AND due_date < ?), 0) AS overdue,
                  COALESCE(SUM(due_date = ?), 0) AS today_total,
                  COALESCE(SUM(due_date = ? AND completed = 1), 0) AS today_done
           FROM tasks WHERE user_id = ?""",
        (today_s, today_s, today_s, uid),
    ).fetchone()

    def fetch(where, params, order):
        rows = db.execute(
            f"SELECT * FROM tasks WHERE user_id = ? AND {where} ORDER BY {order}",
            [uid] + params,
        ).fetchall()
        return [task_to_dict(r) for r in rows]

    return jsonify({
        "today": today_s,
        "stats": dict(stats_row),
        "today_tasks": fetch("due_date = ?", [today_s],
                             f"completed, {TIME_ORDER}, {PRIORITY_ORDER}"),
        "overdue_tasks": fetch("completed = 0 AND due_date < ?", [today_s],
                               f"due_date, {TIME_ORDER}"),
        "upcoming_tasks": fetch("completed = 0 AND due_date > ? AND due_date <= ?",
                                [today_s, week_s], f"due_date, {TIME_ORDER}, {PRIORITY_ORDER}"),
    })


@app.route("/api/notifications")
@login_required
def notifications():
    """Pending tasks that are overdue or due within the next 3 days."""
    today = client_today()
    limit = (today + timedelta(days=3)).isoformat()
    rows = database.get_db().execute(
        f"""SELECT * FROM tasks
            WHERE user_id = ? AND completed = 0 AND due_date <= ?
            ORDER BY due_date, {TIME_ORDER}, {PRIORITY_ORDER}""",
        (session["user_id"], limit),
    ).fetchall()

    items = []
    for row in rows:
        diff = (date.fromisoformat(row["due_date"]) - today).days
        at = f" at {format_time(row['due_time'])}" if row["due_time"] else ""
        if diff < 0:
            level = "overdue"
            message = f"Overdue by {-diff} day{'s' if diff < -1 else ''}"
        elif diff == 0:
            level = "today"
            message = f"Due today{at}"
        elif diff == 1:
            level = "soon"
            message = f"Due tomorrow{at}"
        else:
            level = "soon"
            message = f"Due in {diff} days{at}"
        items.append({
            "id": row["id"], "title": row["title"], "priority": row["priority"],
            "level": level, "message": message,
        })
    return jsonify({"count": len(items), "notifications": items})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=True)
