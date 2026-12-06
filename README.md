# ☕ Best Café

**Find a café where you can actually get work done.** Browse and filter laptop-friendly cafés by Wi-Fi, power sockets, call-friendliness and toilets, through a fast web UI or a read-only JSON API.

[![CI](https://github.com/abderrezak336/Best-Place-To-Chill/actions/workflows/ci.yml/badge.svg)](https://github.com/abderrezak336/Best-Place-To-Chill/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/flask-2.3-000000?logo=flask&logoColor=white)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

---

## Overview

Remote workers waste time walking into cafés with no sockets or a "no laptops" policy. Best Café is a small, curated directory that answers the only questions that matter before you go: *Is there Wi-Fi? Can I plug in? Can I take a call?*

Anyone can browse and suggest a café. Signed-in admins keep the list accurate by editing or removing entries.

### Key features

- **Instant filtering.** Search by name or area, and toggle amenity filters. Filtering runs client-side, and the filter state lives in the URL, so filtered views are shareable.
- **Café detail pages** with an amenity score (0–4), seat count, coffee price, map link and nearby cafés in the same area.
- **"Surprise me"** jumps to a random café.
- **Community submissions** through a validated form with duplicate-name detection.
- **Admin dashboard** to edit and remove cafés, behind a login.
- **Read-only JSON API** with the same filters, for scripts and other apps.
- **Security basics built in:** CSRF tokens on every form, hashed passwords, same-site and HTTP-only session cookies, and protection against open redirects after login.

## Architecture

```mermaid
flowchart LR
    Browser["Browser<br/>(Jinja pages + vanilla JS)"] -->|HTML forms + CSRF token| Flask
    Client["API client<br/>(curl, scripts)"] -->|GET /api/...| Flask
    Admin["Admin CLI<br/>flask create-admin"] --> Flask
    subgraph Flask["main.py (Flask app)"]
        CSRF["csrf_protect<br/>(before_request)"] --> Routes
        Routes["Page routes<br/>JSON API routes"] --> Helpers["query_cafes<br/>parse_cafe_form"]
        Login["Flask-Login"] --> Routes
    end
    Helpers --> ORM["Flask-SQLAlchemy"] --> DB[("SQLite<br/>instance/cafes.db")]
    Routes --> Templates["templates/*.html"]
```

| Module | Responsibility |
|---|---|
| `main.py` | Everything server-side: config, `Cafe` and `User` models, CSRF protection, form validation, page routes, JSON API, error handlers and the `create-admin` CLI command |
| `templates/base.html` | Layout, navigation, flash messages, fonts and the mobile nav script |
| `templates/_cafe_form.html` | Shared add/edit form with inline validation errors |
| `templates/_macros.html` | Reusable Jinja macros (SVG icons, amenity badges, café cards) |
| `templates/index.html` | Home page with the café grid and client-side search and filters |
| `templates/modifie.html` | Admin dashboard (edit and remove) |
| `static/css/styles.css` | All styling |

### Request flow: adding a café

1. The visitor opens `/add`. `_cafe_form.html` renders the form with a per-session CSRF token from `csrf_token()`.
2. On submit, `csrf_protect()` runs before the route and compares the token in the form with the token in the session.
3. `post_new_cafe()` calls `parse_cafe_form()`, which trims the fields, checks that URLs are `http(s)` and maps amenity checkboxes to booleans.
4. `name_taken()` does a case-insensitive duplicate check, and a database `UNIQUE` constraint catches races.
5. On success, the café is committed, a flash message is set and the browser is redirected to `/cafe/<id>`. On failure, the form re-renders with inline errors and an HTTP `400`.

## Tech stack

| Category | Technology |
|---|---|
| Language | Python 3.10+ |
| Web framework | Flask 2.3, Jinja2 |
| Auth | Flask-Login, Werkzeug password hashing |
| Database | SQLAlchemy 2.0 through Flask-SQLAlchemy; SQLite by default (any SQLAlchemy URL works) |
| Frontend | Server-rendered HTML, vanilla JS, hand-written CSS, Google Fonts |
| Config | Environment variables / `.env` via python-dotenv |
| Quality | Ruff (lint + format), mypy, pytest, GitHub Actions |

## Getting started

### Prerequisites

- [Python 3.10+](https://www.python.org/downloads/)
- No external API keys are needed.

### Install

```bash
git clone https://github.com/abderrezak336/Best-Place-To-Chill.git
cd Best-Place-To-Chill
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Configure

```bash
cp .env.example .env            # Windows: copy .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"   # paste into SECRET_KEY
```

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `SECRET_KEY` | In production | random per process | Signs session cookies and CSRF tokens. If unset, everyone is signed out on each restart |
| `DATABASE_URL` | No | `sqlite:///cafes.db` (stored in `instance/`) | Any SQLAlchemy database URL |
| `FLASK_DEBUG` | No | `0` | `1` turns on the debugger and auto-reload. Never use it in production |

### Run

```bash
flask --app main create-admin you@example.com   # prompts for a password; run it again to reset
flask --app main run --debug                    # http://127.0.0.1:5000
```

The database tables are created automatically on first start. A fresh database is empty, so add your first café at `/add`.

## Usage

### Walkthrough

1. Open **http://127.0.0.1:5000** and click **Add a café** to submit one.
2. Back on the home page, type in the search box or toggle **Wi-Fi** or **Power sockets**. The URL updates (for example `/?wifi=1&sockets=1#cafes`), so you can share it.
3. Click a card to see its details and nearby cafés, or use **Surprise me**.
4. Click **Admin** and sign in with the account you created to open **Manage**, where you can edit or remove cafés.

### Web routes

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/` | – | Home page: café grid, search and filters |
| GET | `/cafe/<id>` | – | Café detail page |
| GET | `/random` | – | Redirect to a random café |
| GET, POST | `/add` | – | Suggest a café |
| GET, POST | `/login` | – | Admin sign-in (supports a same-site `?next=`) |
| POST | `/logout` | ✔ | Sign out |
| GET | `/all_cafes` | ✔ | Admin dashboard |
| GET, POST | `/update-cafe/<id>` | ✔ | Edit a café |
| POST | `/report-closed/<id>` | ✔ | Remove a café |

### JSON API (read-only)

| Path | Description |
|---|---|
| `GET /api/cafes` | List cafés. Filters: `q` (name or area contains), `loc` (exact area), `wifi`, `sockets`, `calls`, `toilet` (`=1`) |
| `GET /api/cafes/<id>` | A single café. Returns `404` with `{"error": ...}` if it isn't found |
| `GET /api/cafes/random` | A random café |
| `GET /search?loc=<area>` | Legacy endpoint: exact area match |

```bash
curl "http://127.0.0.1:5000/api/cafes?q=shoreditch&wifi=1&sockets=1"
```

```json
{
  "count": 1,
  "cafes": [
    {
      "id": 1,
      "name": "Grind Shoreditch",
      "map_url": "https://maps.example.com/grind",
      "img_url": "https://img.example.com/grind.jpg",
      "location": "Shoreditch",
      "seats": "20-30",
      "has_toilet": true,
      "has_wifi": true,
      "has_sockets": true,
      "can_take_calls": false,
      "coffee_price": "£2.80"
    }
  ]
}
```

### Development checks

```bash
pip install -r requirements-dev.txt
ruff check .            # lint
ruff format --check .   # formatting
mypy main.py            # types
pytest -q               # tests (in-memory DB, no network)
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the full workflow.

## Project structure

```
.
├── main.py                  # The whole Flask app: config, models, routes, API, CLI
├── templates/
│   ├── base.html            # Layout, nav, flash messages
│   ├── _macros.html         # Icon and card macros
│   ├── _cafe_form.html      # Shared add/edit form
│   ├── index.html           # Home page + client-side filters
│   ├── cafe.html            # Café detail
│   ├── add.html / update.html
│   ├── login.html
│   ├── modifie.html         # Admin dashboard
│   └── error.html           # 400/404/405 page
├── static/css/styles.css
├── tests/                   # pytest smoke suite
├── .github/                 # CI workflow, issue and PR templates
├── requirements.txt         # Runtime dependencies
├── requirements-dev.txt     # + ruff, mypy, pytest
├── pyproject.toml           # Tool configuration
└── .env.example             # Documented environment variables
```

## Roadmap

- [ ] Split `main.py` into an app-factory package (`create_app()`, blueprints for pages, admin and API) so tests and config don't depend on import-time side effects.
- [ ] Add database migrations (Flask-Migrate) instead of `db.create_all()`.
- [ ] Add a moderation queue: public submissions currently go live immediately.
- [ ] Rate-limit `/login` and `/add`.
- [ ] Add a seed command with sample cafés for new installs.
- [ ] Add a production server setup (gunicorn plus a Dockerfile) and secure cookie settings behind HTTPS.
- [ ] Store `coffee_price` as a number, so it can be sorted and filtered.

## License

[MIT](LICENSE) © Abderrezak Haddi
