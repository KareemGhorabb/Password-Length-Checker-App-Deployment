"""Automated API and privacy verification tests for SecureCheck."""

import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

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

    analytics_html = client.get("/analytics.html")
    assert analytics_html.status_code == 200
    assert b"Password Strength Analysis" in analytics_html.data

    analytics_route = client.get("/analytics")
    assert analytics_route.status_code == 200
    assert b"Password Strength Analysis" in analytics_route.data

    js_res = client.get("/script.js")
    assert js_res.status_code == 200
    assert b"evaluatePassword" in js_res.data


def test_checks_validation_and_privacy_guard(client):
    # Invalid JSON body
    res = client.post("/api/checks", data="not-json", content_type="application/json")
    assert res.status_code == 400

    # Extra field (e.g. password accidentally included) must be rejected
    res = client.post(
        "/api/checks",
        json={"category": "weak", "password": "MySecretPassword123"},
    )
    assert res.status_code == 400
    assert "Only the 'category' field is permitted" in res.get_json()["error"]

    # Invalid category
    res = client.post("/api/checks", json={"category": "ultra-strong"})
    assert res.status_code == 400

    # Non-string category
    res = client.post("/api/checks", json={"category": 123})
    assert res.status_code == 400


def test_record_checks_and_aggregate_stats(client):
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

    totals = client.get("/api/stats").get_json()["totals"]
    assert totals["weak_count"] == 10
    assert totals["medium_count"] == 10
    assert totals["strong_count"] == 10
    assert totals["total_checks"] == 30


def test_daily_days_param_validation(client):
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
