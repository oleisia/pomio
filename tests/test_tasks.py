import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import app
from db import get_db, init_db


class TaskTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        config_patch = patch.dict(app.config, {
            "DATABASE": Path(directory.name) / "pomio.sqlite3",
            "SECRET_KEY": "test-secret",
            "TESTING": True,
        })
        config_patch.start()
        self.addCleanup(config_patch.stop)
        with app.app_context():
            init_db()
        self.client = app.test_client()
        self.client.get("/")

    def test_create_list_edit_complete_reopen_and_delete(self):
        self.assertEqual(self.client.get("/tasks").get_json(), [])
        response = self.client.post("/tasks", json={"title": "  Write demo notes  "})
        self.assertEqual(response.status_code, 201)
        task = response.get_json()
        self.assertEqual(task["title"], "Write demo notes")
        self.assertIs(task["completed"], False)
        path = f"/tasks/{task['id']}"
        self.assertEqual(self.client.get("/tasks").get_json(), [task])

        edited = self.client.patch(path, json={"title": "Practice demo"})
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.get_json()["title"], "Practice demo")
        self.assertIs(edited.get_json()["completed"], False)
        done = self.client.patch(path, json={"completed": True}).get_json()
        self.assertEqual(done["title"], "Practice demo")
        self.assertIs(done["completed"], True)
        self.assertIs(self.client.patch(path, json={"completed": False}).get_json()["completed"], False)
        self.assertEqual(self.client.delete(path).status_code, 204)
        self.assertEqual(self.client.get("/tasks").get_json(), [])
        self.assertEqual(self.client.delete(path).status_code, 404)

    def test_other_profile_cannot_list_edit_or_delete_task(self):
        task = self.client.post("/tasks", json={"title": "My task"}).get_json()
        other = app.test_client()
        other_task = other.post("/tasks", json={"title": "Other task"}).get_json()
        path = f"/tasks/{task['id']}"
        self.assertEqual(other.get("/tasks").get_json(), [other_task])
        self.assertEqual(other.patch(path, json={"completed": True}).status_code, 404)
        self.assertEqual(other.delete(path).status_code, 404)
        self.assertEqual(self.client.get("/tasks").get_json(), [task])

    def test_invalid_inputs_leave_tasks_unchanged(self):
        for payload in ({}, [], {"title": "   "}, {"title": 5}, {"title": "a" * 201},
                        {"title": "Task", "profile_id": 5}):
            with self.subTest(create=payload):
                self.assertEqual(self.client.post("/tasks", json=payload).status_code, 400)
        self.assertEqual(self.client.post("/tasks", data="{", content_type="application/json").status_code, 400)
        self.assertEqual(self.client.get("/tasks").get_json(), [])

        task = self.client.post("/tasks", json={"title": "Read O'Reilly"}).get_json()
        path = f"/tasks/{task['id']}"
        for payload in ({}, {"title": None}, {"completed": "true"}, {"completed": 1}, {"label_id": 2}):
            with self.subTest(update=payload):
                self.assertEqual(self.client.patch(path, json=payload).status_code, 400)
        self.assertEqual(self.client.get("/tasks").get_json(), [task])

    def test_deleting_task_keeps_existing_timer_session(self):
        task = self.client.post("/tasks", json={"title": "Study"}).get_json()
        with self.client.session_transaction() as session:
            profile_id = session["profile_id"]
        with app.app_context():
            connection = get_db()
            with connection:
                connection.execute(
                    "INSERT INTO sessions (profile_id, task_id, duration) VALUES (?, ?, ?)",
                    (profile_id, task["id"], 25),
                )
        self.assertEqual(self.client.delete(f"/tasks/{task['id']}").status_code, 204)
        with app.app_context():
            row = get_db().execute("SELECT profile_id, task_id, duration FROM sessions").fetchone()
            self.assertEqual(tuple(row), (profile_id, None, 25))
