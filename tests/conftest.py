"""Shared fixtures. Env vars are set *before* importing the app, which configures itself on import."""

import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret"

import pytest  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

import main  # noqa: E402

CSRF = "test-csrf-token"


@pytest.fixture()
def app():
    main.app.config["TESTING"] = True
    with main.app.app_context():
        main.db.drop_all()
        main.db.create_all()
        yield main.app
        main.db.session.remove()


@pytest.fixture()
def client(app):
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["_csrf"] = CSRF
    return client


@pytest.fixture()
def cafe(app):
    cafe = main.Cafe(
        name="Grind Shoreditch",
        location="Shoreditch",
        map_url="https://maps.example.com/grind",
        img_url="https://img.example.com/grind.jpg",
        seats="20-30",
        has_toilet=True,
        has_wifi=True,
        has_sockets=False,
        can_take_calls=False,
        coffee_price="£2.80",
    )
    main.db.session.add(cafe)
    main.db.session.commit()
    return cafe


@pytest.fixture()
def admin(app):
    user = main.User(email="admin@example.com", password=generate_password_hash("s3cret-pass"))
    main.db.session.add(user)
    main.db.session.commit()
    return user


@pytest.fixture()
def logged_in(client, admin):
    client.post("/login", data={"email": "admin@example.com", "password": "s3cret-pass", "csrf_token": CSRF})
    return client
