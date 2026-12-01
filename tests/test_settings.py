import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import app
from db import get_db, init_db


DEFAULTS = {"focus_length": 25, "short_break": 5, "long_break": 15}


class SettingsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        config = patch.dict(app.config, {
            "DATABASE": Path(directory.name) / "pomio.sqlite3",
            "SECRET_KEY": "settings-test-key",
            "TESTING": True,
        })
        config.start()
        self.addCleanup(config.stop)
        with app.app_context():
            init_db()
        self.client = app.test_client()

    def test_new_profile_has_defaults(self):
        response = self.client.get("/settings")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), DEFAULTS)

    def test_update_and_reload_with_same_cookie(self):
        preferences = {"focus_length": 120, "short_break": 1, "long_break": 30}
        response = self.client.patch("/settings", json=preferences)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), preferences)

        cookie_name = app.config["SESSION_COOKIE_NAME"]
        refreshed = app.test_client()
        refreshed.set_cookie(cookie_name, self.client.get_cookie(cookie_name).value)
        self.assertEqual(refreshed.get("/").status_code, 200)
        self.assertEqual(refreshed.get("/settings").get_json(), preferences)
        self.assertEqual(refreshed.patch("/settings", json=DEFAULTS).get_json(), DEFAULTS)
        self.assertEqual(refreshed.get("/settings").get_json(), DEFAULTS)

    def test_partial_updates_preserve_other_preferences_and_settings_columns(self):
        self.client.get("/settings")
        with self.client.session_transaction() as session:
            profile_id = session["profile_id"]
        with app.app_context():
            connection = get_db()
            with connection:
                connection.execute("UPDATE settings SET background = ? WHERE profile_id = ?", ("night", profile_id))

        response = self.client.patch("/settings", json={"short_break": 8})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {**DEFAULTS, "short_break": 8})
        with app.app_context():
            row = get_db().execute("SELECT background FROM settings WHERE profile_id = ?", (profile_id,)).fetchone()
            self.assertEqual(row["background"], "night")

    def test_invalid_requests_leave_settings_unchanged(self):
        for invalid in (0, -1, 121, 1.0, 1.5, "25", True, None, []):
            with self.subTest(duration=invalid):
                response = self.client.patch("/settings", json={"focus_length": invalid, "short_break": 8})
                self.assertEqual(response.status_code, 400)
                self.assertIn("focus_length", response.get_json()["error"])
        for payload in ({}, [], {"background": "night"}, {"long_break": 45, "profile_id": 1}):
            self.assertEqual(self.client.patch("/settings", json=payload).status_code, 400)
        self.assertEqual(self.client.patch("/settings", data="{", content_type="application/json").status_code, 400)
        self.assertEqual(self.client.get("/settings").get_json(), DEFAULTS)

    def test_profiles_have_independent_settings(self):
        self.client.patch("/settings", json={"focus_length": 50})
        with self.client.session_transaction() as session:
            owner_id = session["profile_id"]
        other = app.test_client()
        path = f"/settings?profile_id={owner_id}"
        self.assertEqual(other.get(path).get_json(), DEFAULTS)
        self.assertEqual(other.patch(path, json={"long_break": 20}).get_json(), {**DEFAULTS, "long_break": 20})
        self.assertEqual(self.client.get("/settings").get_json(), {**DEFAULTS, "focus_length": 50})

    def test_legacy_profile_without_settings_can_read_and_update(self):
        self.client.get("/settings")
        with self.client.session_transaction() as session:
            profile_id = session["profile_id"]
        with app.app_context():
            connection = get_db()
            with connection:
                connection.execute("DELETE FROM settings WHERE profile_id = ?", (profile_id,))
        self.assertEqual(self.client.get("/settings").get_json(), DEFAULTS)
        self.assertEqual(self.client.patch("/settings", json={"long_break": 20}).get_json(), {**DEFAULTS, "long_break": 20})
        self.assertEqual(self.client.get("/settings").get_json()["long_break"], 20)
