import os
from datetime import timedelta

from flask import Flask, abort, render_template

import db
from labels import labels
from profiles import get_or_create_profile
from settings import DEFAULT_TIMER_PREFERENCES, settings
from tasks import tasks
from themes import DEFAULT_BACKGROUND, THEMES

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("POMIO_SECRET_KEY"),
    SESSION_COOKIE_NAME="pomio_session",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("POMIO_COOKIE_SECURE") != "0",
    PERMANENT_SESSION_LIFETIME=timedelta(days=365),
)
db.init_app(app)
app.register_blueprint(tasks)
app.register_blueprint(labels)
app.register_blueprint(settings)

@app.route("/")
def home():
    if not app.secret_key:
        abort(503, description="Set POMIO_SECRET_KEY before starting Pomio.")
    get_or_create_profile()
    return render_template(
        "index.html", timer_defaults=DEFAULT_TIMER_PREFERENCES,
        default_background=DEFAULT_BACKGROUND, themes=THEMES,
    )

if __name__ == "__main__":
    app.run()
