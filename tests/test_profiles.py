import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import app
from db import get_db, init_db


class ProfileTests(unittest.TestCase):
    def setUp(self):
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        config_patch = patch.dict(app.config, {
            "DATABASE": Path(temporary_directory.name) / "pomio.sqlite3",
            "SECRET_KEY": secrets.token_hex(32),
            "SESSION_COOKIE_SECURE": True,
            "TESTING": True,
        })
        config_patch.start()
        self.addCleanup(config_patch.stop)
        with app.app_context():
            init_db()

    def profile_id(self, client):
        with client.session_transaction() as session:
            self.assertTrue(session.permanent)
            return session["profile_id"]

    def test_first_visit_creates_profile_and_default_settings(self):
        client = app.test_client()
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        cookie = response.headers["Set-Cookie"]
        for attribute in ("Expires=", "Secure", "HttpOnly", "SameSite=Lax"):
            self.assertIn(attribute, cookie)
        profile_id = self.profile_id(client)
        self.assertGreater(profile_id, 0)
        with app.app_context():
            connection = get_db()
            self.assertEqual(connection.execute("SELECT id FROM profiles").fetchone()[0], profile_id)
            self.assertEqual(connection.execute("SELECT count(*) FROM profiles").fetchone()[0], 1)
            settings = connection.execute(
                "SELECT focus_length, short_break, long_break FROM settings WHERE profile_id = ?",
                (profile_id,),
            ).fetchone()
            self.assertEqual(tuple(settings), (25, 5, 15))

    def test_refresh_and_reopening_with_saved_cookie_reuse_profile(self):
        client = app.test_client()
        client.get("/")
        profile_id = self.profile_id(client)
        client.get("/")
        self.assertEqual(self.profile_id(client), profile_id)

        cookie_name = app.config["SESSION_COOKIE_NAME"]
        saved_cookie = client.get_cookie(cookie_name)
        self.assertIsNotNone(saved_cookie.expires)
        reopened = app.test_client()
        reopened.set_cookie(cookie_name, saved_cookie.value)
        reopened.get("/")
        self.assertEqual(self.profile_id(reopened), profile_id)
        with app.app_context():
            for table in ("profiles", "settings"):
                self.assertEqual(get_db().execute(f"SELECT count(*) FROM {table}").fetchone()[0], 1)

    def test_independent_client_ignores_profile_id_in_query(self):
        first = app.test_client()
        first.get("/")
        first_profile_id = self.profile_id(first)
        independent = app.test_client()
        independent.get("/", query_string={"profile_id": first_profile_id})
        self.assertNotEqual(self.profile_id(independent), first_profile_id)

    def test_invalid_cookie_cannot_claim_a_profile(self):
        first = app.test_client()
        first.get("/")
        cookie_name = app.config["SESSION_COOKIE_NAME"]
        invalid_cookie = first.get_cookie(cookie_name).value + "tampered"
        independent = app.test_client()
        independent.set_cookie(cookie_name, invalid_cookie)
        independent.get("/")
        self.assertNotEqual(self.profile_id(independent), self.profile_id(first))

    def test_signed_session_with_missing_or_invalid_id_creates_profile(self):
        for session_data in ({}, {"profile_id": "invalid"}, {"profile_id": 2**63}):
            with self.subTest(session_data=session_data):
                client = app.test_client()
                with client.session_transaction() as session:
                    session.permanent = True
                    session.update(session_data)
                self.assertEqual(client.get("/").status_code, 200)
                self.assertIs(type(self.profile_id(client)), int)

    def test_cookie_for_deleted_profile_gets_a_new_profile(self):
        client = app.test_client()
        client.get("/")
        deleted_id = self.profile_id(client)
        with app.app_context():
            connection = get_db()
            with connection:
                connection.execute("DELETE FROM profiles WHERE id = ?", (deleted_id,))

        self.assertEqual(client.get("/").status_code, 200)
        replacement_id = self.profile_id(client)
        self.assertNotEqual(replacement_id, deleted_id)
        with app.app_context():
            settings = get_db().execute(
                "SELECT profile_id FROM settings WHERE profile_id = ?", (replacement_id,)
            ).fetchone()
            self.assertIsNotNone(settings)

    def test_local_http_cookie_and_timer_assets(self):
        with patch.dict(app.config, {"SESSION_COOKIE_SECURE": False}):
            client = app.test_client()
            response = client.get("/")
            self.assertEqual(response.status_code, 200)
            self.assertFalse(client.get_cookie(app.config["SESSION_COOKIE_NAME"]).secure)
            self.assertIn(b'id="timer-display"', response.data)
            with client.get("/static/js/timer.js") as asset:
                self.assertEqual(asset.status_code, 200)

    def test_missing_secret_returns_configuration_error(self):
        with patch.dict(app.config, {"SECRET_KEY": None}):
            response = app.test_client().get("/")
            self.assertEqual(response.status_code, 503)
            self.assertIn(b"POMIO_SECRET_KEY", response.data)
