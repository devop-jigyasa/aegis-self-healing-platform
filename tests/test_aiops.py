import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "controller")))

from aiops_engine import AIOpsDiagnosticEngine  # noqa: E402


def test_aiops_engine_signature_matching():
    engine = AIOpsDiagnosticEngine()
    report = engine.analyze_incident(
        alert_name="AegisContainerOOMKilled",
        resource_name="aegis-core",
        namespace="production-apps",
        logs="Container exceeded memory limit. Killed by kernel: MemoryError.",
        metrics={"alert_severity": "critical", "mttr": 21.4},
        remediation_action="OOM_RESOURCE_BUFFER_RESTART",
        mttr_seconds=21.4,
    )
    assert "incident_id" in report
    assert report["mttr_seconds"] == 21.4
    assert "Heap exhaustion" in report["post_mortem_md"]


def test_aiops_crashloop_signature():
    engine = AIOpsDiagnosticEngine()
    report = engine.analyze_incident(
        alert_name="AegisPodCrashLooping",
        resource_name="aegis-core",
        namespace="production-apps",
        logs="Process crashed unexpectedly with exit code 1.",
        metrics={"alert_severity": "critical", "mttr": 18.2},
        remediation_action="ROLLING_RESTART",
        mttr_seconds=18.2,
    )
    assert "Fatal process exit" in report["post_mortem_md"]
    assert report["alert_name"] == "AegisPodCrashLooping"


def test_aiops_unique_incident_ids_and_empty_logs_fallback():
    engine = AIOpsDiagnosticEngine()
    r1 = engine.analyze_incident(
        alert_name="AegisHighCPUUsage",
        resource_name="aegis-core",
        namespace="production-apps",
        logs="",
        metrics={},
        remediation_action="SCALE_OR_DRAIN",
        mttr_seconds=5.0,
    )
    r2 = engine.analyze_incident(
        alert_name="AegisHighCPUUsage",
        resource_name="aegis-core",
        namespace="production-apps",
        logs="",
        metrics={},
        remediation_action="SCALE_OR_DRAIN",
        mttr_seconds=5.0,
    )
    assert r1["incident_id"] != r2["incident_id"]
    assert "No logs available" in r1["post_mortem_md"]


def test_aiops_cpu_latency_and_error_rate_signatures():
    engine = AIOpsDiagnosticEngine()
    cases = {
        "AegisHighCPUUsage": "CPU saturation",
        "AegisLatencySLOBreach": "Latency SLO breach",
        "AegisHighErrorRate": "500 error cascade",
    }
    for alert_name, expected in cases.items():
        report = engine.analyze_incident(
            alert_name=alert_name,
            resource_name="aegis-core",
            namespace="production-apps",
            logs="",
            metrics={},
            remediation_action="ROLLING_RESTART",
            mttr_seconds=5.0,
        )
        assert expected in report["post_mortem_md"]
        assert "Health probe timeout" not in report["post_mortem_md"]


def test_aiops_real_timeline_and_unrecovered_incident():
    engine = AIOpsDiagnosticEngine()
    ok = engine.analyze_incident(
        alert_name="AegisContainerOOMKilled",
        resource_name="aegis-core",
        namespace="production-apps",
        logs="",
        metrics={},
        remediation_action="OOM_RESOURCE_BUFFER_RESTART",
        mttr_seconds=12.7,
        timeline={"breaker_approved": 0.5, "action_done": 0.7},
    )
    assert "T+0.5s" in ok["post_mortem_md"] and "T+0.7s" in ok["post_mortem_md"]
    assert "T+04.2s" not in ok["post_mortem_md"]
    bad = engine.analyze_incident(
        alert_name="AegisHighCPUUsage",
        resource_name="aegis-core",
        namespace="production-apps",
        logs="",
        metrics={},
        remediation_action="SCALE_OR_DRAIN",
        mttr_seconds=0.0,
        healed=False,
    )
    assert "not recovered" in bad["post_mortem_md"]
    assert "Incident closed" not in bad["post_mortem_md"]


_PROBE_LOGS = (
    'INFO:     10.244.0.1:52034 - "GET /ready HTTP/1.1" 200 OK\n'
    'INFO:     10.244.0.1:52026 - "GET /healthz HTTP/1.1" 200 OK\n'
    'INFO:     10.244.0.4:51596 - "GET /metrics HTTP/1.1" 200 OK\n'
)


def _report(alert_name, action, details=None, logs=_PROBE_LOGS, healed=True, mttr=12.0):
    return AIOpsDiagnosticEngine().analyze_incident(
        alert_name=alert_name,
        resource_name="aegis-core",
        namespace="production-apps",
        logs=logs,
        metrics={"alert_severity": "critical"},
        remediation_action=action,
        mttr_seconds=mttr,
        timeline={"breaker_approved": 0.5, "action_done": 0.7},
        healed=healed,
        details=details,
    )["post_mortem_md"]


def test_reports_are_different_for_each_scenario():
    oom = _report("AegisContainerOOMKilled", "OOM_RESOURCE_BUFFER_RESTART")
    crash = _report("AegisPodCrashLooping", "ROLLING_RESTART")
    cpu = _report("AegisHighCPUUsage", "SCALE_OR_DRAIN")
    latency = _report("AegisLatencySLOBreach", "ROLLING_RESTART")
    errors = _report("AegisHighErrorRate", "ROLLING_RESTART")
    reports = [oom, crash, cpu, latency, errors]
    # Remove the incident id line so only the real content is compared
    bodies = ["\n".join(r.splitlines()[1:]) for r in reports]
    assert len(set(bodies)) == 5
    assert "OOMKilled" in oom and "kernel" in oom
    assert "not an out-of-memory kill" in crash
    assert "No pod was restarted" in cpu
    assert "95th percentile" in latency
    assert "HTTP 500" in errors


def test_report_uses_recorded_facts_for_oom_and_cpu():
    oom = _report(
        "AegisContainerOOMKilled",
        "OOM_RESOURCE_BUFFER_RESTART",
        details={"memory_before": "256Mi", "memory_after": "320Mi", "memory_ceiling_mi": 1024, "ready": "2/2", "pod": "aegis-core-abc"},
    )
    assert "from 256Mi to 320Mi" in oom
    assert "2/2 replicas Ready" in oom
    assert "still says 256Mi" in oom
    cpu = _report(
        "AegisHighCPUUsage",
        "SCALE_OR_DRAIN",
        details={"replicas_before": 2, "replicas_after": 3, "replica_ceiling": 5, "ready": "3/3"},
    )
    assert "from 2 to 3 replicas" in cpu
    assert "--replicas=2" in cpu


def test_report_does_not_claim_what_it_did_not_do():
    refused = _report(
        "AegisContainerOOMKilled",
        "OOM_RESOURCE_BUFFER_RESTART",
        details={"refused": "the memory limit (1024Mi) is already at the safety ceiling of 1024Mi"},
        healed=False,
        mttr=0.0,
    )
    assert "did not change the memory limit" in refused
    assert "Raised the container memory limit" not in refused
    assert "Incident closed" not in refused
    fallback = _report("AegisHighCPUUsage", "SCALE_OR_DRAIN", details={"fallback": "restart"})
    assert "plain rolling restart" in fallback
    assert "Scaled the Deployment" not in fallback


def test_log_sample_hides_probe_noise_and_shows_real_500_lines():
    logs = _PROBE_LOGS + 'INFO:     10.244.0.1:3333 - "GET /api/work HTTP/1.1" 500 Internal Server Error\n'
    errors = _report("AegisHighErrorRate", "ROLLING_RESTART", logs=logs)
    assert "1 of the 1 non-probe log lines" in errors
    assert "GET /api/work" in errors
    assert "GET /healthz" not in errors
    assert "3 routine health-probe and metrics lines hidden" in errors
    only_probes = _report("AegisHighErrorRate", "ROLLING_RESTART")
    assert "no HTTP 500 lines" in only_probes


def test_report_text_has_no_python_dict_or_cut_lines():
    long_line = 'INFO:     10.244.0.1:1 - "GET /api/work HTTP/1.1" 500 ' + "x" * 400
    text = _report("AegisHighErrorRate", "ROLLING_RESTART", logs=long_line)
    assert "{'" not in text
    assert "..." in text  # an over-long line is shortened on purpose, never cut in the middle by characters
    assert "promise" not in text.lower()
    assert "Healthz probe" not in text
