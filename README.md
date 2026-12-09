# Pomio

Pomio is a free, open-source Pomodoro productivity web app being developed
for a Senior Design capstone. It includes a browser-based Pomodoro timer
and profile-scoped task management backed by SQLite locally or Supabase PostgreSQL in deployment.

The timer sits in a floating panel over an original pixel-art landscape. The
ring shows remaining time, and a blossom fills in after each focus session.
Focus, short break, and long break each have a distinct accent color. Choose
**Tasks** or **Settings** in the top navigation to open a drawer. Press Escape
or use the drawer's close button to return to the timer.

## Technology stack

- Frontend: HTML, CSS, and vanilla JavaScript
- Backend: Python and Flask
- Local database: SQLite via Python's built-in `sqlite3` module
- Hosted database: Supabase PostgreSQL via psycopg 3
- Deployment: Render
- Version control: Git and GitHub

## Installation

Install Python 3.10 or newer, then open a terminal in the project directory.
On Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

On macOS or Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

If `.venv` already exists, skip its creation. These commands use the virtual
environment directly, so activation is optional.

## Run locally

Run these commands from the project directory in the same PowerShell terminal.
For a first-time setup, generate a secret key:

```powershell
$env:POMIO_SECRET_KEY = (.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))")
```

Keep the key in a local secret store outside the repository. In a new terminal,
restore the existing key in `POMIO_SECRET_KEY` before starting Flask. Generating
a replacement key invalidates existing profile cookies.

Initialize the database and start Flask:

```powershell
$env:POMIO_COOKIE_SECURE = "0"
.\.venv\Scripts\python.exe -m flask --app app init-db
.\.venv\Scripts\python.exe -m flask --app app run --port 5001
```

macOS or Linux:

```sh
export POMIO_SECRET_KEY='<your saved key>'
export POMIO_COOKIE_SECURE=0
.venv/bin/python -m flask --app app init-db
.venv/bin/python -m flask --app app run --port 5001
```

Generate a key for macOS or Linux with
`.venv/bin/python -c "import secrets; print(secrets.token_hex(32))"`.

Open http://localhost:5001 in your browser. Use the same hostname on return
visits so the browser sends the same cookie. Press Ctrl+C to stop the server.
The built-in Flask server is for local development. Use the Render startup
command below for the hosted demo.

## Deploy on Render with Supabase

1. In Supabase, create a project. In **Connect**, copy the PostgreSQL
   **Session pooler** URI (port `5432`). It supports IPv4. Replace the password
   placeholder with your database password, percent-encoded for a URI.
   Use the database connection URI and keep it server-side.
   [Supabase connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres)
2. Keep `pomio` out of the Supabase Data API's **Exposed schemas**. Disable the
   Data API if this project is only used by Pomio. Initialization creates
   the application tables in the private `pomio` schema, revokes PUBLIC access,
   and enables row-level security without Data API policies. Use a database
   role that can create the schema and owns the application tables.
   [Supabase Data API security](https://supabase.com/docs/guides/api/securing-your-api)
3. In Render, create a **Web Service** from the Pomio GitHub repository.
   Select the release branch containing this integration
   (`feature/supabase-integration` if deploying that branch directly).
   Configure the service as follows.
   [Render web services](https://render.com/docs/web-services)

   | Setting | Value |
   | --- | --- |
   | Runtime | Python 3 |
   | Root Directory | Leave blank |
   | Build Command | `pip install -r requirements.txt` |
   | Start Command | `sh start.sh` |
   | Environment variable `DATABASE_URL` | Supabase Session pooler URI with `?sslmode=require` |
   | Environment variable `POMIO_SECRET_KEY` | Stable random secret generated with `python -c "import secrets; print(secrets.token_hex(32))"` |

4. Deploy, open the Render HTTPS URL, add a task, and reload using the same
   browser. Redeploy with the same environment values to check that the task
   and profile survive.

Render supplies `PORT`. The startup script enables secure cookies, disables
debug mode, and runs `python -m flask --app app init-db` before starting Gunicorn.
Startup stops if the configured database cannot initialize. The same command
can be rerun to create missing tables while preserving rows.

In the Render deploy logs, look for `Pomio database engine: PostgreSQL` followed
by `Initialized the Pomio database.` If the log shows SQLite, check that
`DATABASE_URL` is set on the service being deployed. If the engine line is
absent, check that Render built a commit containing this integration.
In the SQL Editor for the Supabase project referenced by the connection URI,
run the following query. It should return `labels`, `profiles`, `sessions`,
`settings`, and `tasks`.

```sql
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'pomio' AND table_type = 'BASE TABLE'
ORDER BY table_name;
```

Pomio requires TLS for PostgreSQL. `sslmode=require` encrypts traffic.
For certificate and hostname verification, add the Supabase CA certificate
as a Render secret file named `supabase-ca.crt` and use
`?sslmode=verify-full&sslrootcert=/etc/secrets/supabase-ca.crt` on the URI.
Use `&` to append parameters if the copied URI has a query string.
The connection uses session state, so use the session pooler or a reachable
direct connection. [Supabase TLS guide](https://supabase.com/docs/guides/database/psql)

Omit `DATABASE_URL` to use local SQLite. Switching engines creates an independent
database. `init-db` does not copy SQLite records or migrate existing table
definitions. Render's free filesystem is ephemeral, so use Supabase for hosted
persistence. [Render free service limits](https://render.com/docs/free)

## Anonymous browser profiles

On the first homepage or task API visit, Pomio creates a random profile ID and
default settings in one transaction. Flask stores the ID in a signed
`pomio_session` cookie. Signing lets Flask detect changes to the cookie.
Cookie contents are readable, and the settings themselves stay in the database.

The cookie uses `HttpOnly` and `SameSite=Lax`, and expires after 365 days
without a visit to the homepage or task API. Refreshing or reopening the same browser profile
reuses the ID as long as the browser retains the cookie and the server
retains the signing key and database. A separate browser profile, a cleared
or expired cookie, or a changed signing key results in a new anonymous profile.
If the database profile is deleted, the next visit creates a replacement.
Anonymous profiles are tied to the saved cookie and cannot be recovered or
synced across browsers. A private browsing session typically drops its cookie
when the session ends.

## Task management

Use the **Tasks** panel to add, edit, complete, reopen, or delete tasks.
Choose **Set active** to show an open task next to the timer. Completing or
deleting that task clears the selection. The selection lasts until the page
is refreshed. The task list and completion state are saved in the configured database and
reloaded for the same profile on refresh.

The API uses the existing `pomio_session` cookie to identify the profile.

| Method and path | JSON request body | Successful response |
| --- | --- | --- |
| `GET /tasks` | None | `200` and a list of tasks |
| `POST /tasks` | `{"title":"Practice demo"}` with optional `label_id` | `201` and the created task |
| `PATCH /tasks/<id>` | One or more of `title`, `completed`, and `label_id` | `200` and the updated task |
| `DELETE /tasks/<id>` | None | `204` with an empty body |

Titles are trimmed and must contain 1 to 200 characters. Send JSON with
`Content-Type: application/json` for creation and updates. Invalid bodies
return `400`. Editing or deleting a missing task or a task belonging to
another profile returns `404`.

Every task response includes `label_id`. Supply a positive integer for a label
from the current profile, or `null` for no label. A PATCH with `"label_id": null`
removes the label. Omitting `label_id` from a PATCH preserves the assignment.
An invalid, missing, or foreign label ID supplied for assignment returns `400`.

### Task labels

Open the **Labels** tab to add, rename, recolor, or delete a label using the
color picker. A profile can have up to 10 labels. In the **Tasks** tab, choose
a label while adding or editing a task, or choose **No label** to remove it.
Each assigned label appears as a named color chip. The same browser profile
loads its labels and assignments on refresh. Deleting a label clears it from
every assigned task and keeps the tasks.

| Method and path | JSON request body | Successful response |
| --- | --- | --- |
| `GET /labels` | None | `200` and an array of labels |
| `POST /labels` | `{"name":"Study","color":"#3366ff"}` | `201` and the created label |
| `PATCH /labels/<id>` | `name`, `color`, or both | `200` and the updated label |
| `DELETE /labels/<id>` | None | `204` with an empty body |

Each label contains `id`, `name`, and `color`. Names are trimmed and must be
1 to 40 characters long. Colors must use six-digit `#RRGGBB` hex format and
are stored in lowercase. Invalid bodies return `400`. A label outside the
current profile or an unknown label ID returns `404` on edit or delete.
Creating an eleventh label returns `409`. Error responses include an `error`
message.

### Classroom walkthrough for task creation

1. In `templates/index.html`, show `#task-form` and `#task-title`. Add a task
   with the browser Network panel open and select the `POST /tasks` request.
2. In `static/js/tasks.js`, show `saveTask()` calling `requestTasks()` and
   `requestJson()`. `fetch()` sends the form data as JSON and the browser
   includes its session cookie on the same-origin request.
3. In `app.py`, show `app.register_blueprint(tasks)`. In `profiles.py`, show
   `resolve_api_profile()` calling `get_or_create_profile()`
   to resolve the signed session to a profile.
4. In `tasks.py`, show `create_task()` calling `read_task_fields()` and
   `db.py`'s `get_db()`. The parameterized `INSERT` writes to the `tasks`
   table. `owned_task()` reads the inserted row
   for that profile, and `create_task()` commits and returns `201` with JSON.
5. Back in `static/js/tasks.js`, show `saveTask()` adding the returned task
   and `changeTasks()` calling `renderTasks()`. Refresh the page and show
   `loadTasks()` calling `GET /tasks`, handled by `list_tasks()` in `tasks.py`.

## Timer preferences

Open **Settings** to set the focus, short-break, and long-break durations.
Enter whole minutes from 1 to 120 and choose **Save preferences**. **Restore
defaults** saves 25, 5, and 15 minutes, respectively. Preferences are saved
for the current anonymous profile and load when the page opens.

A save updates an idle timer as soon as the server confirms it. A running
or paused countdown keeps its remaining time. Resetting, switching modes,
or advancing to the next mode after completion uses the latest preferences.
Preferences survive a page refresh. The current countdown and cycle progress
are maintained in the page and start over on refresh.

| Method and path | Request | Successful response |
| --- | --- | --- |
| `GET /settings` | No body | `200` with the current durations and background |
| `PATCH /settings` | JSON with one or more of `focus_length`, `short_break`, `long_break`, and `background` | `200` with all saved preferences |

For example, send `{"focus_length": 45}` with `Content-Type: application/json`
to change only the focus duration. The signed `pomio_session` cookie determines
the profile. Invalid durations, unsupported fields, and empty bodies return
`400` with an `error` message. The existing `settings` table requires no migration.

### Backgrounds

In **Settings → Background**, select a thumbnail to preview it immediately.
Choose **Save background** to keep it on refresh. The timer settings and
**Restore defaults** button leave the background unchanged.

New profiles start with Sakura Garden. Existing profiles with a missing or
unrecognized background also see Sakura Garden. Send a partial update such as
`{"background":"midnight"}` to change only the background. The accepted IDs
are `sakura-garden`, `forest-retreat`, `golden-hour`, and `midnight`.
Other values return `400`.

Sakura Garden, Forest Retreat, Golden Hour, and Midnight use original local
SVG scenery in `static/art/`. Each scene also appears in its preview thumbnail.
Sakura Garden has drifting petals, which are hidden when reduced motion is enabled.
The registry in `themes.py` also accepts local assets under `static/` via
`kind` (`image`, `gif`, or `video`), `asset`, and an optional static
`thumbnail`. Animated assets are skipped when reduced motion is enabled.

## Initialize the database

From the project directory on Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m flask --app app init-db
```

On macOS or Linux:

```sh
.venv/bin/python -m flask --app app init-db
```

The command initializes PostgreSQL when `DATABASE_URL` is set and
creates `instance/pomio.sqlite3` otherwise. You can rerun it to create
missing tables while preserving existing rows. Changes to existing tables will
require migrations. Git ignores the instance directory. The browser timer
still manages its countdown and cycle in the page.

Run the database, profile, task, label, and settings tests with your virtual environment's Python:

```sh
python -m unittest discover -s tests
```

Run the PostgreSQL integration tests with `TEST_DATABASE_URL` set to a
TLS-enabled PostgreSQL test database URI. The role needs permission to
create schemas. The tests create and drop their own randomly named schemas.
They skip when `TEST_DATABASE_URL` is absent. Leave `DATABASE_URL` unset when
running the full suite so the existing SQLite tests use temporary SQLite files.

```sh
python -m unittest discover -s tests -p test_postgres.py -v
```

Run the timer behavior regression test with Node.js 22 or newer:

```sh
node tests/test_timer.mjs
```

## Project structure

```text
pomio/
├── app.py                 # Flask application and homepage route
├── db.py                  # Database compatibility and initialization
├── profiles.py            # Anonymous profile lookup and creation
├── tasks.py               # Profile-scoped task API
├── labels.py              # Profile-scoped label API
├── settings.py            # Profile-scoped timer preferences API
├── schema.sql             # SQLite tables and constraints
├── tests/test_db.py       # Database initialization tests
├── tests/test_profiles.py # Browser profile and cookie tests
├── tests/test_tasks.py    # Task CRUD, validation, and profile isolation tests
├── tests/test_labels.py   # Label CRUD, limits, isolation, and task assignments
├── tests/test_settings.py # Timer preference validation, persistence, and isolation
├── requirements.txt       # Python dependencies
├── start.sh               # Render startup and database initialization
├── .gitignore             # Files Git should leave out
├── README.md              # Project and setup instructions
├── templates/
│   └── index.html         # Homepage markup
└── static/
    ├── css/style.css      # Homepage styling
    └── js/
        ├── timer.js       # Pomodoro timer and session cycle
        ├── settings.js    # Timer settings form and API requests
        ├── tasks.js       # Task panel and API requests
        ├── labels.js      # Label panel and color chips
        └── app.js         # Preserved original starter script (unused)
```

The local `.venv/` directory holds installed Python packages and is ignored by Git.
