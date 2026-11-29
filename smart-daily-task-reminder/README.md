# Smart Daily Task Reminder System

A beginner-friendly task manager that helps you plan your day and never miss a deadline.
Built with **HTML, CSS and JavaScript** (frontend), **Python Flask** (backend) and **SQLite** (database).

## Features

| # | Feature | Where to find it |
|---|---------|------------------|
| 1 | User registration and login (hashed passwords, sessions) | `/register`, `/login` |
| 2 | Add, edit and delete tasks | "New task" button, Edit / Delete on each task |
| 3 | Due dates (with optional time) | Task form |
| 4 | Priority: High, Medium, Low (color-coded) | Task form, colored left edge on each task |
| 5 | Mark tasks as completed (and undo) | Round check button on each task |
| 6 | Daily dashboard: progress ring, stats, today / overdue / next 7 days | `/dashboard` |
| 7 | Deadline notifications: bell menu, popup message, optional desktop alerts | Bell icon in the header |
| 8 | Search and filter by text, status, priority, due date, plus sorting | `/tasks` |
| 9 | Responsive UI that works on phones, tablets and desktops | Everywhere |

## Project structure

```
smart-daily-task-reminder/
├── app.py               # Flask app: pages, JSON API, validation, security
├── database.py          # SQLite connection, schema setup, demo data
├── schema.sql           # Table definitions (users, tasks)
├── requirements.txt     # Python dependency (Flask)
├── README.md
├── LICENSE
├── .gitignore
├── instance/            # SQLite database is created here (git-ignored)
├── templates/           # HTML pages (Jinja2)
│   ├── base.html        # Header, task dialog, toasts
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html
│   ├── tasks.html
│   └── _flash.html      # Error messages for forms
├── static/
│   ├── css/style.css    # All styling and responsive rules
│   └── js/
│       ├── app.js       # Shared: API calls, task cards, dialog, reminders
│       ├── dashboard.js # Dashboard page logic
│       └── tasks.js     # Search and filter logic
└── tests/
    └── test_app.py      # 12 automated tests
```

## Requirements

- Python 3.9 or newer
- pip (comes with Python)

## Installation

1. Open a terminal in the project folder.

2. (Recommended) Create a virtual environment:

   ```bash
   # macOS / Linux
   python3 -m venv venv
   source venv/bin/activate

   # Windows (PowerShell)
   python -m venv venv
   venv\Scripts\Activate.ps1
   ```

3. Install the dependency:

   ```bash
   pip install -r requirements.txt
   ```

## Run the project

```bash
python app.py
```

Open **http://127.0.0.1:5000** in your browser.

The database file `instance/tasks.db` is created automatically on first run and filled with sample data.

> If port 5000 is already in use (common on macOS), run on another port:
> `PORT=5001 python app.py` (macOS/Linux) or `$env:PORT=5001; python app.py` (PowerShell).

## Demo account

| Email | Password |
|-------|----------|
| `demo@example.com` | `demo1234` |

The demo account has 13 sample tasks with dates relative to today, so you will always see
overdue, due-today and upcoming tasks. You can also create your own account on the Register page.

To reset everything to the original sample data, stop the server, delete `instance/tasks.db`, and start it again.

## How reminders work

- The bell icon shows how many tasks are **overdue** or **due within 3 days**.
- A popup appears when you open the app if anything needs attention.
- The list refreshes every minute while the page is open.
- Click **Turn on desktop alerts** in the bell menu to also get browser notifications for tasks that are overdue or due today.

Reminders work while the app is open in a browser tab. They are not sent by email or SMS.

## Run the tests

```bash
python -m unittest discover -s tests -v
```

Tests use a temporary database, so your real data is never changed.

## API overview

All endpoints require login and return JSON.

| Method | URL | Purpose |
|--------|-----|---------|
| GET | `/api/tasks?q=&status=&priority=&due=&sort=` | List, search and filter tasks |
| POST | `/api/tasks` | Create a task |
| GET / PUT / DELETE | `/api/tasks/<id>` | Read, update or delete a task |
| POST | `/api/tasks/<id>/toggle` | Mark completed or pending |
| GET | `/api/dashboard` | Stats and task groups for the dashboard |
| GET | `/api/notifications` | Overdue and upcoming deadlines |

Filter values: `status` = all, pending, completed, overdue. `priority` = all, High, Medium, Low.
`due` = all, today, week. `sort` = due, priority, newest.

## Security notes

- Passwords are stored as salted hashes (Werkzeug), never as plain text.
- Every state-changing request is protected with a CSRF token.
- Each user can only access their own tasks.
- All database queries are parameterized (no SQL injection).
- A secret key is generated on first run and saved in `instance/secret_key`.
  For production, set your own: `SECRET_KEY=your-long-random-value`.
- `app.py` runs Flask's development server with debug mode on. For a real deployment, use a
  production server such as Gunicorn or Waitress and turn debug off.

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `ModuleNotFoundError: No module named 'flask'` | Activate your virtual environment, then run `pip install -r requirements.txt` |
| `Address already in use` | Use another port, see "Run the project" |
| Want a clean database | Delete `instance/tasks.db` and restart |

## License

MIT. See `LICENSE`.
