# Pomio

Pomio is a free, open-source Pomodoro productivity web app being developed
for a Senior Design capstone. It includes a browser-based Pomodoro timer
and profile-scoped task management backed by SQLite.

## Technology stack

- Frontend: HTML, CSS, and vanilla JavaScript
- Backend: Python and Flask
- Local database: SQLite via Python's built-in `sqlite3` module
- Planned deployment: Render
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
For production, supply `POMIO_SECRET_KEY` through the deployment environment,
serve over HTTPS, and leave `POMIO_COOKIE_SECURE` unset so cookies are sent
only over HTTPS. The built-in Flask server is for local development.

## Anonymous browser profiles

On the first homepage or task API visit, Pomio creates a random SQLite profile ID and
default settings in one transaction. Flask stores the ID in a signed
`pomio_session` cookie. Signing lets Flask detect changes to the cookie.
Cookie contents are readable, and the settings themselves stay in SQLite.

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
is refreshed. The task list and completion state are saved in SQLite and
reloaded for the same profile on refresh.

The API uses the existing `pomio_session` cookie to identify the profile.

| Method and path | JSON request body | Successful response |
| --- | --- | --- |
| `GET /tasks` | None | `200` and a list of tasks |
| `POST /tasks` | `{"title":"Practice demo"}` | `201` and the created task |
| `PATCH /tasks/<id>` | `{"title":"Rehearse demo"}`, `{"completed":true}`, or both fields | `200` and the updated task |
| `DELETE /tasks/<id>` | None | `204` with an empty body |

Titles are trimmed and must contain 1 to 200 characters. Send JSON with
`Content-Type: application/json` for creation and updates. Invalid bodies
return `400`. Editing or deleting a missing task or a task belonging to
another profile returns `404`.

### Classroom walkthrough for task creation

1. In `templates/index.html`, show `#task-form` and `#task-title`. Add a task
   with the browser Network panel open and select the `POST /tasks` request.
2. In `static/js/tasks.js`, show `saveTask()` calling `requestTasks()`.
   `fetch()` sends the title as JSON and the browser includes its session
   cookie on the same-origin request.
3. In `app.py`, show `app.register_blueprint(tasks)`. In `tasks.py`, show
   `resolve_task_profile()` calling `profiles.py`'s `get_or_create_profile()`
   to resolve the signed session to a SQLite profile.
4. In `tasks.py`, show `create_task()` calling `read_task_fields()` and
   `db.py`'s `get_db()`. The parameterized `INSERT` writes to the `tasks`
   table defined in `schema.sql`. `owned_task()` reads the inserted row
   for that profile, and `create_task()` commits and returns `201` with JSON.
5. Back in `static/js/tasks.js`, show `saveTask()` adding the returned task
   and `changeTasks()` calling `renderTasks()`. Refresh the page and show
   `loadTasks()` calling `GET /tasks`, handled by `list_tasks()` in `tasks.py`.

## Initialize the local database

From the project directory on Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m flask --app app init-db
```

On macOS or Linux:

```sh
.venv/bin/python -m flask --app app init-db
```

The command creates `instance/pomio.sqlite3`. You can rerun it to create
missing tables while preserving existing rows. Changes to existing tables will
require migrations. Git ignores the instance directory. The browser timer
still manages its countdown and cycle in the page.

Run the database, profile, and task tests with your virtual environment's Python:

```sh
python -m unittest discover -s tests
```

## Project structure

```text
pomio/
├── app.py                 # Flask application and homepage route
├── db.py                  # SQLite connection lifecycle and CLI command
├── profiles.py            # Anonymous profile lookup and creation
├── tasks.py               # Profile-scoped task API
├── schema.sql             # SQLite tables and constraints
├── tests/test_db.py       # Database initialization tests
├── tests/test_profiles.py # Browser profile and cookie tests
├── tests/test_tasks.py    # Task CRUD, validation, and profile isolation tests
├── requirements.txt       # Python dependencies
├── .gitignore             # Files Git should leave out
├── README.md              # Project and setup instructions
├── templates/
│   └── index.html         # Homepage markup
└── static/
    ├── css/style.css      # Homepage styling
    └── js/
        ├── timer.js       # Pomodoro timer and session cycle
        ├── tasks.js       # Task panel and API requests
        └── app.js         # Preserved original starter script (unused)
```

The local `.venv/` directory holds installed Python packages and is ignored by Git.
