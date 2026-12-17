import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import yaml
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "app")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "controller")))

import main as app_main  # noqa: E402
import remediation_bot  # noqa: E402
from circuit_breaker import RemediationCircuitBreaker  # noqa: E402


def test_alert_rules_exclude_oom_from_crashloop():
    rules_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "k8s", "monitoring", "alert-rules.yaml")
    )
    with open(rules_path, "r", encoding="utf-8") as fh:
        cm = yaml.safe_load(fh)

    parsed_rules = yaml.safe_load(cm["data"]["alert-rules.yaml"])
    rules = {r["alert"]: r for r in parsed_rules["groups"][0]["rules"]}

    expected_alerts = {
        "AegisPodCrashLooping",
        "AegisContainerOOMKilled",
        "AegisHighCPUUsage",
        "AegisHighErrorRate",
        "AegisLatencySLOBreach",
    }
    assert expected_alerts.issubset(rules.keys())
    assert 'reason!="OOMKilled"' in rules["AegisPodCrashLooping"]["expr"]


def test_cpu_chaos_endpoint_and_status_reporting():
    app_client = TestClient(app_main.app)
    with patch.object(app_main, "CHAOS_ENABLED", True), patch.object(app_main, "CHAOS_SECRET", "cpu-test-key"):
        resp = app_client.post("/chaos/cpu?duration_sec=1", headers={"X-Chaos-Secret": "cpu-test-key"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "INJECTED"
        assert resp.json()["type"] == "CPU_BURN"

        status = app_client.get("/api/status")
        assert status.status_code == 200
        body = status.json()
        assert isinstance(body["cpu_percent"], (int, float))
        assert body["cpu_percent"] >= 0.0

        app_client.post("/chaos/reset", headers={"X-Chaos-Secret": "cpu-test-key"})


def test_e2e_oom_webhook_patch_recovery_and_incident_persistence(tmp_path):
    incidents_file = tmp_path / "incidents.json"
    controller_client = TestClient(remediation_bot.app)

    fake_container = SimpleNamespace(
        name="aegis-core",
        resources=SimpleNamespace(limits={"memory": "256Mi"}),
    )
    fake_deployment = SimpleNamespace(
        metadata=SimpleNamespace(generation=3),
        spec=SimpleNamespace(
            replicas=2,
            template=SimpleNamespace(spec=SimpleNamespace(containers=[fake_container])),
        ),
        status=SimpleNamespace(
            observed_generation=3,
            updated_replicas=2,
            ready_replicas=2,
            unavailable_replicas=0,
        ),
    )

    mock_apps = MagicMock()
    mock_apps.read_namespaced_deployment.return_value = fake_deployment

    mock_core = MagicMock()
    mock_core.list_namespaced_pod.return_value = SimpleNamespace(
        items=[SimpleNamespace(metadata=SimpleNamespace(name="aegis-core-test-pod"))]
    )
    mock_core.read_namespaced_pod_log.return_value = "MemoryError: OOM allocation failed"

    fresh_breaker = RemediationCircuitBreaker(max_attempts=3, window_seconds=600, cooldown_seconds=25)

    with patch.object(remediation_bot, "WEBHOOK_SECRET", "e2e-webhook-secret"), \
         patch.object(remediation_bot, "apps_v1", mock_apps), \
         patch.object(remediation_bot, "core_v1", mock_core), \
         patch.object(remediation_bot, "circuit_breaker", fresh_breaker), \
         patch.object(remediation_bot, "REPORTS_DIR", str(tmp_path)), \
         patch.object(remediation_bot, "REPORTS_FILE", str(incidents_file)):

        payload = {
            "alerts": [
                {
                    "status": "firing",
                    "labels": {
                        "alertname": "AegisContainerOOMKilled",
                        "namespace": "production-apps",
                        "deployment": "aegis-core",
                    },
                }
            ]
        }
        resp = controller_client.post(
            "/webhook/alert",
            headers={"X-Webhook-Secret": "e2e-webhook-secret"},
            json=payload,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "PROCESSED"
        assert data["remediations"][0]["healed"] is True
        assert data["remediations"][0]["action"] == "OOM_RESOURCE_BUFFER_RESTART"

        mock_apps.patch_namespaced_deployment.assert_called_once()
        patch_kwargs = mock_apps.patch_namespaced_deployment.call_args.kwargs
        patched_limit = patch_kwargs["body"]["spec"]["template"]["spec"]["containers"][0]["resources"]["limits"]["memory"]
        assert patched_limit == "320Mi"

        inc_resp = controller_client.get("/api/incidents")
        assert inc_resp.status_code == 200
        incidents = inc_resp.json()
        assert len(incidents) == 1
        assert incidents[0]["alert_name"] == "AegisContainerOOMKilled"
        assert incidents[0]["remediation_action"] == "OOM_RESOURCE_BUFFER_RESTART"
