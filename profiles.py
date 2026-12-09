import secrets

from flask import current_app, g, jsonify, session

from db import execute, get_db, transaction
from themes import DEFAULT_BACKGROUND


def resolve_api_profile():
    if not current_app.secret_key:
        return jsonify(error="Set POMIO_SECRET_KEY before starting Pomio."), 503
    g.profile_id = get_or_create_profile()


def get_or_create_profile():
    """Resolve a profile from the signed session or create one with defaults."""
    connection = get_db()
    profile_id = session.get("profile_id")
    if type(profile_id) is int and 0 < profile_id < 2**63:
        existing_profile = execute(
            connection,
            "SELECT id FROM profiles WHERE id = ?", (profile_id,)
        ).fetchone()
        if existing_profile is not None:
            return profile_id

    with transaction(connection):
        while True:
            # Profile keys are signed 64-bit values.
            profile_id = secrets.randbelow(2**63 - 1) + 1
            inserted = execute(
                connection,
                "INSERT INTO profiles (id) VALUES (?) ON CONFLICT (id) DO NOTHING",
                (profile_id,),
            )
            if inserted.rowcount == 1:
                break
        execute(
            connection,
            "INSERT INTO settings (profile_id, background) VALUES (?, ?)",
            (profile_id, DEFAULT_BACKGROUND),
        )

    session["profile_id"] = profile_id
    session.permanent = True
    return profile_id
