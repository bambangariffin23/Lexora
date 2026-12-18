from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.user import User, UserSession


def test_register_login_me_logout_flow(client: TestClient, db_session: Session) -> None:
    settings = get_settings()

    # 1. Unauthenticated /auth/me fails
    assert client.get("/auth/me").status_code == 401

    # 2. Open registration succeeds and sets HttpOnly session cookie
    reg_res = client.post(
        "/auth/register",
        json={
            "email": "UserOne@Example.com",
            "password": "StrongPassword123!",
            "timezone": "Asia/Jakarta",
            "default_daily_new_word_goal": 15,
        },
    )
    assert reg_res.status_code == 201
    reg_data = reg_res.json()
    assert reg_data["user"]["email"] == "userone@example.com"
    assert reg_data["user"]["timezone"] == "Asia/Jakarta"
    assert reg_data["user"]["default_daily_new_word_goal"] == 15
    assert reg_data["csrf_token"]
    assert settings.session_cookie_name in reg_res.cookies

    # Password is stored hashed (Argon2), not plain text
    user_in_db = db_session.execute(select(User).where(User.email == "userone@example.com")).scalar_one()
    assert user_in_db.password_hash != "StrongPassword123!"
    assert user_in_db.password_hash.startswith("$argon2")

    # 3. Duplicate email registration returns 409
    dup_res = client.post(
        "/auth/register",
        json={"email": "userone@example.com", "password": "AnotherPassword123!"},
    )
    assert dup_res.status_code == 409

    # 4. /auth/me returns active user profile
    me_res = client.get("/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["user"]["email"] == "userone@example.com"
    csrf_token = me_res.json()["csrf_token"]

    # 5. Logout without CSRF fails with 403
    bad_logout = client.post("/auth/logout")
    assert bad_logout.status_code == 403

    # 6. Logout with CSRF succeeds and revokes session in PostgreSQL
    ok_logout = client.post("/auth/logout", headers={"X-CSRF-Token": csrf_token})
    assert ok_logout.status_code == 204
    assert client.get("/auth/me").status_code == 401

    sessions = db_session.execute(select(UserSession).where(UserSession.user_id == user_in_db.id)).scalars().all()
    assert len(sessions) == 1
    assert sessions[0].revoked_at is not None

    # 7. Login with valid credentials creates a new session
    login_res = client.post(
        "/auth/login",
        json={"email": "userone@example.com", "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 200
    new_csrf = login_res.json()["csrf_token"]
    assert client.get("/auth/me").status_code == 200

    # 8. Soft-delete / deactivate account revokes sessions and blocks future login
    deact_res = client.post("/auth/deactivate", headers={"X-CSRF-Token": new_csrf})
    assert deact_res.status_code == 204
    assert client.get("/auth/me").status_code == 401

    blocked_login = client.post(
        "/auth/login",
        json={"email": "userone@example.com", "password": "StrongPassword123!"},
    )
    assert blocked_login.status_code == 401


def test_auth_rate_limiting(client: TestClient) -> None:
    settings = get_settings()
    for _ in range(settings.rate_limit_auth_max_attempts):
        res = client.post(
            "/auth/login",
            json={"email": "nobody@example.com", "password": "WrongPassword123!"},
        )
        assert res.status_code == 401

    limited = client.post(
        "/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword123!"},
    )
    assert limited.status_code == 429


def test_multi_user_session_isolation(client: TestClient) -> None:
    # Register User A
    res_a = client.post(
        "/auth/register",
        json={"email": "alice@example.com", "password": "AlicePassword123!"},
    )
    assert res_a.status_code == 201
    cookie_a = dict(res_a.cookies)
    csrf_a = res_a.json()["csrf_token"]

    # Register User B in a clean cookie jar (new client cookies)
    client.cookies.clear()
    res_b = client.post(
        "/auth/register",
        json={"email": "bob@example.com", "password": "BobPassword123!"},
    )
    assert res_b.status_code == 201
    csrf_b = res_b.json()["csrf_token"]

    # User B's session cannot use User A's CSRF token
    bad_logout = client.post("/auth/logout", headers={"X-CSRF-Token": csrf_a})
    assert bad_logout.status_code == 403

    # User B logs out with User B's CSRF token; User A's session remains active
    assert client.post("/auth/logout", headers={"X-CSRF-Token": csrf_b}).status_code == 204
    client.cookies.clear()
    client.cookies.update(cookie_a)
    me_a = client.get("/auth/me")
    assert me_a.status_code == 200
    assert me_a.json()["user"]["email"] == "alice@example.com"

