"""Database helpers: connection handling, schema creation and demo data."""
import os
import sqlite3
from datetime import date, timedelta

from flask import current_app, g
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "demo1234"


def get_db():
    """Return the SQLite connection for the current request."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_app(app):
    app.teardown_appcontext(close_db)


def init_db():
    """Create the tables if they do not exist yet."""
    db = get_db()
    with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as f:
        db.executescript(f.read())
    db.commit()


def seed_demo_data():
    """Insert a demo user and sample tasks (only when the database is empty).

    Dates are relative to today, so the demo always shows overdue,
    due-today and upcoming tasks.
    """
    db = get_db()
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0:
        return

    cur = db.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        ("Demo User", DEMO_EMAIL, generate_password_hash(DEMO_PASSWORD)),
    )
    user_id = cur.lastrowid
    today = date.today()

    def day(offset):
        return (today + timedelta(days=offset)).isoformat()

    # (title, description, priority, day offset, time, completed)
    samples = [
        ("Submit project proposal", "Send the final PDF to the review committee.", "High", -1, "17:00", 0),
        ("Pay electricity bill", "Use the online portal. Keep the receipt.", "High", -2, None, 0),
        ("Team stand-up meeting", "Share progress and blockers.", "Medium", 0, "10:00", 1),
        ("Finish quarterly report", "Add the sales charts and executive summary.", "High", 0, "15:00", 0),
        ("Reply to client emails", "Clear the inbox before the end of the day.", "Medium", 0, "12:30", 0),
        ("Evening workout", "30 minutes of cardio and stretching.", "Low", 0, "18:30", 0),
        ("Buy groceries", "Milk, eggs, vegetables, rice and fruit.", "Low", 1, None, 0),
        ("Dentist appointment", "Bring the insurance card.", "Medium", 2, "11:30", 0),
        ("Prepare presentation slides", "Ten slides for the Friday client demo.", "High", 4, "09:00", 0),
        ("Renew library books", "Three books are due back this week.", "Low", 6, None, 0),
        ("Plan weekend trip", "Pick a destination and check train tickets.", "Low", 10, None, 0),
        ("Book flight tickets", "Compare prices for the conference trip.", "Medium", 14, None, 0),
        ("Read chapter 5 of Python book", "Take notes on decorators.", "Medium", -3, None, 1),
    ]
    for title, desc, priority, offset, time, done in samples:
        db.execute(
            """INSERT INTO tasks
               (user_id, title, description, priority, due_date, due_time, completed, completed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (user_id, title, desc, priority, day(offset), time, done,
             day(offset) + " 09:00:00" if done else None),
        )
    db.commit()
