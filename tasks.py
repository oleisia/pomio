from flask import Blueprint, abort, g, jsonify, request

from db import execute, get_db, insert_id, transaction
from labels import find_label
from profiles import resolve_api_profile


tasks = Blueprint("tasks", __name__)
tasks.before_request(resolve_api_profile)
TASK_COLUMNS = "id, title, completed, created_at, label_id"
MAX_TITLE_LENGTH = 200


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
    label_id = data.get("label_id")
    if label_id is not None and (type(label_id) is not int or not 0 < label_id < 2**63):
        abort(400, description="Label ID must be a positive integer or null.")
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
    row = execute(
        connection,
        f"SELECT {TASK_COLUMNS} FROM tasks WHERE id = ? AND profile_id = ?",
        (task_id, g.profile_id),
    ).fetchone()
    if row is None:
        abort(404, description="Task not found.")
    return row


def validate_task_label(connection, label_id):
    if label_id is not None:
        if find_label(connection, g.profile_id, label_id) is None:
            abort(400, description="Choose an existing label from your profile.")


@tasks.get("/tasks")
def list_tasks():
    rows = execute(
        get_db(),
        f"SELECT {TASK_COLUMNS} FROM tasks WHERE profile_id = ? ORDER BY id",
        (g.profile_id,),
    )
    return jsonify([serialize_task(row) for row in rows])


@tasks.post("/tasks")
def create_task():
    fields = read_task_fields({"title", "label_id"}, required={"title"})
    label_id = fields.get("label_id")
    connection = get_db()
    with transaction(connection, label_profile=g.profile_id if label_id is not None else None):
        validate_task_label(connection, label_id)
        task_id = insert_id(
            connection,
            "INSERT INTO tasks (profile_id, title, label_id) VALUES (?, ?, ?)",
            (g.profile_id, fields["title"], label_id),
        )
        task = serialize_task(owned_task(connection, task_id))
    return jsonify(task), 201


@tasks.patch("/tasks/<int:task_id>")
def update_task(task_id):
    fields = read_task_fields({"title", "completed", "label_id"})
    if not 0 < task_id < 2**63:
        abort(404, description="Task not found.")
    connection = get_db()
    completed = int(fields["completed"]) if "completed" in fields else None
    label_profile = g.profile_id if fields.get("label_id") is not None else None
    with transaction(connection, label_profile=label_profile):
        validate_task_label(connection, fields.get("label_id"))
        execute(
            connection,
            "UPDATE tasks SET title = COALESCE(?, title), completed = COALESCE(?, completed), "
            "label_id = CASE WHEN ? THEN ? ELSE label_id END "
            "WHERE id = ? AND profile_id = ?",
            (fields.get("title"), completed, "label_id" in fields,
             fields.get("label_id"), task_id, g.profile_id),
        )
        task = serialize_task(owned_task(connection, task_id))
    return jsonify(task)


@tasks.delete("/tasks/<int:task_id>")
def delete_task(task_id):
    if not 0 < task_id < 2**63:
        abort(404, description="Task not found.")
    connection = get_db()
    with transaction(connection):
        # Keep historical timer sessions when their task is removed.
        execute(
            connection,
            "UPDATE sessions SET task_id = NULL WHERE task_id = ? AND profile_id = ?",
            (task_id, g.profile_id),
        )
        cursor = execute(
            connection,
            "DELETE FROM tasks WHERE id = ? AND profile_id = ?", (task_id, g.profile_id)
        )
        if cursor.rowcount == 0:
            abort(404, description="Task not found.")
    return "", 204
