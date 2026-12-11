import os
import sys
from unittest.mock import patch
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "app")))

import main as app_main  # noqa: E402


client = TestClient(app_main.app)


def test_healthz_and_ready_nominal():
    health_resp = client.get("/healthz")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "HEALTHY"

    ready_resp = client.get("/ready")
    assert ready_resp.status_code == 200
    assert ready_resp.json()["status"] == "READY"


def test_status_and_metrics_endpoints():
    status_resp = client.get("/api/status")
    assert status_resp.status_code == 200
    data = status_resp.json()
    assert data["service"] == "AEGIS Core Service"
    assert "chaos_enabled" in data
    assert "chaos_auth_required" in data

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200
    assert "aegis_http_requests_total" in metrics_resp.text

    work_resp = client.get("/api/work")
    assert work_resp.status_code == 200
    assert work_resp.json()["status"] == "ok"


def test_chaos_auth_and_disabled_guardrails():
    with patch.object(app_main, "CHAOS_ENABLED", True), patch.object(app_main, "CHAOS_SECRET", "test-chaos-key"):
        unauth = client.post("/chaos/latency?seconds=0.1")
        assert unauth.status_code == 401

        wrong = client.post("/chaos/latency?seconds=0.1", headers={"X-Chaos-Secret": "bad-key"})
        assert wrong.status_code == 401

        valid = client.post("/chaos/latency?seconds=0.1", headers={"X-Chaos-Secret": "test-chaos-key"})
        assert valid.status_code == 200
        assert valid.json()["status"] == "INJECTED"

        reset = client.post("/chaos/reset", headers={"X-Chaos-Secret": "test-chaos-key"})
        assert reset.status_code == 200
        assert reset.json()["status"] == "CLEARED"

    with patch.object(app_main, "CHAOS_ENABLED", False):
        disabled = client.post("/chaos/oom?megabytes=10")
        assert disabled.status_code == 403


def test_cors_preflight_on_chaos_endpoint():
    preflight = client.options(
        "/chaos/oom",
        headers={
            "Origin": "http://localhost:8080",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "X-Chaos-Secret",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == "http://localhost:8080"


def test_controller_proxy_endpoints_return_503_when_unreachable():
    with patch("urllib.request.urlopen", side_effect=OSError("unreachable")):
        cb_resp = client.get("/api/circuit-breaker")
        assert cb_resp.status_code == 503

        inc_resp = client.get("/api/incidents")
        assert inc_resp.status_code == 503
