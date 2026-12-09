from flask import Blueprint, g, jsonify, request

from db import execute, get_db, transaction
from profiles import resolve_api_profile
from themes import DEFAULT_BACKGROUND, THEMES


settings = Blueprint("settings", __name__)
settings.before_request(resolve_api_profile)

DEFAULT_TIMER_PREFERENCES = {"focus_length": 25, "short_break": 5, "long_break": 15}
DEFAULT_SETTINGS = {**DEFAULT_TIMER_PREFERENCES, "background": DEFAULT_BACKGROUND}


def read_settings(connection):
    row = execute(
        connection,
        "SELECT focus_length, short_break, long_break, background FROM settings WHERE profile_id = ?",
        (g.profile_id,),
    ).fetchone()
    if row is None:
        return DEFAULT_SETTINGS
    preferences = dict(row)
    if preferences["background"] not in THEMES:
        preferences["background"] = DEFAULT_BACKGROUND
    return preferences


@settings.get("/settings")
def get_settings():
    return jsonify(read_settings(get_db()))


@settings.patch("/settings")
def update_settings():
    fields = request.get_json(silent=True)
    if not isinstance(fields, dict) or not fields or fields.keys() - DEFAULT_SETTINGS.keys():
        return jsonify(error="Send one or more of focus_length, short_break, long_break, and background."), 400
    for name, value in fields.items():
        if name == "background":
            if not isinstance(value, str) or value not in THEMES:
                return jsonify(error="Choose a supported background theme."), 400
        elif type(value) is not int or not 1 <= value <= 120:
            return jsonify(error=f"{name} must be a whole number from 1 to 120 minutes."), 400

    connection = get_db()
    with transaction(connection):
        # Profiles normally have a settings row. Fill it in if an older profile lacks one.
        execute(
            connection,
            "INSERT INTO settings (profile_id, background) VALUES (?, ?) ON CONFLICT (profile_id) DO NOTHING",
            (g.profile_id, DEFAULT_BACKGROUND),
        )
        execute(
            connection,
            "UPDATE settings SET focus_length = COALESCE(?, focus_length), "
            "short_break = COALESCE(?, short_break), long_break = COALESCE(?, long_break), "
            "background = COALESCE(?, background) "
            "WHERE profile_id = ?",
            (fields.get("focus_length"), fields.get("short_break"), fields.get("long_break"),
             fields.get("background"), g.profile_id),
        )
        preferences = read_settings(connection)
    return jsonify(preferences)
