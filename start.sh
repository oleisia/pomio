#!/bin/sh
set -eu

: "${POMIO_SECRET_KEY:?Set POMIO_SECRET_KEY in the service environment}"
: "${PORT:?Set PORT in the service environment}"

export FLASK_DEBUG=0
export POMIO_COOKIE_SECURE=1

python -m flask --app app init-db
exec gunicorn --bind "0.0.0.0:$PORT" app:app
