import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from app import app
from db import execute, get_db, transaction


class PostgresConfigurationTests(unittest.TestCase):
    def test_empty_database_url_fails_instead_of_opening_sqlite(self):
        with patch.dict(app.config, {"DATABASE_URL": ""}):
            result = app.test_cli_runner().invoke(args=["init-db"])
        self.assertNotEqual(result.exit_code, 0)
        self.assertEqual(str(result.exception), "DATABASE_URL is empty.")
        self.assertEqual(result.output, "Pomio database engine: PostgreSQL\n")


@unittest.skipUnless(os.environ.get("TEST_DATABASE_URL"), "Set TEST_DATABASE_URL for PostgreSQL tests")
class PostgresIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.schema = f"pomio_test_{uuid4().hex}"
        config = patch.dict(app.config, {
            "DATABASE_URL": os.environ["TEST_DATABASE_URL"],
            "POSTGRES_SCHEMA": self.schema,
            "SECRET_KEY": "postgres-integration-test",
            "TESTING": True,
        })
        config.start()
        self.addCleanup(config.stop)
        self.initialize()
        self.addCleanup(self.drop_schema)

    def initialize(self):
        result = app.test_cli_runner().invoke(args=["init-db"])
        self.assertEqual(result.exit_code, 0, result.exception)
        self.assertEqual(
            result.output,
            "Pomio database engine: PostgreSQL\nInitialized the Pomio database.\n",
        )

    def drop_schema(self):
        from psycopg import sql

        with app.app_context():
            get_db().execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(self.schema)))

    def test_profile_task_label_and_settings_lifecycle(self):
        owner = app.test_client()
        outsider = app.test_client()
        self.assertEqual(owner.get("/").status_code, 200)
        label = owner.post("/labels", json={"name": "Study", "color": "#3366ff"})
        self.assertEqual(label.status_code, 201)
        label_id = label.json["id"]
        task = owner.post("/tasks", json={"title": "Review notes", "label_id": label_id})
        self.assertEqual(task.status_code, 201)
        self.assertRegex(task.json["created_at"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
        task_url = f"/tasks/{task.json['id']}"
        self.assertIs(owner.patch(task_url, json={"completed": True}).json["completed"], True)
        self.assertEqual(owner.patch(task_url, json={"label_id": None}).json["label_id"], None)
        self.assertEqual(owner.patch(task_url, json={"label_id": label_id}).json["label_id"], label_id)
        self.assertEqual(outsider.get("/tasks").json, [])
        self.assertEqual(outsider.patch(task_url, json={"completed": False}).status_code, 404)
        self.assertEqual(outsider.post("/tasks", json={"title": "Other", "label_id": label_id}).status_code, 400)
        preferences = owner.patch("/settings", json={"background": "midnight", "focus_length": 42})
        self.assertEqual(preferences.status_code, 200)
        self.assertEqual(outsider.get("/settings").json["focus_length"], 25)
        self.initialize()
        self.assertEqual(owner.get("/settings").json, preferences.json)
        self.assertEqual(owner.delete(f"/labels/{label_id}").status_code, 204)
        self.assertIsNone(owner.get("/tasks").json[0]["label_id"])
        with owner.session_transaction() as session:
            profile_id = session["profile_id"]
        with app.app_context():
            execute(get_db(), "INSERT INTO sessions (profile_id, task_id, duration) VALUES (?, ?, ?)",
                    (profile_id, task.json["id"], 25))
        self.assertEqual(owner.delete(task_url).status_code, 204)
        with app.app_context():
            history = execute(get_db(), "SELECT task_id, duration FROM sessions").fetchone()
            self.assertEqual(history, {"task_id": None, "duration": 25})

    def test_concurrent_label_creation_respects_profile_limit(self):
        owner = app.test_client()
        label = {"name": "Study", "color": "#3366ff"}
        for _ in range(9):
            self.assertEqual(owner.post("/labels", json=label).status_code, 201)
        cookie_name = app.config["SESSION_COOKIE_NAME"]
        cookie_value = owner.get_cookie(cookie_name).value
        ready = Barrier(2, timeout=10)

        def create_label():
            client = app.test_client()
            client.set_cookie(cookie_name, cookie_value)
            ready.wait()
            return client.post("/labels", json=label).status_code

        with ThreadPoolExecutor(max_workers=2) as workers:
            statuses = list(workers.map(lambda _: create_label(), range(2)))
        self.assertCountEqual(statuses, [201, 409])
        self.assertEqual(len(owner.get("/labels").json), 10)

    def test_tls_constraints_and_rollback(self):
        from psycopg.errors import ForeignKeyViolation

        with app.app_context():
            connection = get_db()
            self.assertTrue(connection.pgconn.ssl_in_use)
            with transaction(connection):
                execute(connection, "INSERT INTO profiles (id) VALUES (?), (?)", (1, 2))
                execute(connection, "INSERT INTO labels (profile_id, name, color) VALUES (?, ?, ?)",
                        (1, "Study", "#3366ff"))
            with self.assertRaises(ForeignKeyViolation), transaction(connection):
                execute(connection, "INSERT INTO settings (profile_id) VALUES (?)", (2,))
                execute(connection, "INSERT INTO tasks (profile_id, title, label_id) VALUES (?, ?, ?)",
                        (2, "Cross-profile", 1))
            self.assertIsNone(execute(connection, "SELECT id FROM settings").fetchone())
            rows = execute(
                connection,
                "SELECT relname, relrowsecurity FROM pg_class "
                "WHERE relnamespace = current_schema()::regnamespace AND relkind = 'r'",
            ).fetchall()
            self.assertEqual(
                {row["relname"]: row["relrowsecurity"] for row in rows},
                dict.fromkeys(("profiles", "tasks", "labels", "sessions", "settings"), True),
            )
            api_roles = execute(
                connection,
                "SELECT rolname, has_schema_privilege(oid, current_schema(), 'USAGE') AS has_access "
                "FROM pg_roles WHERE rolname IN ('anon', 'authenticated')",
            ).fetchall()
            for role in api_roles:
                self.assertFalse(role["has_access"], role["rolname"])
