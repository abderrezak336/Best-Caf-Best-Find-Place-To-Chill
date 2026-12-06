"""Best Café: a small Flask app for finding laptop-friendly cafés.

Public visitors can browse, filter and suggest cafés. Signed-in admins can edit
and remove them. A read-only JSON API exposes the same data.

Run locally:   flask --app main run --debug
Create admin:  flask --app main create-admin you@example.com
"""

import os
import secrets
from urllib.parse import urlparse

import click
from dotenv import load_dotenv
from flask import Flask, abort, flash, jsonify, redirect, render_template, request, session, url_for
from flask_login import LoginManager, UserMixin, current_user, login_required, login_user, logout_user
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

# ---------------------------------------------------------------- config

# Loads a local .env file if present (the Flask CLI does this too; `python main.py` doesn't).
load_dotenv()

app = Flask(__name__)
# Without SECRET_KEY a random key is generated per process: fine for local dev, but every
# restart signs users out, and multiple workers would reject each other's sessions/CSRF tokens.
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///cafes.db")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.json.sort_keys = False  # type: ignore[attr-defined]  # DefaultJSONProvider attr; keep API field order

db = SQLAlchemy()
db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
login_manager.login_message = "Please sign in to manage cafés."

# Form field name -> model attribute, plus a human label, used by forms, filters and the API.
FEATURES = {
    "wifi": ("has_wifi", "Wi-Fi"),
    "sockets": ("has_sockets", "Power sockets"),
    "calls": ("can_take_calls", "Calls OK"),
    "toilet": ("has_toilet", "Toilet"),
}
SEAT_OPTIONS = ["0-10", "10-20", "20-30", "30-40", "40-50", "50+"]


# ---------------------------------------------------------------- models


class Cafe(db.Model):  # type: ignore[name-defined]  # Flask-SQLAlchemy 3.0 db.Model is untyped
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(250), unique=True, nullable=False)
    map_url = db.Column(db.String(500), nullable=False)
    img_url = db.Column(db.String(500), nullable=False)
    location = db.Column(db.String(250), nullable=False)
    seats = db.Column(db.String(250), nullable=False)
    has_toilet = db.Column(db.Boolean, nullable=False)
    has_wifi = db.Column(db.Boolean, nullable=False)
    has_sockets = db.Column(db.Boolean, nullable=False)
    can_take_calls = db.Column(db.Boolean, nullable=False)
    coffee_price = db.Column(db.String(250), nullable=True)

    def to_dict(self):
        return {column.name: getattr(self, column.name) for column in self.__table__.columns}

    @property
    def score(self):
        """How many of the four work-friendly amenities this café has."""
        return sum(bool(getattr(self, attr)) for attr, _ in FEATURES.values())


class User(UserMixin, db.Model):  # type: ignore[name-defined]
    """An admin account. Created only via the `create-admin` CLI command; there is no sign-up."""

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(500))


# No migrations: tables are created on first import if they don't exist yet.
with app.app_context():
    db.create_all()


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# ---------------------------------------------------------------- security helpers


def csrf_token():
    """Per-session token, rendered into every form and checked by csrf_protect()."""
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def csrf_protect():
    """Reject state-changing requests that don't echo the session's CSRF token."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        token = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
        if not token or not secrets.compare_digest(token, session.get("_csrf", "")):
            abort(400, description="Your session expired. Please reload the page and try again.")


def is_safe_next(target):
    """Only allow redirects back into this site after login."""
    if not target:
        return False
    # Browsers treat a backslash like "/", so "/\evil.com" would act as "//evil.com".
    if "\\" in target or not target.startswith("/") or target.startswith("//"):
        return False
    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc


def is_http_url(value):
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


# ---------------------------------------------------------------- data helpers


def query_cafes(args):
    """Build a café query from request args: ?q=, ?loc=, and feature flags (?wifi=1 ...)."""
    query = db.select(Cafe)
    text = (args.get("q") or "").strip()
    if text:
        like = f"%{text.lower()}%"
        query = query.where(func.lower(Cafe.name).like(like) | func.lower(Cafe.location).like(like))
    loc = (args.get("loc") or "").strip()
    if loc:
        query = query.where(func.lower(Cafe.location) == loc.lower())
    for key, (attr, _) in FEATURES.items():
        if args.get(key) in ("1", "true", "on", "yes"):
            query = query.where(getattr(Cafe, attr).is_(True))
    return db.session.execute(query.order_by(Cafe.name)).scalars().all()


def parse_cafe_form(form):
    """Validate a submitted café form. Returns (values, errors)."""
    values = {
        "name": form.get("name", "").strip(),
        "location": form.get("loc", "").strip(),
        "map_url": form.get("map_url", "").strip(),
        "img_url": form.get("img_url", "").strip(),
        "seats": form.get("seats", "").strip(),
        "coffee_price": form.get("coffee_price", "").strip() or None,
    }
    for key, (attr, _) in FEATURES.items():
        values[attr] = key in form

    errors = {}
    if not values["name"]:
        errors["name"] = "Give the café a name."
    elif len(values["name"]) > 250:
        errors["name"] = "That name is too long."
    if not values["location"]:
        errors["loc"] = "Which area is it in?"
    if not is_http_url(values["map_url"]):
        errors["map_url"] = "Paste a full map link starting with http:// or https://."
    if not is_http_url(values["img_url"]):
        errors["img_url"] = "Paste a full image link starting with http:// or https://."
    if not values["seats"]:
        errors["seats"] = "Pick a rough seat count."
    if values["coffee_price"] and len(values["coffee_price"]) > 20:
        errors["coffee_price"] = "Keep the price short, e.g. £2.80."
    return values, errors


def all_cafes_by_name():
    return db.session.execute(db.select(Cafe).order_by(Cafe.name)).scalars().all()


def random_cafe_or_none():
    return db.session.execute(db.select(Cafe).order_by(func.random()).limit(1)).scalar()


def user_by_email(email):
    return db.session.execute(db.select(User).where(func.lower(User.email) == email)).scalar()


def name_taken(name, exclude_id=None):
    query = db.select(Cafe.id).where(func.lower(Cafe.name) == name.lower())
    if exclude_id is not None:
        query = query.where(Cafe.id != exclude_id)
    return db.session.execute(query).first() is not None


def all_locations():
    return db.session.execute(db.select(Cafe.location).distinct().order_by(Cafe.location)).scalars().all()


@app.context_processor
def inject_globals():
    return {"FEATURES": FEATURES, "SEAT_OPTIONS": SEAT_OPTIONS}


# ---------------------------------------------------------------- pages


@app.route("/")
def home():
    cafes = all_cafes_by_name()
    counts = {key: sum(1 for c in cafes if getattr(c, attr)) for key, (attr, _) in FEATURES.items()}
    return render_template(
        "index.html", cafes=cafes, counts=counts, locations=all_locations(), q=request.args.get("q", "")
    )


@app.route("/cafe/<int:cafe_id>")
def show_cafe(cafe_id):
    cafe = db.get_or_404(Cafe, cafe_id)
    nearby = (
        db.session.execute(db.select(Cafe).where(Cafe.location == cafe.location, Cafe.id != cafe.id).limit(3))
        .scalars()
        .all()
    )
    return render_template("cafe.html", cafe=cafe, nearby=nearby)


@app.route("/random")
def random_cafe():
    cafe = random_cafe_or_none()
    if not cafe:
        return redirect(url_for("home"))
    return redirect(url_for("show_cafe", cafe_id=cafe.id))


@app.route("/add", methods=["GET", "POST"])
def post_new_cafe():
    values, errors = {}, {}
    if request.method == "POST":
        values, errors = parse_cafe_form(request.form)
        if not errors and name_taken(values["name"]):
            errors["name"] = "A café with that name is already listed."
        if not errors:
            cafe = Cafe(**values)
            db.session.add(cafe)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                errors["name"] = "A café with that name is already listed."
            else:
                flash(f"Thanks! {cafe.name} is now on the list.", "success")
                return redirect(url_for("show_cafe", cafe_id=cafe.id))
    return render_template(
        "add.html", values=values, errors=errors, locations=all_locations()
    ), 400 if errors else 200


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("all_cafes"))
    next_url = request.values.get("next", "")
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = user_by_email(email)
        if not user or not check_password_hash(user.password, password):
            # One message for both cases so the form doesn't reveal which emails exist.
            flash("That email and password don't match.", "error")
            return render_template("login.html", email=email, next=next_url), 401
        login_user(user, remember="remember" in request.form)
        flash("Welcome back.", "success")
        return redirect(next_url if is_safe_next(next_url) else url_for("all_cafes"))
    return render_template("login.html", email="", next=next_url)


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You've been signed out.", "success")
    return redirect(url_for("home"))


@app.route("/all_cafes")
@login_required
def all_cafes():
    cafes = all_cafes_by_name()
    return render_template("modifie.html", cafes=cafes)


@app.route("/update-cafe/<int:cafe_id>", methods=["GET", "POST"])
@login_required
def update_cafe(cafe_id):
    cafe = db.get_or_404(Cafe, cafe_id)
    errors = {}
    values = cafe.to_dict()
    if request.method == "POST":
        values, errors = parse_cafe_form(request.form)
        if not errors and name_taken(values["name"], exclude_id=cafe.id):
            errors["name"] = "Another café already uses that name."
        if not errors:
            for field, value in values.items():
                setattr(cafe, field, value)
            db.session.commit()
            flash(f"Saved changes to {cafe.name}.", "success")
            return redirect(url_for("all_cafes"))
    return render_template("update.html", cafe=cafe, values=values, errors=errors), 400 if errors else 200


@app.route("/report-closed/<int:cafe_id>", methods=["POST"])
@login_required
def delete_cafe(cafe_id):
    cafe = db.get_or_404(Cafe, cafe_id)
    name = cafe.name
    db.session.delete(cafe)
    db.session.commit()
    flash(f"Removed {name}.", "success")
    return redirect(url_for("all_cafes"))


# ---------------------------------------------------------------- JSON API (read-only)


@app.route("/api/cafes")
def api_cafes():
    """List cafés. Filters: ?q=text  ?loc=Area  ?wifi=1 ?sockets=1 ?calls=1 ?toilet=1"""
    cafes = query_cafes(request.args)
    return jsonify(count=len(cafes), cafes=[c.to_dict() for c in cafes])


@app.route("/api/cafes/<int:cafe_id>")
def api_cafe(cafe_id):
    cafe = db.session.get(Cafe, cafe_id)
    if not cafe:
        return jsonify(error="Café not found."), 404
    return jsonify(cafe=cafe.to_dict())


@app.route("/api/cafes/random")
def api_random():
    cafe = random_cafe_or_none()
    if not cafe:
        return jsonify(error="No cafés yet."), 404
    return jsonify(cafe=cafe.to_dict())


@app.route("/search")
def search():
    """Kept for older clients: exact area match, e.g. /search?loc=Peckham"""
    cafes = query_cafes({"loc": request.args.get("loc", "")}) if request.args.get("loc") else []
    if not cafes:
        return jsonify(error={"Not Found": "Sorry, we don't have a cafe at that location."}), 404
    return jsonify(cafes=[c.to_dict() for c in cafes])


# ---------------------------------------------------------------- errors


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(405)
def handle_error(error):
    if request.path.startswith("/api/"):
        return jsonify(error=error.description), error.code
    return render_template("error.html", error=error), error.code


# ---------------------------------------------------------------- CLI


@app.cli.command("create-admin")
@click.argument("email")
@click.password_option()
def create_admin(email, password):
    """Create an admin account, or reset its password: flask --app main create-admin you@example.com"""
    email = email.strip().lower()
    user = user_by_email(email)
    hashed = generate_password_hash(password)
    if user:
        user.password = hashed
        click.echo(f"Password updated for {email}.")
    else:
        db.session.add(User(email=email, password=hashed))
        click.echo(f"Admin {email} created.")
    db.session.commit()


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
