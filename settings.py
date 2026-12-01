from flask import Blueprint, g, jsonify, request

from db import get_db
from profiles import resolve_api_profile


settings = Blueprint("settings", __name__)
settings.before_request(resolve_api_profile)

DEFAULT_TIMER_PREFERENCES = {"focus_length": 25, "short_break": 5, "long_break": 15}


def read_timer_preferences(connection):
    row = connection.execute(
        "SELECT focus_length, short_break, long_break FROM settings WHERE profile_id = ?",
        (g.profile_id,),
    ).fetchone()
    return dict(row) if row is not None else DEFAULT_TIMER_PREFERENCES


@settings.get("/settings")
def get_settings():
    return jsonify(read_timer_preferences(get_db()))


@settings.patch("/settings")
def update_settings():
    fields = request.get_json(silent=True)
    if not isinstance(fields, dict) or not fields or fields.keys() - DEFAULT_TIMER_PREFERENCES.keys():
        return jsonify(error="Send a JSON object with focus_length, short_break, and/or long_break."), 400
    for name, value in fields.items():
        if type(value) is not int or not 1 <= value <= 120:
            return jsonify(error=f"{name} must be a whole number from 1 to 120 minutes."), 400

    connection = get_db()
    with connection:
        # Profiles normally have a settings row. Fill it in if an older profile lacks one.
        connection.execute(
            "INSERT INTO settings (profile_id) VALUES (?) ON CONFLICT (profile_id) DO NOTHING",
            (g.profile_id,),
        )
        connection.execute(
            "UPDATE settings SET focus_length = COALESCE(?, focus_length), "
            "short_break = COALESCE(?, short_break), long_break = COALESCE(?, long_break) "
            "WHERE profile_id = ?",
            (fields.get("focus_length"), fields.get("short_break"), fields.get("long_break"), g.profile_id),
        )
        preferences = read_timer_preferences(connection)
    return jsonify(preferences)
