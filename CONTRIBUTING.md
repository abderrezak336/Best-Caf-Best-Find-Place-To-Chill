# Contributing

Thanks for helping improve Best Café! This guide covers local setup and the checks every change must pass.

## Development setup

```bash
git clone https://github.com/abderrezak336/Best-Place-To-Chill.git
cd Best-Place-To-Chill
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env              # then set SECRET_KEY
flask --app main create-admin you@example.com
flask --app main run --debug
```

## Checks

CI runs exactly these on Python 3.10 and 3.13. Run them before opening a pull request:

```bash
ruff check .            # lint (add --fix to autofix)
ruff format --check .   # formatting (drop --check to apply)
mypy main.py            # type-check
pytest -q               # tests
```

Tests use an in-memory SQLite database and need no network access or secrets.

## Branches and commits

- Branch from `main` with a descriptive name: `feature/opening-hours`, `fix/login-redirect`.
- Write commit messages in the imperative mood: `Add opening hours to café cards`.
- Keep pull requests focused. Add or update tests for behaviour changes.
- Never commit `.env`, databases (`instance/`) or virtualenvs.

## Reporting security issues

Please **don't** open a public issue for vulnerabilities. Report them privately through
[GitHub's private vulnerability reporting](https://github.com/abderrezak336/Best-Place-To-Chill/security/advisories/new)
with steps to reproduce. You'll get a response as soon as possible.
