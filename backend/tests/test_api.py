"""Automated API and privacy verification tests for SecureCheck."""

import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import select
from werkzeug.security import check_password_hash, generate_password_hash

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture()
def app_and_client(monkeypatch):
    """Create a Flask app and test client backed by a temporary SQLite database."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test_securecheck.db"
        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
        monkeypatch.setenv("SKIP_DB_INIT", "false")

        # Reset singleton engine between tests
        import database

        database._engine = None
        database._SessionLocal = None

        from app import create_app

        app = create_app()
        app.config["TESTING"] = True
        with app.test_client() as test_client:
            yield app, test_client

        if database._engine is not None:
            database._engine.dispose()
            database._engine = None
            database._SessionLocal = None


@pytest.fixture()
def client(app_and_client):
    return app_and_client[1]


def _create_user(username: str, password: str, role: str = "user"):
    import database
    from models import User

    with database.get_session() as session:
        user = User(
            username=username,
            password_hash=generate_password_hash(password),
            role=role,
        )
        session.add(user)
        session.commit()


def _login(client, username: str, password: str):
    return client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )


def test_health_and_liveness(client):
    live_res = client.get("/api/live")
    assert live_res.status_code == 200
    assert live_res.get_json()["status"] == "alive"

    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    data = health_res.get_json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"


def test_frontend_static_serving(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"Password Strength Checker" in res.data
    assert b"login.html" in res.data
    assert b"register.html" in res.data
    assert b"analytics.html" not in res.data

    analytics_html = client.get("/analytics.html")
    assert analytics_html.status_code == 302
    assert analytics_html.headers["Location"].endswith("/login.html")

    analytics_route = client.get("/analytics")
    assert analytics_route.status_code == 302
    assert analytics_route.headers["Location"].endswith("/login.html")

    for path in (
        "/login.html",
        "/register.html",
        "/admin.html",
        "/dashboard",
        "/dashboard.html",
        "/dashboard.js",
        "/auth.css",
        "/auth.js",
    ):
        page_res = client.get(path)
        assert page_res.status_code == 200

    js_res = client.get("/script.js")
    assert js_res.status_code == 200
    assert b"evaluatePassword" in js_res.data


def test_checks_validation(client):
    # Invalid JSON body
    res = client.post("/api/checks", data="not-json", content_type="application/json")
    assert res.status_code == 400

    # Extra unexpected fields must be rejected
    res = client.post(
        "/api/checks",
        json={"category": "weak", "password": "MySecretPassword123", "extra": "nope"},
    )
    assert res.status_code == 400
    assert "Only 'category' and optional 'password' fields are permitted" in res.get_json()["error"]

    # Empty or non-string password must be rejected
    assert client.post("/api/checks", json={"category": "weak", "password": ""}).status_code == 400
    assert client.post("/api/checks", json={"category": "weak", "password": 123}).status_code == 400

    # Invalid category
    res = client.post("/api/checks", json={"category": "ultra-strong"})
    assert res.status_code == 400

    # Non-string category
    res = client.post("/api/checks", json={"category": 123})
    assert res.status_code == 400


def test_hashed_password_stored_in_database(client):
    import database
    from models import CheckedPassword

    plaintext = "MySecretPassword123!"
    res1 = client.post("/api/checks", json={"category": "strong", "password": plaintext})
    assert res1.status_code == 201
    assert res1.get_json()["password_stored"] is True

    res2 = client.post("/api/checks", json={"category": "strong", "password": plaintext})
    assert res2.status_code == 201

    # Category-only submission still increments stats without inserting a password hash
    res3 = client.post("/api/checks", json={"category": "weak"})
    assert res3.status_code == 201
    assert res3.get_json()["password_stored"] is False

    with database.get_session() as session:
        rows = (
            session.execute(select(CheckedPassword).order_by(CheckedPassword.id.asc()))
            .scalars()
            .all()
        )

    assert len(rows) == 2
    for row in rows:
        assert row.category == "strong"
        assert row.password_hash != plaintext
        assert plaintext not in row.password_hash
        assert check_password_hash(row.password_hash, plaintext) is True

    # Each stored hash uses a unique random salt
    assert rows[0].password_hash != rows[1].password_hash


def test_record_checks_and_aggregate_stats(client):
    _create_user("admin1", "adminpass123", role="admin")
    assert _login(client, "admin1", "adminpass123").status_code == 200

    assert client.post("/api/checks", json={"category": "weak"}).status_code == 201
    assert client.post("/api/checks", json={"category": "weak"}).status_code == 201
    assert client.post("/api/checks", json={"category": "medium"}).status_code == 201
    assert client.post("/api/checks", json={"category": "strong"}).status_code == 201
    assert client.post("/api/checks", json={"category": " STRONG "}).status_code == 201

    stats_res = client.get("/api/stats")
    assert stats_res.status_code == 200
    stats = stats_res.get_json()
    assert stats["totals"] == {
        "total_checks": 5,
        "weak_count": 2,
        "medium_count": 1,
        "strong_count": 2,
    }
    assert len(stats["daily"]) == 1
    assert stats["daily"][0]["total_checks"] == 5

    daily_res = client.get("/api/stats/daily?days=7")
    assert daily_res.status_code == 200
    daily = daily_res.get_json()
    assert daily["days"] == 7
    assert daily["series"]["weak"] == [2]
    assert daily["series"]["medium"] == [1]
    assert daily["series"]["strong"] == [2]
    assert daily["series"]["total"] == [5]


def test_concurrent_atomic_increments(app_and_client):
    app, client = app_and_client
    # Verify concurrent requests do not lose increments
    categories = ["weak"] * 10 + ["medium"] * 10 + ["strong"] * 10

    def send_one(cat):
        with app.test_client() as thread_client:
            return thread_client.post("/api/checks", json={"category": cat}).status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(send_one, categories))

    assert all(code == 201 for code in statuses)

    _create_user("admin_conc", "adminpass123", role="admin")
    assert _login(client, "admin_conc", "adminpass123").status_code == 200

    totals = client.get("/api/stats").get_json()["totals"]
    assert totals["weak_count"] == 10
    assert totals["medium_count"] == 10
    assert totals["strong_count"] == 10
    assert totals["total_checks"] == 30


def test_daily_days_param_validation(client):
    _create_user("admin_val", "adminpass123", role="admin")
    assert _login(client, "admin_val", "adminpass123").status_code == 200

    assert client.get("/api/stats/daily?days=abc").status_code == 400
    assert client.get("/api/stats/daily?days=0").status_code == 400
    assert client.get("/api/stats/daily?days=400").status_code == 400


def test_frontend_privacy_rules():
    script_text = (PROJECT_ROOT / "frontend" / "script.js").read_text(encoding="utf-8")
    # Strip block and line comments before checking executable JS code
    code_only = re.sub(r"/\*[\s\S]*?\*/", "", script_text)
    code_only = re.sub(r"//.*", "", code_only)
    assert "localStorage" not in code_only
    assert "sessionStorage" not in code_only
    assert "console.log" not in code_only


def test_register_creates_user_role_only(client):
    import database
    from models import User

    res = client.post(
        "/api/auth/register",
        json={"username": "alice", "password": "userpass123"},
    )
    assert res.status_code == 201
    data = res.get_json()
    assert data["user"]["username"] == "alice"
    assert data["user"]["role"] == "user"

    # Duplicate username rejected
    dup_res = client.post(
        "/api/auth/register",
        json={"username": "alice", "password": "userpass123"},
    )
    assert dup_res.status_code == 409

    # Role escalation attempt rejected
    role_res = client.post(
        "/api/auth/register",
        json={"username": "bob", "password": "userpass123", "role": "admin"},
    )
    assert role_res.status_code == 400

    with database.get_session() as session:
        user = session.execute(select(User).where(User.username == "alice")).scalar_one()
        assert user.role == "user"
        assert user.password_hash != "userpass123"
        assert check_password_hash(user.password_hash, "userpass123") is True


def test_login_logout_and_session_cookie_flags(client):
    client.post(
        "/api/auth/register",
        json={"username": "charlie", "password": "userpass123"},
    )

    bad_res = _login(client, "charlie", "wrongpass")
    assert bad_res.status_code == 401

    ok_res = _login(client, "charlie", "userpass123")
    assert ok_res.status_code == 200
    assert ok_res.get_json()["user"]["role"] == "user"

    cookie_header = ok_res.headers.get("Set-Cookie", "")
    assert "HttpOnly" in cookie_header
    assert "SameSite=Lax" in cookie_header
    assert "; Secure" not in cookie_header

    me_res = client.get("/api/auth/me")
    assert me_res.status_code == 200
    assert me_res.get_json()["authenticated"] is True
    assert me_res.get_json()["user"]["username"] == "charlie"

    logout_res = client.post("/api/auth/logout")
    assert logout_res.status_code == 200

    me_after = client.get("/api/auth/me")
    assert me_after.status_code == 200
    assert me_after.get_json()["authenticated"] is False


def test_stats_require_admin(client):
    # Unauthenticated requests must be rejected
    assert client.get("/api/stats").status_code == 401
    assert client.get("/api/stats/daily").status_code == 401

    # Normal registered user must be rejected with 403
    client.post(
        "/api/auth/register",
        json={"username": "normaluser", "password": "userpass123"},
    )
    assert _login(client, "normaluser", "userpass123").status_code == 200
    assert client.get("/api/stats").status_code == 403
    assert client.get("/api/stats/daily").status_code == 403

    # Admin user gets 200
    _create_user("superadmin", "adminpass123", role="admin")
    assert _login(client, "superadmin", "adminpass123").status_code == 200
    assert client.get("/api/stats").status_code == 200
    assert client.get("/api/stats/daily").status_code == 200


def test_secret_key_derived_from_db_password(monkeypatch):
    from config import Config

    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.setenv("DB_PASSWORD", "shared_k8s_password")
    key1 = Config.get_secret_key()
    key2 = Config.get_secret_key()
    assert key1 == key2
    assert key1 != "shared_k8s_password"

    monkeypatch.setenv("SECRET_KEY", "custom-override-key")
    assert Config.get_secret_key() == "custom-override-key"


def test_create_admin_script(app_and_client, monkeypatch):
    import create_admin
    import database
    from models import User

    monkeypatch.setattr("builtins.input", lambda _prompt: "rootadmin")
    passwords = iter(["AdminPass123", "AdminPass123"])
    monkeypatch.setattr(create_admin.getpass, "getpass", lambda _prompt: next(passwords))

    exit_code = create_admin.main()
    assert exit_code == 0

    with database.get_session() as session:
        user = session.execute(select(User).where(User.username == "rootadmin")).scalar_one()
        assert user.role == "admin"
        assert check_password_hash(user.password_hash, "AdminPass123") is True


def test_dummy_data_seeding(app_and_client):
    import database
    import dummy_data
    from models import CheckedPassword, DailyStrengthStat, User

    # Pre-create one teammate as a normal user to verify promotion to admin
    _create_user("maryam", "oldpass123", role="user")

    first = dummy_data.seed_dummy_data()
    assert first["admins_created"] == 6
    assert first["admins_updated"] == 1
    assert first["days_added"] == 14
    assert first["samples_added"] == 3

    # Running a second time must be idempotent
    second = dummy_data.seed_dummy_data()
    assert second == {
        "admins_created": 0,
        "admins_updated": 0,
        "days_added": 0,
        "samples_added": 0,
    }

    with database.get_session() as session:
        admins = session.execute(select(User).order_by(User.username.asc())).scalars().all()
        assert {u.username for u in admins} == set(dummy_data.TEAM_ADMINS)
        assert all(u.role == "admin" for u in admins)
        assert all(
            check_password_hash(u.password_hash, dummy_data.DEFAULT_ADMIN_PASSWORD)
            for u in admins
        )
        assert len(session.execute(select(DailyStrengthStat)).scalars().all()) == 14
        assert len(session.execute(select(CheckedPassword)).scalars().all()) == 3


def test_personal_audit_and_reuse_detection(app_and_client):
    app, client = app_and_client
    import database
    from models import UserPasswordAudit

    # Unauthenticated requests rejected
    assert client.get("/api/my/audit").status_code == 401
    assert (
        client.post(
            "/api/my/audit",
            json={"label": "Gmail", "category": "strong", "password": "MySecretPassword1!"},
        ).status_code
        == 401
    )

    # Register and login User A
    assert (
        client.post(
            "/api/auth/register", json={"username": "user_a", "password": "UserPass123"}
        ).status_code
        == 201
    )
    assert _login(client, "user_a", "UserPass123").status_code == 200

    # Save first entry (unique)
    res1 = client.post(
        "/api/my/audit",
        json={"label": "Gmail", "category": "strong", "password": "SharedPassword123!"},
    )
    assert res1.status_code == 201
    data1 = res1.get_json()
    assert data1["is_reused"] is False
    assert data1["reused_with"] == []
    assert "reuse_fingerprint" not in data1["item"]

    # Save second entry with SAME password -> reuse detected
    res2 = client.post(
        "/api/my/audit",
        json={"label": "Bank", "category": "strong", "password": "SharedPassword123!"},
    )
    assert res2.status_code == 201
    data2 = res2.get_json()
    assert data2["is_reused"] is True
    assert data2["reused_with"] == ["Gmail"]

    # Save third entry with DIFFERENT password (weak) -> unique
    res3 = client.post(
        "/api/my/audit",
        json={"label": "OldForum", "category": "weak", "password": "123456"},
    )
    assert res3.status_code == 201
    assert res3.get_json()["is_reused"] is False

    # Verify summary & items
    summary_res = client.get("/api/my/audit")
    assert summary_res.status_code == 200
    body = summary_res.get_json()
    assert body["summary"] == {
        "total": 3,
        "weak_count": 1,
        "medium_count": 0,
        "strong_count": 2,
        "health_score": 67,
        "reused_count": 2,
    }
    assert len(body["items"]) == 3
    assert all("reuse_fingerprint" not in item for item in body["items"])

    # Verify DB does not store plaintext
    with database.get_session() as session:
        rows = session.execute(select(UserPasswordAudit)).scalars().all()
        assert len(rows) == 3
        for row in rows:
            assert row.reuse_fingerprint != "SharedPassword123!"
            assert len(row.reuse_fingerprint) == 64

    # IDOR check: User B cannot view or delete User A's audit entry
    first_id = data1["item"]["id"]
    with app.test_client() as client_b:
        assert (
            client_b.post(
                "/api/auth/register", json={"username": "user_b", "password": "UserPass123"}
            ).status_code
            == 201
        )
        assert _login(client_b, "user_b", "UserPass123").status_code == 200
        assert client_b.get("/api/my/audit").get_json()["summary"]["total"] == 0
        assert client_b.delete(f"/api/my/audit/{first_id}").status_code == 404

    # User A can delete their own entry
    assert client.delete(f"/api/my/audit/{first_id}").status_code == 200
    after_del = client.get("/api/my/audit").get_json()
    assert after_del["summary"]["total"] == 2
    assert after_del["summary"]["reused_count"] == 0


def test_change_password(client):
    assert (
        client.post(
            "/api/auth/change-password",
            json={"current_password": "old", "new_password": "newpass123"},
        ).status_code
        == 401
    )

    client.post("/api/auth/register", json={"username": "dana", "password": "OldPassword1"})
    assert _login(client, "dana", "OldPassword1").status_code == 200

    # Wrong current password rejected
    bad_res = client.post(
        "/api/auth/change-password",
        json={"current_password": "WrongPassword", "new_password": "NewPassword2"},
    )
    assert bad_res.status_code == 401

    # Valid password change succeeds
    ok_res = client.post(
        "/api/auth/change-password",
        json={"current_password": "OldPassword1", "new_password": "NewPassword2"},
    )
    assert ok_res.status_code == 200

    client.post("/api/auth/logout")
    assert _login(client, "dana", "OldPassword1").status_code == 401
    assert _login(client, "dana", "NewPassword2").status_code == 200
