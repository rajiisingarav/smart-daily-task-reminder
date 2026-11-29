"""Automated tests. Run with:  python -m unittest discover -s tests -v"""
import os
import re
import sys
import tempfile
import unittest
from datetime import date, timedelta

# Use a throw-away database so the real one is never touched.
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["TASKS_DB"] = _tmp.name
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app  # noqa: E402


class TaskAppTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.token = self.get_token("/login")

    def get_token(self, path):
        html = self.client.get(path).get_data(as_text=True)
        return re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)

    def login(self, email="demo@example.com", password="demo1234"):
        res = self.client.post("/login", data={"email": email, "password": password, "csrf_token": self.token})
        self.token = self.get_token("/dashboard") if res.status_code == 302 else self.token
        return res

    def api(self, method, url, json=None):
        return getattr(self.client, method)(url, json=json, headers={"X-CSRF-Token": self.token})

    def new_task(self, **extra):
        body = {"title": "Write tests", "due_date": date.today().isoformat(), "priority": "High"}
        body.update(extra)
        return self.api("post", "/api/tasks", body)

    # --- authentication -------------------------------------------------
    def test_pages_require_login(self):
        self.assertEqual(self.client.get("/dashboard").status_code, 302)
        self.assertEqual(self.client.get("/api/tasks").status_code, 401)

    def test_login_with_demo_account(self):
        self.assertEqual(self.login().status_code, 302)
        self.assertEqual(self.client.get("/dashboard").status_code, 200)

    def test_login_with_wrong_password(self):
        res = self.login(password="wrong")
        self.assertEqual(res.status_code, 200)
        self.assertIn("incorrect", res.get_data(as_text=True))

    def test_register_and_duplicate_email(self):
        data = {"name": "Alice", "email": "alice@example.com", "password": "secret1",
                "confirm": "secret1", "csrf_token": self.get_token("/register")}
        self.assertEqual(self.client.post("/register", data=data).status_code, 302)
        self.client.post("/logout", data={"csrf_token": self.get_token("/dashboard")})
        data["csrf_token"] = self.get_token("/register")
        res = self.client.post("/register", data=data)
        self.assertIn("already exists", res.get_data(as_text=True))

    def test_register_validation(self):
        data = {"name": "A", "email": "bad", "password": "123", "confirm": "456",
                "csrf_token": self.get_token("/register")}
        html = self.client.post("/register", data=data).get_data(as_text=True)
        for text in ("Enter your name", "valid email", "at least 6", "do not match"):
            self.assertIn(text, html)

    def test_csrf_blocks_forged_request(self):
        self.login()
        res = self.client.post("/api/tasks", json={"title": "x"})
        self.assertEqual(res.status_code, 400)

    # --- tasks ------------------------------------------------------------
    def test_task_crud(self):
        self.login()
        created = self.new_task(title="Buy milk", description="2 litres", due_time="09:30")
        self.assertEqual(created.status_code, 201)
        task = created.get_json()
        self.assertFalse(task["completed"])

        res = self.api("put", f"/api/tasks/{task['id']}", {
            "title": "Buy oat milk", "description": "", "priority": "Low",
            "due_date": date.today().isoformat(), "due_time": ""})
        self.assertEqual(res.get_json()["title"], "Buy oat milk")
        self.assertEqual(res.get_json()["priority"], "Low")

        toggled = self.api("post", f"/api/tasks/{task['id']}/toggle").get_json()
        self.assertTrue(toggled["completed"])
        self.assertFalse(self.api("post", f"/api/tasks/{task['id']}/toggle").get_json()["completed"])

        self.assertEqual(self.api("delete", f"/api/tasks/{task['id']}").status_code, 200)
        self.assertEqual(self.api("get", f"/api/tasks/{task['id']}").status_code, 404)

    def test_task_validation(self):
        self.login()
        res = self.api("post", "/api/tasks", {"title": " ", "priority": "Urgent", "due_date": "nope"})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(set(res.get_json()["errors"]), {"title", "priority", "due_date"})

    def test_users_cannot_see_each_other(self):
        self.login()
        task_id = self.new_task().get_json()["id"]
        self.client.post("/logout", data={"csrf_token": self.token})
        self.token = self.get_token("/register")
        self.client.post("/register", data={"name": "Bob", "email": "bob@example.com", "password": "secret1",
                                             "confirm": "secret1", "csrf_token": self.token})
        self.token = self.get_token("/dashboard")
        self.assertEqual(self.api("get", f"/api/tasks/{task_id}").status_code, 404)
        self.assertEqual(self.api("get", "/api/tasks").get_json()["count"], 0)

    def test_search_and_filters(self):
        self.login()
        today = date.today().isoformat()
        everything = self.api("get", f"/api/tasks?today={today}").get_json()["count"]
        self.assertGreaterEqual(everything, 10)

        found = self.api("get", "/api/tasks?q=report").get_json()["tasks"]
        self.assertTrue(found and all("report" in (t["title"] + t["description"]).lower() for t in found))

        high = self.api("get", "/api/tasks?priority=High").get_json()["tasks"]
        self.assertTrue(high and all(t["priority"] == "High" for t in high))

        overdue = self.api("get", f"/api/tasks?status=overdue&today={today}").get_json()["tasks"]
        self.assertTrue(overdue and all(t["due_date"] < today and not t["completed"] for t in overdue))

        done = self.api("get", "/api/tasks?status=completed").get_json()["tasks"]
        self.assertTrue(done and all(t["completed"] for t in done))

        week_end = (date.today() + timedelta(days=6)).isoformat()
        week = self.api("get", f"/api/tasks?due=week&today={today}").get_json()["tasks"]
        self.assertTrue(week and all(today <= t["due_date"] <= week_end for t in week))

    def test_like_wildcards_are_escaped(self):
        self.login()
        self.assertEqual(self.api("get", "/api/tasks?q=%25").get_json()["count"], 0)

    # --- dashboard & notifications ---------------------------------------
    def test_dashboard_and_notifications(self):
        self.login()
        today = date.today().isoformat()
        data = self.api("get", f"/api/dashboard?today={today}").get_json()
        self.assertEqual(data["stats"]["overdue"], 2)
        self.assertEqual(data["stats"]["today_total"], 4)
        self.assertEqual(data["stats"]["today_done"], 1)
        self.assertEqual(len(data["overdue_tasks"]), 2)

        notes = self.api("get", f"/api/notifications?today={today}").get_json()
        levels = [n["level"] for n in notes["notifications"]]
        self.assertEqual(levels.count("overdue"), 2)
        self.assertEqual(levels.count("today"), 3)
        self.assertIn("soon", levels)


if __name__ == "__main__":
    unittest.main()
