import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import app
from db import init_db


class LabelTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        config = patch.dict(app.config, {
            "DATABASE": Path(directory.name) / "pomio.sqlite3",
            "SECRET_KEY": "test-secret",
            "TESTING": True,
        })
        config.start()
        self.addCleanup(config.stop)
        with app.app_context():
            init_db()
        self.client = app.test_client()
        self.client.get("/")

    def create_label(self, name="Study", color="#3366ff"):
        response = self.client.post("/labels", json={"name": name, "color": color})
        self.assertEqual(response.status_code, 201)
        return response.get_json()

    def create_task(self, **fields):
        response = self.client.post("/tasks", json={"title": "Practice", **fields})
        self.assertEqual(response.status_code, 201)
        return response.get_json()

    def test_label_crud(self):
        self.assertEqual(self.client.get("/labels").get_json(), [])
        label = self.create_label("  Study  ", "#AA00FF")
        self.assertEqual(label, {"id": label["id"], "name": "Study", "color": "#aa00ff"})
        path = f"/labels/{label['id']}"
        renamed = self.client.patch(path, json={"name": "O'Reilly"})
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(renamed.get_json()["color"], "#aa00ff")
        recolored = self.client.patch(path, json={"color": "#ffffff"})
        self.assertEqual(recolored.status_code, 200)
        self.assertEqual(recolored.get_json()["name"], "O'Reilly")
        self.assertEqual(self.client.get("/labels").get_json(), [recolored.get_json()])
        self.assertEqual(self.client.delete(path).status_code, 204)
        self.assertEqual(self.client.get("/labels").get_json(), [])
        self.assertEqual(self.client.delete(path).status_code, 404)

    def test_label_limit_per_profile_and_frees_slot(self):
        labels = [self.create_label(f"Label {index}") for index in range(10)]
        payload = {"name": "Extra", "color": "#000000"}
        response = self.client.post("/labels", json=payload)
        self.assertEqual(response.status_code, 409)
        self.assertIn("10 labels", response.get_json()["error"])
        self.assertEqual(self.client.get("/labels").get_json(), labels)
        self.assertEqual(app.test_client().post("/labels", json=payload).status_code, 201)
        self.assertEqual(self.client.delete(f"/labels/{labels[0]['id']}").status_code, 204)
        self.create_label("Replacement")

    def test_invalid_label_input(self):
        for payload in ([], {}, {"name": "Study"}, {"color": "#3366ff"},
                        {"name": " ", "color": "#3366ff"},
                        {"name": 5, "color": "#3366ff"},
                        {"name": "a" * 41, "color": "#3366ff"},
                        {"name": "Study", "color": "#abc"},
                        {"name": "Study", "color": "#zzzzzz"},
                        {"name": "Study", "color": None},
                        {"name": "Study", "color": "#3366ff", "profile_id": 1}):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post("/labels", json=payload).status_code, 400)
        label = self.create_label()
        path = f"/labels/{label['id']}"
        for payload in ({}, {"name": None}, {"color": "red"}):
            with self.subTest(update=payload):
                self.assertEqual(self.client.patch(path, json=payload).status_code, 400)
        self.assertEqual(self.client.get("/labels").get_json(), [label])

    def test_task_assignment_and_labels_survive_refresh(self):
        first = self.create_label()
        second = self.create_label("Work")
        task = self.create_task(label_id=first["id"])
        path = f"/tasks/{task['id']}"
        self.assertEqual(task["label_id"], first["id"])
        response = self.client.patch(path, json={"label_id": second["id"]})
        self.assertEqual(response.status_code, 200)
        response = self.client.patch(path, json={"completed": True})
        self.assertEqual(response.get_json()["label_id"], second["id"])

        cookie_name = app.config["SESSION_COOKIE_NAME"]
        refreshed = app.test_client()
        refreshed.set_cookie(cookie_name, self.client.get_cookie(cookie_name).value)
        self.assertEqual(refreshed.get("/").status_code, 200)
        self.assertEqual(refreshed.get("/labels").get_json(), [first, second])
        self.assertEqual(refreshed.get("/tasks").get_json(), [response.get_json()])
        removed = refreshed.patch(path, json={"label_id": None})
        self.assertEqual(removed.status_code, 200)
        self.assertIsNone(removed.get_json()["label_id"])

    def test_label_deletion_detaches_tasks_and_preserves_other_labels(self):
        first = self.create_label()
        second = self.create_label("Work")
        self.create_task(label_id=first["id"])
        self.create_task(label_id=first["id"])
        unaffected = self.create_task(label_id=second["id"])
        self.assertEqual(self.client.delete(f"/labels/{first['id']}").status_code, 204)
        saved = self.client.get("/tasks").get_json()
        self.assertEqual([task["label_id"] for task in saved], [None, None, second["id"]])
        self.assertEqual(saved[-1], unaffected)
        self.assertEqual(self.client.get("/labels").get_json(), [second])

    def test_profile_isolation_and_invalid_task_assignments(self):
        label = self.create_label()
        labeled_task = self.create_task(label_id=label["id"])
        other = app.test_client()
        other_task = other.post("/tasks", json={"title": "Other"}).get_json()
        path = f"/labels/{label['id']}"
        self.assertEqual(other.get("/labels").get_json(), [])
        self.assertEqual(other.patch(path, json={"name": "Taken"}).status_code, 404)
        self.assertEqual(other.delete(path).status_code, 404)
        self.assertEqual(other.post("/tasks", json={"title": "Taken", "label_id": label["id"]}).status_code, 400)
        other_path = f"/tasks/{other_task['id']}"
        for label_id in (label["id"], 1000, True, 0, "1", 2**63):
            with self.subTest(label_id=label_id):
                self.assertEqual(other.patch(other_path, json={"label_id": label_id}).status_code, 400)
        self.assertEqual(other.get("/tasks").get_json(), [other_task])
        self.assertEqual(self.client.get("/labels").get_json(), [label])
        self.assertEqual(self.client.get("/tasks").get_json(), [labeled_task])
