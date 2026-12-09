import re

from flask import Blueprint, abort, g, jsonify, request

from db import execute, get_db, insert_id, transaction
from profiles import resolve_api_profile


labels = Blueprint("labels", __name__)
labels.before_request(resolve_api_profile)
MAX_LABELS = 10
MAX_NAME_LENGTH = 40
HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


@labels.errorhandler(400)
@labels.errorhandler(404)
@labels.errorhandler(409)
def label_error(error):
    return jsonify(error=error.description), error.code


def read_label_fields(*, creating=False):
    data = request.get_json(silent=True)
    allowed = {"name", "color"}
    if not isinstance(data, dict) or not data or data.keys() - allowed:
        abort(400, description="Send a JSON object with label name and/or color.")
    if creating and data.keys() != allowed:
        abort(400, description="A label name and color are required.")

    if "name" in data:
        name = data["name"]
        if not isinstance(name, str):
            abort(400, description="Label name must be text.")
        name = name.strip()
        if not 1 <= len(name) <= MAX_NAME_LENGTH or "\x00" in name:
            abort(400, description=f"Label name must contain 1 to {MAX_NAME_LENGTH} characters.")
        try:
            name.encode("utf-8")
        except UnicodeEncodeError:
            abort(400, description="Label name must be valid Unicode text.")
        data["name"] = name

    if "color" in data:
        color = data["color"]
        if not isinstance(color, str) or not HEX_COLOR.fullmatch(color):
            abort(400, description="Label color must be a hex value such as #3366ff.")
        data["color"] = color.lower()
    return data


def find_label(connection, profile_id, label_id):
    return execute(
        connection,
        "SELECT id, name, color FROM labels WHERE id = ? AND profile_id = ?",
        (label_id, profile_id),
    ).fetchone()


@labels.get("/labels")
def list_labels():
    rows = execute(
        get_db(),
        "SELECT id, name, color FROM labels WHERE profile_id = ? ORDER BY id", (g.profile_id,)
    )
    return jsonify([dict(row) for row in rows])


@labels.post("/labels")
def create_label():
    fields = read_label_fields(creating=True)
    connection = get_db()
    with transaction(connection, label_profile=g.profile_id):
        label_id = insert_id(
            connection,
            "INSERT INTO labels (profile_id, name, color) SELECT ?, ?, ? "
            "WHERE (SELECT count(*) FROM labels WHERE profile_id = ?) < ?",
            (g.profile_id, fields["name"], fields["color"], g.profile_id, MAX_LABELS),
        )
        if label_id is None:
            abort(409, description=f"Each profile can have up to {MAX_LABELS} labels.")
        label = dict(find_label(connection, g.profile_id, label_id))
    return jsonify(label), 201


@labels.patch("/labels/<int:label_id>")
def update_label(label_id):
    if not 0 < label_id < 2**63:
        abort(404, description="Label not found.")
    fields = read_label_fields()
    connection = get_db()
    with transaction(connection):
        cursor = execute(
            connection,
            "UPDATE labels SET name = COALESCE(?, name), color = COALESCE(?, color) "
            "WHERE id = ? AND profile_id = ?",
            (fields.get("name"), fields.get("color"), label_id, g.profile_id),
        )
        if cursor.rowcount == 0:
            abort(404, description="Label not found.")
        label = dict(find_label(connection, g.profile_id, label_id))
    return jsonify(label)


@labels.delete("/labels/<int:label_id>")
def delete_label(label_id):
    if not 0 < label_id < 2**63:
        abort(404, description="Label not found.")
    connection = get_db()
    with transaction(connection, label_profile=g.profile_id):
        execute(
            connection,
            "UPDATE tasks SET label_id = NULL WHERE label_id = ? AND profile_id = ?",
            (label_id, g.profile_id),
        )
        cursor = execute(
            connection,
            "DELETE FROM labels WHERE id = ? AND profile_id = ?", (label_id, g.profile_id)
        )
        if cursor.rowcount == 0:
            abort(404, description="Label not found.")
    return "", 204
