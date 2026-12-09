import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import click
from flask import current_app, g
from flask.cli import with_appcontext


def get_db():
    """Open one connection per Flask application context."""
    if "db" not in g:
        url = current_app.config["DATABASE_URL"]
        if url is None:
            connection = sqlite3.connect(current_app.config["DATABASE"])
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
        else:
            connection = connect_postgres(url)
        g.db = connection
    return g.db


def connect_postgres(url):
    if not url.strip():
        raise RuntimeError("DATABASE_URL is empty.")

    import psycopg
    from psycopg import sql
    from psycopg.conninfo import conninfo_to_dict
    from psycopg.rows import dict_row

    try:
        sslmode = conninfo_to_dict(url).get("sslmode")
        connection = psycopg.connect(
            url,
            sslmode=sslmode if sslmode in {"verify-ca", "verify-full"} else "require",
            gssencmode="disable",
            autocommit=True,
            row_factory=dict_row,
            connect_timeout=10,
        )
    except psycopg.Error:
        raise RuntimeError("Could not connect to PostgreSQL. Check DATABASE_URL and TLS settings.") from None
    try:
        connection.execute(
            sql.SQL("SET search_path TO {}, pg_catalog").format(
                sql.Identifier(current_app.config["POSTGRES_SCHEMA"])
            )
        )
    except psycopg.Error:
        connection.close()
        raise
    return connection


def execute(connection, query, params=()):
    # Queries are application-owned SQL. Values are always bound separately.
    if not isinstance(connection, sqlite3.Connection):
        query = query.replace("?", "%s")
    return connection.execute(query, params)


def insert_id(connection, query, params):
    if isinstance(connection, sqlite3.Connection):
        cursor = execute(connection, query, params)
        return cursor.lastrowid if cursor.rowcount else None
    row = execute(connection, query + " RETURNING id", params).fetchone()
    return row["id"] if row is not None else None


@contextmanager
def transaction(connection, *, label_profile=None):
    if isinstance(connection, sqlite3.Connection):
        with connection:
            if label_profile is not None:
                connection.execute("BEGIN IMMEDIATE")
            yield
    else:
        with connection.transaction():
            if label_profile is not None:
                # Serialize label creation, deletion, and assignment for this profile.
                execute(
                    connection,
                    "SELECT id FROM profiles WHERE id = ? FOR NO KEY UPDATE",
                    (label_profile,),
                )
            yield


def close_db(_error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_db():
    if current_app.config["DATABASE_URL"] is None:
        Path(current_app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
        with current_app.open_resource("schema.sql", mode="r") as schema:
            connection = get_db()
            with connection:
                connection.executescript(schema.read())
        return

    connection = get_db()
    from psycopg import sql

    schema_name = sql.Identifier(current_app.config["POSTGRES_SCHEMA"])
    with transaction(connection):
        # Concurrent deploys must not race to create the schema or its tables.
        connection.execute("SELECT pg_advisory_xact_lock(1380991315, 1)")
        connection.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(schema_name))
        connection.execute(sql.SQL("REVOKE ALL ON SCHEMA {} FROM PUBLIC").format(schema_name))
        with current_app.open_resource("schema_postgres.sql", mode="r") as schema:
            connection.execute(schema.read())


@click.command("init-db")
@with_appcontext
def init_db_command():
    """Create missing database tables while preserving existing data."""
    engine = "SQLite" if current_app.config["DATABASE_URL"] is None else "PostgreSQL"
    click.echo(f"Pomio database engine: {engine}")
    init_db()
    click.echo("Initialized the Pomio database.")


def init_app(app):
    app.config.setdefault("DATABASE", Path(app.instance_path) / "pomio.sqlite3")
    app.config.setdefault("DATABASE_URL", os.environ.get("DATABASE_URL"))
    app.config.setdefault("POSTGRES_SCHEMA", "pomio")
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
