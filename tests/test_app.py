"""Smoke tests for the main user flows: browsing, adding, admin edits and the JSON API."""

import pytest

import main
from tests.conftest import CSRF

CAFE_FORM = {
    "name": "Bean There",
    "loc": "Peckham",
    "map_url": "https://maps.example.com/bean",
    "img_url": "https://img.example.com/bean.jpg",
    "seats": "10-20",
    "wifi": "on",
    "csrf_token": CSRF,
}


# ---------------------------------------------------------------- pages


@pytest.mark.parametrize("path", ["/", "/add", "/login"])
def test_public_pages_render(client, path):
    assert client.get(path).status_code == 200


def test_home_lists_cafe(client, cafe):
    assert "Grind Shoreditch" in client.get("/").get_data(as_text=True)


def test_cafe_detail_and_404(client, cafe):
    assert client.get(f"/cafe/{cafe.id}").status_code == 200
    assert client.get("/cafe/9999").status_code == 404


def test_random_redirects_to_a_cafe(client, cafe):
    response = client.get("/random")
    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/cafe/{cafe.id}")


# ---------------------------------------------------------------- adding


def test_add_cafe(client):
    response = client.post("/add", data=CAFE_FORM)
    assert response.status_code == 302
    added = main.db.session.execute(main.db.select(main.Cafe)).scalar_one()
    assert added.name == "Bean There"
    assert added.has_wifi is True
    assert added.has_sockets is False


def test_add_cafe_validation_errors(client):
    response = client.post("/add", data={**CAFE_FORM, "name": "", "map_url": "not-a-url"})
    assert response.status_code == 400


def test_add_duplicate_name_rejected(client, cafe):
    response = client.post("/add", data={**CAFE_FORM, "name": "grind shoreditch"})
    assert response.status_code == 400


def test_post_without_csrf_token_rejected(client):
    data = {k: v for k, v in CAFE_FORM.items() if k != "csrf_token"}
    assert client.post("/add", data=data).status_code == 400


# ---------------------------------------------------------------- auth and admin


def test_admin_pages_require_login(client, cafe):
    assert client.get("/all_cafes").status_code == 302
    assert client.post(f"/report-closed/{cafe.id}", data={"csrf_token": CSRF}).status_code == 302
    assert main.db.session.get(main.Cafe, cafe.id) is not None


def test_login_wrong_password(client, admin):
    response = client.post(
        "/login", data={"email": "admin@example.com", "password": "nope", "csrf_token": CSRF}
    )
    assert response.status_code == 401


def test_login_rejects_offsite_next(client, admin):
    data = {
        "email": "admin@example.com",
        "password": "s3cret-pass",
        "csrf_token": CSRF,
        "next": r"/\evil.com",
    }
    response = client.post("/login", data=data)
    assert response.headers["Location"].endswith("/all_cafes")


@pytest.mark.parametrize(
    ("target", "safe"),
    [
        ("/cafe/1", True),
        ("", False),
        ("//evil.com", False),
        (r"/\evil.com", False),
        ("https://evil.com", False),
    ],
)
def test_is_safe_next(target, safe):
    assert main.is_safe_next(target) is safe


def test_admin_can_update_and_delete(logged_in, cafe):
    assert logged_in.get("/all_cafes").status_code == 200
    response = logged_in.post(f"/update-cafe/{cafe.id}", data={**CAFE_FORM, "name": "Grind 2"})
    assert response.status_code == 302
    assert main.db.session.get(main.Cafe, cafe.id).name == "Grind 2"

    response = logged_in.post(f"/report-closed/{cafe.id}", data={"csrf_token": CSRF})
    assert response.status_code == 302
    assert main.db.session.get(main.Cafe, cafe.id) is None


# ---------------------------------------------------------------- JSON API


def test_api_list_and_filters(client, cafe):
    assert client.get("/api/cafes").get_json()["count"] == 1
    assert client.get("/api/cafes?wifi=1").get_json()["count"] == 1
    assert client.get("/api/cafes?sockets=1").get_json()["count"] == 0
    assert client.get("/api/cafes?q=grind").get_json()["count"] == 1


def test_api_single_and_random(client, cafe):
    assert client.get(f"/api/cafes/{cafe.id}").get_json()["cafe"]["name"] == "Grind Shoreditch"
    assert client.get("/api/cafes/9999").status_code == 404
    assert client.get("/api/cafes/random").get_json()["cafe"]["id"] == cafe.id


def test_legacy_search(client, cafe):
    assert len(client.get("/search?loc=shoreditch").get_json()["cafes"]) == 1
    assert client.get("/search?loc=Nowhere").status_code == 404


def test_create_admin_cli(app):
    result = app.test_cli_runner().invoke(
        args=["create-admin", "new@example.com"], input="pw123456\npw123456\n"
    )
    assert "created" in result.output
    assert main.user_by_email("new@example.com") is not None
