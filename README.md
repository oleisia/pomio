# Pomio

Pomio is a browser-based Pomodoro app built for a Senior Design capstone. It
helps students and anyone doing focused work break a task into timed work
sessions and take regular breaks.

## What you can do

- Start, pause, resume, or reset a focus timer. After each focus session Pomio
  selects a short break, or a long break after the fourth focus session. Start
  the next timer when you are ready.
- Add, edit, complete, reopen, and delete tasks. Set an open task as active to
  display it beside the timer.
- Create up to ten colored labels, assign one to a task, and manage labels from
  the **Labels** tab in **Tasks**. Deleting a label clears its task assignments.
- Set focus, short-break, and long-break durations from 1 to 120 minutes. The
  defaults are 25, 5, and 15 minutes.
- Preview and save one of four original pixel-art backgrounds in **Settings**.
  Sakura Garden is the default. Its drifting petals respect reduced motion.
- Reopen Pomio in the same browser profile to retrieve saved tasks, labels,
  timer preferences, and background using an anonymous profile cookie.

## Technology stack

Pomio uses Flask and Jinja to serve HTML, with CSS, SVG, and vanilla JavaScript
in the browser. JavaScript runs the timer and calls same-origin JSON endpoints.
Python uses SQLite for local development or psycopg 3 for Supabase PostgreSQL.
Render runs the web application with Gunicorn.

## Run locally

Install Python 3.10 or newer and open a terminal in the repository root.
Generate the secret key on first setup. Save it outside the repository and
reuse it in later terminal sessions so your existing browser profile still
works.

### Windows PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
$env:POMIO_SECRET_KEY = (.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))")
$env:POMIO_COOKIE_SECURE = "0"
.\.venv\Scripts\python.exe -m flask --app app init-db
.\.venv\Scripts\python.exe -m flask --app app run --port 5001
```

### macOS or Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
unset DATABASE_URL
export POMIO_SECRET_KEY="$(.venv/bin/python -c 'import secrets; print(secrets.token_hex(32))')"
export POMIO_COOKIE_SECURE=0
.venv/bin/python -m flask --app app init-db
.venv/bin/python -m flask --app app run --port 5001
```

Open <http://localhost:5001>. Use the same hostname on later visits. The Flask
development server runs until you press Ctrl+C.

### Environment variables

| Variable | When to set it | Value |
| --- | --- | --- |
| `POMIO_SECRET_KEY` | Local and hosted runtime | A stable random string. Replace `<your-generated-secret>` with the key generated above. |
| `POMIO_COOKIE_SECURE` | Local HTTP only | `0` allows the cookie on localhost over HTTP. The Render startup script sets it to `1` for HTTPS. |
| `DATABASE_URL` | PostgreSQL runtime | Set a PostgreSQL URI, for example `postgresql://USER:PASSWORD@HOST:5432/postgres?sslmode=require`. Leave it unset for SQLite. |
| `PORT` | Hosted startup | Render supplies it. The local commands above pass the port directly to Flask. |
| `TEST_DATABASE_URL` | PostgreSQL tests only | Use a TLS-enabled URI for a dedicated test database. |

`init-db` creates missing tables and preserves existing rows. Without
`DATABASE_URL`, it creates the ignored file `instance/pomio.sqlite3`.
A configured PostgreSQL connection that fails stops initialization.

## Deploy on Render with Supabase

1. In the Supabase project, choose **Connect** and copy the **Session pooler**
   PostgreSQL URI on port `5432`. Replace the password placeholder with the
   percent-encoded database password. Use a database role that can create the
   schema and owns the Pomio tables. Keep the URI in server-side environment
   variables. [Supabase connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres)
2. Keep the `pomio` schema out of the Data API's exposed schemas. If the project
   is dedicated to Pomio, disable the Data API. Pomio revokes public schema
   access and enables row-level security without Data API policies.
   [Supabase Data API security](https://supabase.com/docs/guides/api/securing-your-api)
3. Create a **Web Service** in Render and select the branch or commit containing
   the final release. Leave **Root Directory** blank. Use the settings below.
   [Render web services](https://render.com/docs/web-services)

   | Setting | Value |
   | --- | --- |
   | Runtime | Python 3 |
   | Build command | `pip install -r requirements.txt` |
   | Start command | `sh start.sh` |
   | `POMIO_SECRET_KEY` | Stable random secret stored in Render |
   | `DATABASE_URL` | Supabase Session pooler URI with `sslmode=require` or `sslmode=verify-full` |

4. Deploy and check the logs for `Pomio database engine: PostgreSQL` followed by
   `Initialized the Pomio database.` The startup script runs initialization
   before Gunicorn, disables Flask debug mode, and enables secure cookies.
   Open the HTTPS URL from the Render service dashboard, create a test task,
   and check that it survives a reload in the same browser.

Pomio requires TLS for PostgreSQL. For certificate and hostname verification,
upload the Supabase CA as a Render secret file named `supabase-ca.crt` and use
`sslmode=verify-full&sslrootcert=/etc/secrets/supabase-ca.crt`. Append parameters
with `?` or `&` as appropriate. Use the session pooler or a reachable direct
connection because Pomio sets the connection's schema search path.
[Supabase TLS guide](https://supabase.com/docs/guides/database/psql)

To verify the schema, run this read-only query in the matching Supabase
project's SQL Editor. It should list the five tables below.

```sql
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'pomio' AND table_type = 'BASE TABLE'
ORDER BY table_name;
```

**Live demo link** — Insert the verified HTTPS URL from the Render service
dashboard here before submission if a hosted link is required.

## Database tables

| Table | Columns | Purpose |
| --- | --- | --- |
| `profiles` | `id`, `created_at` | Identifies an anonymous browser profile. |
| `labels` | `id`, `profile_id`, `name`, `color` | Stores a profile's task labels. |
| `tasks` | `id`, `profile_id`, nullable `label_id`, `title`, `completed`, `created_at` | Stores task status and an optional same-profile label. |
| `settings` | `id`, `profile_id`, `focus_length`, `short_break`, `long_break`, nullable `background`, nullable `ambient_sound` | Stores one preference row per profile. `ambient_sound` is reserved. |
| `sessions` | `id`, `profile_id`, nullable `task_id`, `duration`, `completed_at` | Reserved for future timer history. The app does not record focus sessions. |

The child tables reference `profiles.id` with cascading deletion. Composite
foreign keys keep task-to-label and session-to-task references within the same
profile. The Flask API uses the signed `pomio_session` cookie to resolve the
profile and binds user data as SQL parameters.

## Project structure

| Path | Role |
| --- | --- |
| `app.py`, `profiles.py` | Flask app, homepage, and anonymous profile resolution |
| `tasks.py`, `labels.py`, `settings.py` | Profile-scoped JSON routes |
| `db.py`, `schema.sql`, `schema_postgres.sql` | Database connections, transactions, and schemas |
| `templates/index.html`, `themes.py`, `static/` | Page template, theme registry, JavaScript, styles, and artwork |
| `tests/` | Python and JavaScript regression tests |
| `requirements.txt`, `start.sh` | Python dependencies and hosted startup |

## Run the tests

From the repository root, use the virtual environment's Python. Leave
`DATABASE_URL` unset for the SQLite tests. Use Node.js 22 or newer for the timer
regression and a POSIX shell for the startup syntax check.

```sh
python -m unittest discover -s tests -v
node tests/test_timer.mjs
sh -n start.sh
```

Set `TEST_DATABASE_URL` to include the PostgreSQL integration tests. Use a
dedicated non-production database and a role that can create schemas. The
tests create and drop randomly named schemas and skip when this variable is
unset.

## Limitations and future work

- Timer state, cycle progress, and the active-task selection reset on refresh.
  Persistent session history was deferred.
- Anonymous profiles depend on the browser cookie and the server signing key.
  Clearing the cookie or replacing the key can make existing data inaccessible
  from that browser. Account recovery and cross-device sync are future work.
- Initialization does not migrate table definitions or copy records between
  SQLite and PostgreSQL. Future schema changes will need migrations, and hosted
  persistence depends on Supabase.
