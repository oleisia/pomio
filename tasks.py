from flask import Blueprint, abort, current_app, g, jsonify, request

from db import get_db
from profiles import get_or_create_profile


tasks = Blueprint("tasks", __name__)
TASK_COLUMNS = "id, title, completed, created_at"
MAX_TITLE_LENGTH = 200


@tasks.before_request
def resolve_task_profile():
    if not current_app.secret_key:
        return jsonify(error="Set POMIO_SECRET_KEY before starting Pomio."), 503
    g.profile_id = get_or_create_profile()


def read_task_fields(allowed, *, required=frozenset()):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data or data.keys() - allowed or required - data.keys():
        abort(400, description="Send a JSON object with the supported task fields.")

    if "title" in data:
        title = data["title"]
        if not isinstance(title, str):
            abort(400, description="Task title must be text.")
        title = title.strip()
        if not 1 <= len(title) <= MAX_TITLE_LENGTH or "\x00" in title:
            abort(400, description="Task title must contain 1 to 200 characters.")
        try:
            title.encode("utf-8")
        except UnicodeEncodeError:
            abort(400, description="Task title must be valid Unicode text.")
        data["title"] = title

    if "completed" in data and type(data["completed"]) is not bool:
        abort(400, description="Completed must be true or false.")
    return data


@tasks.errorhandler(400)
@tasks.errorhandler(404)
def task_error(error):
    return jsonify(error=error.description), error.code


def serialize_task(row):
    task = dict(row)
    task["completed"] = bool(task["completed"])
    return task


def owned_task(connection, task_id):
    if not 0 < task_id < 2**63:
        abort(404, description="Task not found.")
    row = connection.execute(
        f"SELECT {TASK_COLUMNS} FROM tasks WHERE id = ? AND profile_id = ?",
        (task_id, g.profile_id),
    ).fetchone()
    if row is None:
        abort(404, description="Task not found.")
    return row


@tasks.get("/tasks")
def list_tasks():
    rows = get_db().execute(
        f"SELECT {TASK_COLUMNS} FROM tasks WHERE profile_id = ? ORDER BY id",
        (g.profile_id,),
    )
    return jsonify([serialize_task(row) for row in rows])


@tasks.post("/tasks")
def create_task():
    fields = read_task_fields({"title"}, required={"title"})
    connection = get_db()
    with connection:
        cursor = connection.execute(
            "INSERT INTO tasks (profile_id, title) VALUES (?, ?)",
            (g.profile_id, fields["title"]),
        )
        task = serialize_task(owned_task(connection, cursor.lastrowid))
    return jsonify(task), 201


@tasks.patch("/tasks/<int:task_id>")
def update_task(task_id):
    fields = read_task_fields({"title", "completed"})
    if not 0 < task_id < 2**63:
        abort(404, description="Task not found.")
    connection = get_db()
    with connection:
        connection.execute(
            "UPDATE tasks SET title = COALESCE(?, title), completed = COALESCE(?, completed) "
            "WHERE id = ? AND profile_id = ?",
            (fields.get("title"), fields.get("completed"), task_id, g.profile_id),
        )
        task = serialize_task(owned_task(connection, task_id))
    return jsonify(task)


@tasks.delete("/tasks/<int:task_id>")
def delete_task(task_id):
    if not 0 < task_id < 2**63:
        abort(404, description="Task not found.")
    connection = get_db()
    with connection:
        # Keep historical timer sessions when their task is removed.
        connection.execute(
            "UPDATE sessions SET task_id = NULL WHERE task_id = ? AND profile_id = ?",
            (task_id, g.profile_id),
        )
        cursor = connection.execute(
            "DELETE FROM tasks WHERE id = ? AND profile_id = ?", (task_id, g.profile_id)
        )
        if cursor.rowcount == 0:
            abort(404, description="Task not found.")
    return "", 204
