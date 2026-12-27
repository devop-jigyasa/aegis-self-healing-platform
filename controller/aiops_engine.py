"""
AEGIS AIOps Incident Intelligence Engine
Rule-based incident reports: it combines the alert type, the facts the controller recorded while it acted
(old and new limits, replica counts, rollout state) and a sample of the pod logs into a plain-language report.
It is not a machine-learning model, and every sentence in a report comes from a fixed rule or from a recorded fact.
"""

import time
import uuid
from typing import Dict, Any, List, Optional, Tuple

# Lines written by kubelet probes and the Prometheus scraper. They are always successful noise,
# so they are counted but not shown in the log sample.
_NOISE_MARKERS = ('"GET /healthz', '"GET /ready', '"GET /metrics')

# Words that usually mark a real failure message in a log.
_FAILURE_MARKERS = ("Traceback", "Exception", "Error", "MemoryError", "Killed", "Fatal", "panic", "exit code", "Segmentation")

_MAX_SAMPLE_LINES = 8
_MAX_LINE_CHARS = 150


def _alert_kind(alert_name: str) -> Optional[str]:
    """Maps an alert name to one of the scenarios AEGIS has a specific playbook for."""
    if "OOM" in alert_name:
        return "oom"
    if "Crash" in alert_name:
        return "crash"
    if "CPU" in alert_name:
        return "cpu"
    if "Latency" in alert_name or "SLO" in alert_name:
        return "latency"
    if "ErrorRate" in alert_name or "HTTPError" in alert_name:
        return "errors"
    return None


_WHAT_HAPPENED = {
    "oom": (
        "A container of this workload used more memory than its limit, so the Linux kernel killed it "
        "(Kubernetes reason: OOMKilled). Requests that the container was serving at that moment were dropped."
    ),
    "crash": (
        "A container restarted recently, and its last stop was not an out-of-memory kill. So the process ended on its own "
        "(for example an uncaught exception or an explicit exit) or was stopped by something other than the memory limit. "
        "Kubernetes restarts such a container automatically."
    ),
    "cpu": (
        "The process used more CPU than the alert threshold for longer than the alert hold time. "
        "A process that is busy computing answers requests more slowly, because the requests wait for CPU time."
    ),
    "latency": (
        "Requests became slow. The 95th percentile of request duration (the time that 95 out of 100 requests stay under) "
        "went above the alert threshold, so at least 1 request in 20 was slower than the limit."
    ),
    "errors": (
        "Too many requests were answered with HTTP 500 (server error). "
        "The share of 500 responses went above the alert threshold over the alert window."
    ),
}

_SIGNATURES = {
    "oom": "Heap exhaustion: memory use grew past the container limit",
    "crash": "Fatal process exit: the container stopped (not an out-of-memory kill)",
    "cpu": "CPU saturation: a compute-bound workload",
    "latency": "Latency SLO breach: slow request handling",
    "errors": "500 error cascade: many requests fail with HTTP 500",
}

_RESTART_REASON = {
    "crash": (
        "Kubernetes restarts the crashed container by itself. AEGIS adds a rolling restart so that every pod of the "
        "Deployment starts from a clean state, not only the one that crashed."
    ),
    "latency": (
        "Slowness that comes from the process itself (stuck threads, leaked memory, an injected delay) is cleared when "
        "the process is replaced. A restart does not fix a slow database or a slow downstream service."
    ),
    "errors": (
        "Errors that come from the state of a running process are cleared when the process is replaced. "
        "A restart does not fix a bug in the code or a failing dependency."
    ),
}

_VERIFY_LIMIT = {
    "oom": "This confirms the pods run with the new limit and are Ready. It does not show that the memory problem itself is gone.",
    "crash": "This confirms the pods are Ready. It does not show that the bug behind the exit is fixed.",
    "cpu": (
        "Scaling does not stop the busy process. CPU on the pod that was already busy stays high until its work ends; "
        "the new replica only adds capacity."
    ),
    "latency": (
        "This confirms the pods are Ready. It does not measure latency again: the alert clears when Prometheus "
        "sees the 95th percentile back under its threshold."
    ),
    "errors": (
        "This confirms the pods are Ready. It does not measure the error rate again: the alert clears when Prometheus "
        "sees the share of HTTP 500 back under its threshold."
    ),
}


def _split_log_lines(logs: str) -> Tuple[List[str], int, int]:
    """Returns (lines worth showing, number of hidden probe/scrape lines, total number of lines)."""
    lines = [" ".join(raw.split()) for raw in (logs or "").splitlines() if raw.strip()]
    kept = [ln for ln in lines if not any(marker in ln for marker in _NOISE_MARKERS)]
    return kept, len(lines) - len(kept), len(lines)


def _short(line: str) -> str:
    return line if len(line) <= _MAX_LINE_CHARS else line[: _MAX_LINE_CHARS - 3] + "..."


def _log_evidence(kind: Optional[str], logs: str, pod: str) -> Tuple[str, List[str]]:
    """Returns (one honest sentence about what the logs show, log lines to display)."""
    kept, hidden, total = _split_log_lines(logs)
    if total == 0 or (logs or "").strip() == "No logs available":
        return "No logs available for this incident.", []

    failure_lines = [ln for ln in kept if any(marker in ln for marker in _FAILURE_MARKERS)]
    status_500 = [ln for ln in kept if " 500 " in ln]
    pod_ref = pod or "<pod>"

    if kind == "errors":
        if status_500:
            sentence = f"{len(status_500)} of the {len(kept)} non-probe log lines sampled from one pod are HTTP 500 responses."
            return sentence, status_500[-_MAX_SAMPLE_LINES:]
        sentence = (
            "The log sample from one pod has no HTTP 500 lines. Each pod keeps its own state, "
            "so the failing pod can be another replica."
        )
        return sentence, kept[-_MAX_SAMPLE_LINES:]

    if kind == "latency":
        sentence = (
            "Web-server access logs do not record how long a request took, so slow requests cannot be seen in them. "
            "The evidence for this alert is the 95th percentile metric in Prometheus."
        )
        return sentence, kept[-_MAX_SAMPLE_LINES:]

    if kind == "cpu":
        sentence = "CPU use is a metric, not a log event, so the logs do not show it. The evidence for this alert is the CPU gauge in Prometheus."
        return sentence, kept[-_MAX_SAMPLE_LINES:]

    if kind == "oom":
        if failure_lines:
            return "The sampled logs contain these error lines.", failure_lines[-_MAX_SAMPLE_LINES:]
        sentence = (
            "No error message in the sampled logs. A process killed by the kernel cannot write a last message, "
            "so clean logs are normal for an OOM kill."
        )
        return sentence, kept[-_MAX_SAMPLE_LINES:]

    if kind == "crash":
        if failure_lines:
            return "The sampled logs contain these error lines.", failure_lines[-_MAX_SAMPLE_LINES:]
        sentence = (
            "No error message in the sampled logs. A process that exits abruptly can log nothing. "
            f"The exit code is under Last State in kubectl describe pod {pod_ref}, and the previous container's logs are in "
            f"kubectl logs {pod_ref} --previous. Both work only while that pod exists. After a successful rolling restart "
            "the pod is replaced and these commands return NotFound."
        )
        return sentence, kept[-_MAX_SAMPLE_LINES:]

    if failure_lines:
        return "The sampled logs contain these error lines.", failure_lines[-_MAX_SAMPLE_LINES:]
    return "The sampled logs contain no error lines.", kept[-_MAX_SAMPLE_LINES:]


def _recommendations(kind: Optional[str], resource_name: str, namespace: str, pod: str, d: Dict[str, Any]) -> List[str]:
    pod_ref = pod or "<pod>"
    if kind == "oom":
        recs = ["Find what is using the memory (a leak or one large allocation). A higher limit only buys time."]
        if d.get("memory_before") and d.get("memory_after"):
            recs.append(
                f"The limit {d['memory_after']} exists only in the live cluster. k8s/base/app-deployment.yaml still says "
                f"{d['memory_before']}, so applying the manifest again sets it back to {d['memory_before']}. "
                "Update the file if the higher limit should stay."
            )
        recs.append("Keep the memory request close to normal use, so Kubernetes places the pods on nodes that really have room.")
        return recs
    if kind == "crash":
        return [
            f"To find the exit reason, read kubectl logs {pod_ref} --previous and Last State in kubectl describe pod {pod_ref} "
            "before the pod is replaced. After the rolling restart that pod no longer exists, so for the next crash run these "
            "commands at once or keep the logs outside the pod.",
            "Fix the cause of the exit (uncaught exception, failed start-up step or explicit exit call). A restart does not remove the bug.",
            "If the crash repeats, the circuit breaker stops further automatic restarts, so a persistent bug reaches a human.",
        ]
    if kind == "cpu":
        recs = ["Find the code that is using the CPU (a profiler or a stack sample of the busy pod). A new replica spreads the load but does not remove the cause."]
        if d.get("replicas_before") and d.get("replicas_after"):
            recs.append(
                f"The Deployment now runs {d['replicas_after']} replicas, and AEGIS never scales it back down. Lower it yourself: "
                f"kubectl scale deployment/{resource_name} -n {namespace} --replicas={d['replicas_before']} (or apply the manifest again)."
            )
        else:
            recs.append("AEGIS never scales a Deployment back down. Lower the replica count yourself when the load is gone.")
        recs.append("If this load is normal, set CPU requests and limits to match it and consider an autoscaler (HPA), so capacity follows the load.")
        return recs
    if kind == "latency":
        return [
            "Find what the slow requests wait for: a downstream call, a lock, or CPU or memory pressure.",
            "Use the request duration histogram in Prometheus (aegis_http_request_duration_seconds) to see when the slowdown began, "
            "and compare that time with deployments or traffic changes.",
            "If the slowness returns after this restart, the cause is outside the process (a dependency or the load), and restarting pods will not fix it.",
        ]
    if kind == "errors":
        return [
            "Find which routes fail: the counter aegis_http_requests_total is split by endpoint and status code, and the application logs show the failing requests.",
            "Check what changed just before the errors began (a deployment, a configuration change or a dependency).",
            "If the errors return after this restart, the cause is in the code or in a dependency, not in the state of one process.",
        ]
    return [
        f"Read the pod events and logs (kubectl describe pod {pod_ref}, kubectl logs {pod_ref}).",
        "AEGIS has no specific playbook for this alert, so it only did a rolling restart. Add a rule for it if it keeps happening.",
    ]


def _actions_taken(kind: Optional[str], remediation_action: str, d: Dict[str, Any]) -> List[str]:
    """What the controller did, using the facts it recorded while acting."""
    if remediation_action == "OOM_RESOURCE_BUFFER_RESTART":
        if d.get("refused"):
            return [f"AEGIS did not change the memory limit: {d['refused']}."]
        if d.get("fallback") == "restart":
            return ["AEGIS could not change the memory limit, so it did a plain rolling restart instead."]
        if d.get("memory_before") and d.get("memory_after"):
            cap = f", capped at {d['memory_ceiling_mi']}Mi" if d.get("memory_ceiling_mi") else ""
            return [
                f"Raised the container memory limit from {d['memory_before']} to {d['memory_after']} (+25%{cap}).",
                "The change to the pod template made Kubernetes replace the pods in a rolling update.",
            ]
        return ["Raised the container memory limit by 25% (up to a safety cap) and replaced the pods in a rolling update."]
    if remediation_action == "SCALE_OR_DRAIN":
        if d.get("refused"):
            return [f"AEGIS did not add a replica: {d['refused']}."]
        if d.get("fallback") == "restart":
            return ["AEGIS could not scale the Deployment, so it did a plain rolling restart instead."]
        if d.get("replicas_before") and d.get("replicas_after"):
            cap = f" (cap {d['replica_ceiling']})" if d.get("replica_ceiling") else ""
            return [
                f"Scaled the Deployment from {d['replicas_before']} to {d['replicas_after']} replicas{cap}, so more pods share the load.",
                "No pod was restarted.",
            ]
        return ["Added one replica (up to a safety cap), so more pods share the load. No pod was restarted."]
    lines = ["Started a rolling restart: the pods are replaced gradually with fresh ones, so the service keeps answering."]
    if kind in _RESTART_REASON:
        lines.append(_RESTART_REASON[kind])
    elif kind is None:
        lines.append("AEGIS has no specific playbook for this alert, so it used its default action.")
    return lines


class AIOpsDiagnosticEngine:
    def __init__(self):
        pass

    def analyze_incident(
        self,
        alert_name: str,
        resource_name: str,
        namespace: str,
        logs: str,
        metrics: Dict[str, Any],
        remediation_action: str,
        mttr_seconds: float,
        timeline: Optional[Dict[str, float]] = None,
        healed: bool = True,
        details: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Builds a structured incident report. `details` holds facts the controller recorded (all optional)."""
        incident_id = f"INC-{uuid.uuid4().hex[:8].upper()}"
        d: Dict[str, Any] = details or {}
        logs = logs or ""
        kind = _alert_kind(alert_name)
        pod = str(d.get("pod") or "")

        # Likely cause: rule-based guess from the alert type and keywords in the logs
        signatures: List[str] = []
        if kind == "oom" or "MemoryError" in logs:
            signatures.append(_SIGNATURES["oom"])
        if kind == "crash" or "exit code 1" in logs:
            signatures.append(_SIGNATURES["crash"])
        if kind == "errors" or "HTTP 500" in logs or "500 Internal Server Error" in logs:
            signatures.append(_SIGNATURES["errors"])
        if kind == "cpu":
            signatures.append(_SIGNATURES["cpu"])
        if kind == "latency":
            signatures.append(_SIGNATURES["latency"])
        if not signatures:
            signatures.append("Health probe timeout / process unresponsiveness")
        probable_root_cause = "; ".join(dict.fromkeys(signatures))

        # Section 1: what happened
        happened: List[str] = []
        if d.get("description"):
            happened.append(f"* **Alert says:** {d['description']}")
        if pod:
            happened.append(f"* **Pod named in the alert:** `{pod}`")
        happened.append(f"* **Likely cause (rule-based guess from the alert type and logs):** {probable_root_cause}")
        what_text = _WHAT_HAPPENED.get(
            kind or "",
            "AEGIS has no specific playbook for this alert type. It received the alert and applied its default action.",
        )

        # Section 2: what AEGIS did, and how recovery was checked
        did = [f"* {line}" for line in _actions_taken(kind, remediation_action, d)]
        ready = d.get("ready")
        if healed:
            ready_text = f"{ready} replicas Ready" if ready else "all replicas Ready"
            did.append(f"* Then it watched the Deployment status until the rollout finished: {ready_text}, none unavailable.")
            if kind in _VERIFY_LIMIT:
                did.append(f"* {_VERIFY_LIMIT[kind]}")
        else:
            did.append("* The Deployment did not report a finished, healthy rollout within the verification window, so the incident is left open.")

        # Section 3: timeline from the controller's own clock
        timeline = timeline or {}
        breaker_t = timeline.get("breaker_approved")
        action_t = timeline.get("action_done")
        timeline_lines = ["* `T+0.0s`: Alert received by the AEGIS controller."]
        if breaker_t is not None:
            timeline_lines.append(f"* `T+{breaker_t:.1f}s`: Circuit breaker allowed the action.")
        if action_t is not None:
            timeline_lines.append(f"* `T+{action_t:.1f}s`: Action executed: `{remediation_action}`.")
        if healed:
            timeline_lines.append(f"* `T+{mttr_seconds:.1f}s`: Rollout verified, all replicas Ready. Incident closed.")
            mttr_text = f"{round(mttr_seconds, 2)}s"
        else:
            timeline_lines.append("* Recovery was NOT verified within the verification window. Incident left open.")
            mttr_text = "not recovered"

        # Section 4: log evidence (honest about what the logs can and cannot show)
        evidence, shown_lines = _log_evidence(kind, logs, pod)
        _, hidden, _total = _split_log_lines(logs)
        evidence_md = evidence
        if shown_lines:
            hidden_note = f" ({hidden} routine health-probe and metrics lines hidden)" if hidden else ""
            evidence_md += f"\n\nLast lines from one pod{hidden_note}:\n```text\n" + "\n".join(_short(ln) for ln in shown_lines) + "\n```"
        elif hidden and logs.strip() != "No logs available":
            evidence_md += f" The sample holds only {hidden} routine health-probe and metrics lines, all successful."

        recs = _recommendations(kind, resource_name, namespace, pod, d)
        severity = (metrics or {}).get("alert_severity")

        header = [
            f"# Incident report {incident_id}",
            f"**Alert:** {alert_name}",
            f"**Resource:** {namespace}/{resource_name}",
            f"**Action taken:** {remediation_action}",
            f"**Time to recovery (MTTR):** {mttr_text}",
        ]
        if severity:
            header.append(f"**Severity:** {severity}")

        report_markdown = "\n".join(header) + "\n\n---\n\n"
        report_markdown += "### 1. What happened\n" + what_text + "\n" + "\n".join(happened) + "\n\n"
        report_markdown += "### 2. What AEGIS did\n" + "\n".join(did) + "\n\n"
        report_markdown += "### 3. Timeline\n" + "\n".join(timeline_lines) + "\n"
        report_markdown += "* MTTR counts from the moment the controller received the alert. The time Prometheus needed to notice the problem is not included.\n\n"
        report_markdown += "### 4. What the logs show\n" + evidence_md + "\n\n"
        report_markdown += "### 5. What to do next\n" + "\n".join(f"* {r}" for r in recs) + "\n"

        return {
            "incident_id": incident_id,
            "timestamp": time.time(),
            "alert_name": alert_name,
            "resource": f"{namespace}/{resource_name}",
            "mttr_seconds": round(mttr_seconds, 2),
            "remediation_action": remediation_action,
            "post_mortem_md": report_markdown,
        }
