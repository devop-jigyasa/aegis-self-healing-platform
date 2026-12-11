import os
import sys
from unittest.mock import patch
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "controller")))

import remediation_bot  # noqa: E402


client = TestClient(remediation_bot.app)


def test_webhook_rejects_when_secret_not_configured():
    with patch.object(remediation_bot, "WEBHOOK_SECRET", None):
        resp = client.post("/webhook/alert", json={"alerts": []})
        assert resp.status_code == 401


def test_webhook_rejects_missing_or_wrong_secret():
    with patch.object(remediation_bot, "WEBHOOK_SECRET", "unit-test-secret-123"):
        resp_missing = client.post("/webhook/alert", json={"alerts": []})
        assert resp_missing.status_code == 401

        resp_wrong = client.post(
            "/webhook/alert",
            headers={"X-Webhook-Secret": "wrong-secret"},
            json={"alerts": []},
        )
        assert resp_wrong.status_code == 401

        resp_wrong_bearer = client.post(
            "/webhook/alert",
            headers={"Authorization": "Bearer wrong-secret"},
            json={"alerts": []},
        )
        assert resp_wrong_bearer.status_code == 401


def test_webhook_accepts_valid_secret_and_rejects_unknown_target():
    with patch.object(remediation_bot, "WEBHOOK_SECRET", "unit-test-secret-123"):
        payload = {
            "alerts": [
                {
                    "status": "firing",
                    "labels": {
                        "alertname": "AegisHighCPUUsage",
                        "namespace": "production-apps",
                        "deployment": "unknown-service",
                    },
                }
            ]
        }
        resp = client.post(
            "/webhook/alert",
            headers={"X-Webhook-Secret": "unit-test-secret-123"},
            json=payload,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["remediations"][0]["status"] == "REJECTED_UNKNOWN_TARGET"


def test_webhook_accepts_bearer_authorization():
    with patch.object(remediation_bot, "WEBHOOK_SECRET", "unit-test-secret-123"):
        resp = client.post(
            "/webhook/alert",
            headers={"Authorization": "Bearer unit-test-secret-123"},
            json={"alerts": []},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "PROCESSED"
