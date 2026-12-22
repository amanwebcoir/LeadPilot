import re
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import app
from backend.auth import AuthMiddleware, hash_password, verify_password
from backend.db import AppUser, Base, Session, engine
from backend.auth_cli import create_user as create_cli_user
from starlette.middleware.sessions import SessionMiddleware


Base.metadata.create_all(engine)


def create_user(username: str = "audit-user", password: str = "correct horse battery") -> None:
    with Session() as session:
        session.add(AppUser(username=username, password_hash=hash_password(password)))
        session.commit()


def csrf_from(response) -> str:
    token = re.search(r'name="csrf_token" value="([^"]+)"', response.text)
    assert token is not None
    return token.group(1)


def test_password_hash_is_not_plaintext_and_verifies():
    stored = hash_password("a sufficiently long password")

    assert stored != "a sufficiently long password"
    assert stored.startswith("scrypt$")
    assert verify_password("a sufficiently long password", stored)
    assert not verify_password("wrong password", stored)


def test_interactive_user_provisioning_stores_only_password_hash():
    with patch("builtins.input", return_value="cli-user"), patch(
        "getpass.getpass",
        side_effect=["a sufficiently long password", "a sufficiently long password"],
    ):
        assert create_cli_user() == 0

    with Session() as session:
        user = session.query(AppUser).filter_by(username="cli-user").one()
        assert user.password_hash != "a sufficiently long password"
        assert verify_password("a sufficiently long password", user.password_hash)


def test_generated_user_credentials_are_printed_once_and_stored_as_a_hash(capsys):
    assert create_cli_user(generate_credentials=True) == 0
    output = capsys.readouterr().out
    username = re.search(r"Username: ([^\r\n]+)", output)
    password = re.search(r"Password: ([^\r\n]+)", output)
    assert username is not None
    assert password is not None

    with Session() as session:
        user = session.query(AppUser).filter_by(username=username.group(1)).one()
        assert user.password_hash != password.group(1)
        assert verify_password(password.group(1), user.password_hash)


def test_unauthenticated_dashboard_redirects_and_api_returns_401():
    client = TestClient(app, base_url="https://testserver")

    dashboard = client.get("/", follow_redirects=False)
    api = client.get("/api/email/campaigns")

    assert dashboard.status_code == 303
    assert dashboard.headers["location"] == "/login?next=%2F"
    assert api.status_code == 401
    assert api.json() == {"error": "Authentication required."}


def test_testing_auth_bypass_only_applies_to_direct_loopback_requests():
    test_app = FastAPI()

    @test_app.get("/protected")
    @test_app.post("/protected")
    def protected_route():
        return {"ok": True}

    test_app.add_middleware(AuthMiddleware, testing_auth_bypass_enabled=True)
    test_app.add_middleware(SessionMiddleware, secret_key="test-session-secret")

    local_client = TestClient(test_app, client=("127.0.0.1", 12345))
    remote_client = TestClient(test_app, client=("192.0.2.5", 12345))
    forwarded_client = TestClient(test_app, client=("127.0.0.1", 12345))

    assert local_client.get("/protected").status_code == 200
    assert local_client.post("/protected").status_code == 200
    assert remote_client.get("/protected", follow_redirects=False).status_code == 303
    assert (
        forwarded_client.get(
            "/protected",
            headers={"X-Forwarded-For": "127.0.0.1"},
            follow_redirects=False,
        ).status_code
        == 303
    )


def test_login_form_csrf_body_reaches_endpoint_and_session_is_secure():
    create_user()
    client = TestClient(app, base_url="https://testserver")
    login_page = client.get("/login")
    csrf_token = csrf_from(login_page)

    response = client.post(
        "/login",
        data={
            "username": "audit-user",
            "password": "correct horse battery",
            "next": "/settings",
            "csrf_token": csrf_token,
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/settings"
    cookie = response.headers["set-cookie"].lower()
    assert "secure" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert client.get("/settings").status_code == 200


def test_state_changing_api_requires_csrf_and_never_returns_encryption_key():
    create_user(username="api-user")
    client = TestClient(app, base_url="https://testserver")
    csrf_token = csrf_from(client.get("/login"))
    login = client.post(
        "/login",
        data={
            "username": "api-user",
            "password": "correct horse battery",
            "csrf_token": csrf_token,
        },
        follow_redirects=False,
    )
    assert login.status_code == 303

    rejected = client.post("/api/security/encryption/generate-key")
    csrf_token = csrf_from(client.get("/"))
    key_generation = client.post(
        "/api/security/encryption/generate-key",
        headers={"X-CSRF-Token": csrf_token},
    )
    status = client.get("/api/security/encryption/status")

    assert rejected.status_code == 403
    assert key_generation.status_code == 410
    assert key_generation.json() == {
        "error": "Encryption key generation is disabled in the web API. Manage it locally."
    }
    assert status.status_code == 200
    assert status.json()["valid"] is True
    assert "key" not in status.text.lower()


def test_login_rejects_bad_credentials_and_logout_clears_session():
    create_user(username="logout-user")
    client = TestClient(app, base_url="https://testserver")
    csrf_token = csrf_from(client.get("/login"))

    bad_login = client.post(
        "/login",
        data={
            "username": "logout-user",
            "password": "incorrect password",
            "csrf_token": csrf_token,
        },
        follow_redirects=False,
    )
    assert bad_login.status_code == 401
    assert "Invalid username or password." in bad_login.text

    csrf_token = csrf_from(client.get("/login"))
    good_login = client.post(
        "/login",
        data={
            "username": "logout-user",
            "password": "correct horse battery",
            "csrf_token": csrf_token,
        },
        follow_redirects=False,
    )
    assert good_login.status_code == 303
    csrf_token = csrf_from(client.get("/"))
    logged_out = client.post("/logout", data={"csrf_token": csrf_token}, follow_redirects=False)

    assert logged_out.status_code == 303
    assert logged_out.headers["location"] == "/login"
    assert client.get("/", follow_redirects=False).status_code == 303
