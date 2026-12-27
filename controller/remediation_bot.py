"""
AEGIS Autonomous Remediation Controller
Receives Prometheus Alertmanager webhooks, enforces circuit breaking policies,
triggers bounded Kubernetes remediation actions, verifies health, and records MTTR.
"""

import os
import re
import json
import time
import hmac
import asyncio
import logging
from typing import Dict, Any, Optional
from datetime import datetime

from fastapi import FastAPI, Request, Response
from prometheus_client import Counter, generate_latest, CONTENT_TYPE_LATEST

from circuit_breaker import RemediationCircuitBreaker
from aiops_engine import AIOpsDiagnosticEngine

try:
    from kubernetes import client, config
    K8S_AVAILABLE = True
except ImportError:
    K8S_AVAILABLE = False

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("aegis-controller")

app = FastAPI(title="AEGIS Autonomous SRE Controller")

CB_MAX_ATTEMPTS = int(os.getenv("CIRCUIT_BREAKER_MAX_ATTEMPTS", "3"))
CB_WINDOW_SECONDS = int(os.getenv("CIRCUIT_BREAKER_WINDOW_SECONDS", "600"))
CB_COOLDOWN_SECONDS = int(os.getenv("CIRCUIT_BREAKER_COOLDOWN_SECONDS", "25"))

circuit_breaker = RemediationCircuitBreaker(
    max_attempts=CB_MAX_ATTEMPTS,
    window_seconds=CB_WINDOW_SECONDS,
    cooldown_seconds=CB_COOLDOWN_SECONDS,
)
aiops_engine = AIOpsDiagnosticEngine()

# Prometheus Telemetry Counter (Item 15)
REMEDIATION_COUNTER = Counter(
    "aegis_remediation_actions_total",
    "Total automated remediation actions executed by AEGIS controller",
    ["action_type", "status", "target_deployment"]
)

# P3 Item 23: Shared secret for Alertmanager webhook authentication
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")

# Remediation safety ceilings and target allowlist
MAX_MEMORY_LIMIT_MI = int(os.getenv("MAX_MEMORY_LIMIT_MI", "1024"))
MAX_REPLICAS = int(os.getenv("MAX_REPLICAS", "5"))
ALLOWED_DEPLOYMENTS = {
    d.strip() for d in os.getenv("ALLOWED_DEPLOYMENTS", "aegis-core").split(",") if d.strip()
}

# Defect B3 Fix: Ensure reports directory is in a writable location for non-root containers
REPORTS_DIR = os.environ.get("REPORTS_DIR", os.path.join(os.path.dirname(os.path.dirname(__file__)), "reports"))
REPORTS_FILE = os.path.join(REPORTS_DIR, "incidents.json")

# Fallback writable path for strict read-only non-root container filesystems
FALLBACK_REPORTS_FILE = "/tmp/aegis-incidents.json"

# Initialize K8s client (works both in-cluster and via local kubeconfig)
apps_v1 = None
core_v1 = None
if K8S_AVAILABLE:
    try:
        config.load_incluster_config()
        logger.info("Loaded in-cluster Kubernetes configuration.")
    except Exception:
        try:
            config.load_kube_config()
            logger.info("Loaded local kubeconfig configuration.")
        except Exception as e:
            logger.warning(f"Could not load Kubernetes configuration: {e}")

    try:
        apps_v1 = client.AppsV1Api()
        core_v1 = client.CoreV1Api()
    except Exception:
        pass


def _save_incident_report(report_data: Dict[str, Any]):
    """Persists incident records for auditing and MTTR benchmarking (Defect B3 Fix)."""
    target_path = REPORTS_FILE
    try:
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
    except Exception:
        target_path = FALLBACK_REPORTS_FILE

    try:
        reports = []
        if os.path.exists(target_path):
            with open(target_path, "r") as f:
                try:
                    reports = json.load(f)
                except Exception:
                    reports = []
        reports.append(report_data)
        with open(target_path, "w") as f:
            json.dump(reports, f, indent=2)
        logger.info(f"Persisted incident report {report_data.get('incident_id')} to {target_path}")
    except Exception as e:
        logger.error(f"Failed to save incident report: {e}")


def _resolve_target_deployment(namespace: str, target_name: str) -> Optional[str]:
    """Resolves a pod or raw label to its parent Deployment; rejects unknown targets."""
    if not target_name:
        return None

    if not apps_v1:
        return target_name if target_name in ALLOWED_DEPLOYMENTS else None

    # Check if target_name is already a valid allowlisted deployment
    if target_name in ALLOWED_DEPLOYMENTS:
        try:
            apps_v1.read_namespaced_deployment(name=target_name, namespace=namespace)
            return target_name
        except Exception:
            pass

    # If not a deployment, try resolving pod ownerReferences
    if core_v1:
        try:
            pod = core_v1.read_namespaced_pod(name=target_name, namespace=namespace)
            if pod.metadata.owner_references:
                for ref in pod.metadata.owner_references:
                    dep_name = None
                    if ref.kind == "ReplicaSet":
                        dep_name = ref.name.rsplit("-", 1)[0]
                    elif ref.kind == "Deployment":
                        dep_name = ref.name
                    if dep_name and dep_name in ALLOWED_DEPLOYMENTS:
                        apps_v1.read_namespaced_deployment(name=dep_name, namespace=namespace)
                        return dep_name
        except Exception:
            pass

    logger.warning(f"Rejected unknown or non-allowlisted target '{target_name}' in namespace '{namespace}'")
    return None


def _fetch_pod_logs(namespace: str, deployment_name: str) -> str:
    """Captures recent logs/stderr from the target deployment pods using CoreV1Api."""
    if not core_v1:
        return f"[LOGS] Simulated diagnostic trace for {namespace}/{deployment_name} (CoreV1Api unavailable)"

    try:
        pods = core_v1.list_namespaced_pod(namespace=namespace, label_selector=f"app={deployment_name}")
        if not pods.items:
            pods = core_v1.list_namespaced_pod(namespace=namespace)
            matched = [p for p in pods.items if deployment_name in p.metadata.name]
            if matched:
                pods.items = matched

        if pods.items:
            target_pod = pods.items[0].metadata.name
            try:
                raw_logs = core_v1.read_namespaced_pod_log(name=target_pod, namespace=namespace, tail_lines=50, previous=True)
            except Exception:
                raw_logs = core_v1.read_namespaced_pod_log(name=target_pod, namespace=namespace, tail_lines=50)
            return raw_logs
    except Exception as e:
        logger.warning(f"Could not retrieve pod logs for {deployment_name}: {e}")

    return "No logs available"


def _execute_k8s_restart(namespace: str, deployment_name: str) -> bool:
    """Executes a rolling restart of a deployment by patching its pod template annotations."""
    if not apps_v1:
        logger.info(f"[SIMULATION] Rolling restart triggered for {namespace}/{deployment_name}")
        return True

    try:
        now_str = datetime.utcnow().isoformat() + "Z"
        patch_body = {
            "spec": {
                "template": {
                    "metadata": {
                        "annotations": {
                            "kubectl.kubernetes.io/restartedAt": now_str
                        }
                    }
                }
            }
        }
        apps_v1.patch_namespaced_deployment(
            name=deployment_name, namespace=namespace, body=patch_body
        )
        logger.info(f"Successfully patched deployment {namespace}/{deployment_name} to trigger rolling restart.")
        return True
    except Exception as e:
        logger.error(f"Failed to patch deployment {deployment_name}: {e}")
        return False


def _parse_memory_mi(mem_str: str) -> int:
    """Converts Kubernetes memory quantity string (e.g. 256Mi, 1Gi) to MiB."""
    match = re.match(r"^(\d+)\s*([A-Za-z]+)?$", str(mem_str).strip())
    if not match:
        return 256
    val = int(match.group(1))
    unit = (match.group(2) or "Mi").lower()
    if unit.startswith("gi"):
        return val * 1024
    if unit.startswith("ki"):
        return max(1, val // 1024)
    return val


def _execute_oom_memory_patch(
    namespace: str, deployment_name: str, buffer_ratio: float = 0.25, detail: Optional[Dict[str, Any]] = None
) -> bool:
    """Dynamically reads the current memory limit and patches it with a +25% buffer up to MAX_MEMORY_LIMIT_MI.

    `detail` (optional) receives the facts of what was done, for the incident report.
    """
    detail = detail if detail is not None else {}
    if not apps_v1:
        logger.info(
            f"[SIMULATION] Dynamic memory limit buffer (+25%, ceiling {MAX_MEMORY_LIMIT_MI}Mi) "
            f"applied for {namespace}/{deployment_name}"
        )
        return True

    try:
        dep = apps_v1.read_namespaced_deployment(name=deployment_name, namespace=namespace)
        containers = dep.spec.template.spec.containers
        if not containers:
            detail["fallback"] = "restart"
            return _execute_k8s_restart(namespace, deployment_name)

        target_container = containers[0]
        current_mem = "256Mi"
        if target_container.resources and target_container.resources.limits:
            current_mem = target_container.resources.limits.get("memory", "256Mi")

        current_mi = _parse_memory_mi(current_mem)
        if current_mi >= MAX_MEMORY_LIMIT_MI:
            logger.warning(
                f"Memory limit ceiling ({MAX_MEMORY_LIMIT_MI}Mi) reached for {namespace}/{deployment_name}; "
                "refusing further memory expansion."
            )
            detail["refused"] = f"the memory limit ({current_mem}) is already at the safety ceiling of {MAX_MEMORY_LIMIT_MI}Mi"
            return False

        new_mi = min(int(current_mi * (1 + buffer_ratio)), MAX_MEMORY_LIMIT_MI)
        new_mem = f"{new_mi}Mi"

        now_str = datetime.utcnow().isoformat() + "Z"
        patch_body = {
            "spec": {
                "template": {
                    "metadata": {
                        "annotations": {
                            "kubectl.kubernetes.io/restartedAt": now_str,
                            "aegis.sre.io/auto-remediated": "OOMKill-Memory-Buffer"
                        }
                    },
                    "spec": {
                        "containers": [
                            {
                                "name": target_container.name,
                                "resources": {
                                    "limits": {"memory": new_mem}
                                }
                            }
                        ]
                    }
                }
            }
        }
        apps_v1.patch_namespaced_deployment(name=deployment_name, namespace=namespace, body=patch_body)
        logger.info(f"Dynamically upgraded memory limit for {namespace}/{deployment_name} from {current_mem} to {new_mem}")
        detail.update({"memory_before": str(current_mem), "memory_after": new_mem, "memory_ceiling_mi": MAX_MEMORY_LIMIT_MI})
        return True
    except Exception as e:
        logger.error(f"Failed to patch memory limit for {deployment_name}: {e}. Falling back to standard restart.")
        detail["fallback"] = "restart"
        return _execute_k8s_restart(namespace, deployment_name)


def _execute_cpu_scale_up(namespace: str, deployment_name: str, detail: Optional[Dict[str, Any]] = None) -> bool:
    """Scales up deployment replicas by +1 up to MAX_REPLICAS to mitigate high CPU load.

    `detail` (optional) receives the facts of what was done, for the incident report.
    """
    detail = detail if detail is not None else {}
    if not apps_v1:
        logger.info(f"[SIMULATION] Scaled deployment {namespace}/{deployment_name} replicas +1 (max {MAX_REPLICAS})")
        return True

    try:
        dep = apps_v1.read_namespaced_deployment(name=deployment_name, namespace=namespace)
        current_replicas = dep.spec.replicas or 1
        if current_replicas >= MAX_REPLICAS:
            logger.warning(
                f"Replica ceiling ({MAX_REPLICAS}) reached for {namespace}/{deployment_name}; "
                "refusing further scale-up."
            )
            detail["refused"] = f"the Deployment already runs {current_replicas} replicas, which is the safety cap"
            return False

        new_replicas = min(current_replicas + 1, MAX_REPLICAS)
        patch_body = {"spec": {"replicas": new_replicas}}
        apps_v1.patch_namespaced_deployment(name=deployment_name, namespace=namespace, body=patch_body)
        logger.info(f"Scaled deployment {namespace}/{deployment_name} from {current_replicas} to {new_replicas} replicas")
        detail.update({"replicas_before": current_replicas, "replicas_after": new_replicas, "replica_ceiling": MAX_REPLICAS})
        return True
    except Exception as e:
        logger.error(f"Failed to scale deployment {deployment_name}: {e}. Falling back to restart.")
        detail["fallback"] = "restart"
        return _execute_k8s_restart(namespace, deployment_name)


async def _verify_recovery(
    namespace: str, deployment_name: str, timeout_sec: int = 45, detail: Optional[Dict[str, Any]] = None
) -> bool:
    """Non-blocking asynchronous verification of deployment rollout completion and pod readiness."""
    detail = detail if detail is not None else {}
    start = time.time()
    if not apps_v1:
        await asyncio.sleep(2)
        return True

    while time.time() - start < timeout_sec:
        try:
            dep = await asyncio.to_thread(
                apps_v1.read_namespaced_deployment, name=deployment_name, namespace=namespace
            )
            generation = dep.metadata.generation or 0
            observed_gen = dep.status.observed_generation or 0
            desired = dep.spec.replicas if dep.spec.replicas is not None else 1
            updated = dep.status.updated_replicas or 0
            ready = dep.status.ready_replicas or 0
            unavailable = dep.status.unavailable_replicas or 0

            if all([
                desired > 0,
                observed_gen >= generation,
                updated == desired,
                ready == desired,
                unavailable == 0,
            ]):
                logger.info(
                    f"Deployment {deployment_name} rollout verified healthy: "
                    f"gen={observed_gen}/{generation}, ready={ready}/{desired}, updated={updated}/{desired}."
                )
                detail["ready"] = f"{ready}/{desired}"
                return True
        except Exception:
            pass
        await asyncio.sleep(2)

    logger.warning(f"Deployment {deployment_name} failed to complete rollout within {timeout_sec}s.")
    return False


@app.get("/healthz")
def health():
    return {"status": "HEALTHY", "controller": "AEGIS Autonomous Core"}


@app.get("/api/circuit-breaker")
def get_circuit_breaker_status(resource: str = "production-apps/aegis-core"):
    """Exposes real-time circuit breaker finite state machine data."""
    return circuit_breaker.get_status_payload(resource)


@app.post("/webhook/alert")
async def alertmanager_webhook(request: Request):
    """Webhook listener invoked by Prometheus Alertmanager."""
    if not WEBHOOK_SECRET:
        logger.error("Rejected webhook: WEBHOOK_SECRET environment variable is missing on controller")
        return Response(
            content=json.dumps({"error": "Unauthorized: Controller webhook authentication not configured"}),
            status_code=401,
            media_type="application/json",
        )

    auth_header = request.headers.get("Authorization", "")
    secret_header = request.headers.get("X-Webhook-Secret", "")
    expected_bearer = f"Bearer {WEBHOOK_SECRET}"

    is_valid = False
    if secret_header and hmac.compare_digest(secret_header, WEBHOOK_SECRET):
        is_valid = True
    elif auth_header:
        if hmac.compare_digest(auth_header, WEBHOOK_SECRET) or hmac.compare_digest(auth_header, expected_bearer):
            is_valid = True

    if not is_valid:
        logger.warning("Rejected unauthorized webhook request: missing or invalid secret")
        return Response(
            content=json.dumps({"error": "Unauthorized: Invalid or missing X-Webhook-Secret / Authorization"}),
            status_code=401,
            media_type="application/json",
        )

    alert_start_time = time.time()
    payload = await request.json()
    logger.info(f"Received Alertmanager payload with {len(payload.get('alerts', []))} alert(s)")

    remediation_results = []

    for alert in payload.get("alerts", []):
        alert_name = alert.get("labels", {}).get("alertname", "UnknownAlert")
        namespace = alert.get("labels", {}).get("namespace", "production-apps")
        raw_target = alert.get("labels", {}).get("deployment") or alert.get("labels", {}).get("pod") or ""
        severity = alert.get("labels", {}).get("severity", "critical")
        status_state = alert.get("status", "firing")

        if status_state != "firing":
            continue

        target_deployment = await asyncio.to_thread(_resolve_target_deployment, namespace, raw_target)
        if not target_deployment:
            logger.warning(f"Rejected alert {alert_name}: unknown target '{raw_target}' in namespace '{namespace}'")
            remediation_results.append({
                "resource": f"{namespace}/{raw_target}",
                "status": "REJECTED_UNKNOWN_TARGET",
                "reason": "Target deployment is unknown or not in allowlist",
            })
            continue

        logger.info(f"Processing alert: {alert_name} | Target: {namespace}/{target_deployment} | State: {status_state}")

        resource_id = f"{namespace}/{target_deployment}"
        can_proceed, reason = circuit_breaker.can_remediate(resource_id)

        if not can_proceed:
            logger.warning(f"Remediation halted by safety policy for {resource_id}: {reason}")
            remediation_results.append({
                "resource": resource_id,
                "status": "CIRCUIT_BREAKER_BLOCKED",
                "reason": reason,
            })
            continue

        circuit_breaker.begin(resource_id)
        try:
            breaker_approved_at = time.time() - alert_start_time

            # 1. Fetch real pod logs prior to executing remediation (non-blocking)
            pod_logs = await asyncio.to_thread(_fetch_pod_logs, namespace, target_deployment)

            # Facts for the incident report: what the alert said, and what the action really did
            action_detail: Dict[str, Any] = {
                "description": (alert.get("annotations") or {}).get("description"),
                "pod": (alert.get("labels") or {}).get("pod"),
            }

            # 2. Execute distinct, target-specific remediation action (non-blocking)
            action_name = "ROLLING_RESTART"
            if "OOM" in alert_name:
                action_name = "OOM_RESOURCE_BUFFER_RESTART"
                success = await asyncio.to_thread(
                    _execute_oom_memory_patch, namespace=namespace, deployment_name=target_deployment, detail=action_detail
                )
            elif "CPU" in alert_name:
                action_name = "SCALE_OR_DRAIN"
                success = await asyncio.to_thread(
                    _execute_cpu_scale_up, namespace=namespace, deployment_name=target_deployment, detail=action_detail
                )
            else:
                success = await asyncio.to_thread(
                    _execute_k8s_restart, namespace=namespace, deployment_name=target_deployment
                )

            action_done_at = time.time() - alert_start_time

            # Record every remediation attempt (both failed and succeeded)
            circuit_breaker.record_attempt(resource_id)

            # Track metric for Prometheus
            REMEDIATION_COUNTER.labels(
                action_type=action_name,
                status="success" if success else "failed",
                target_deployment=target_deployment
            ).inc()

            # 3. Health verification loop (Non-blocking async)
            is_healed = False
            mttr = 0.0
            if success:
                is_healed = await _verify_recovery(
                    namespace=namespace, deployment_name=target_deployment, detail=action_detail
                )
                mttr = time.time() - alert_start_time

            # Update circuit breaker state machine based on actual remediation & recovery outcome
            circuit_breaker.record_outcome(resource_id, succeeded=(success and is_healed))

            # 4. Generate AIOps incident diagnosis using real captured logs
            rca_report = aiops_engine.analyze_incident(
                alert_name=alert_name,
                resource_name=target_deployment,
                namespace=namespace,
                logs=pod_logs,
                metrics={"alert_severity": severity, "mttr": round(mttr, 2)},
                remediation_action=action_name,
                mttr_seconds=mttr,
                timeline={"breaker_approved": breaker_approved_at, "action_done": action_done_at},
                healed=is_healed,
                details=action_detail,
            )

            _save_incident_report(rca_report)
            remediation_results.append({
                "resource": resource_id,
                "action": action_name,
                "healed": is_healed,
                "mttr_sec": round(mttr, 2),
                "incident_id": rca_report.get("incident_id"),
            })
        finally:
            circuit_breaker.end(resource_id)

    return {"status": "PROCESSED", "remediations": remediation_results}


@app.get("/metrics")
def metrics():
    """Prometheus telemetry scrape endpoint."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/incidents")
def list_incidents():
    """Returns historical incident post-mortems and MTTR benchmarks."""
    for path in [REPORTS_FILE, FALLBACK_REPORTS_FILE]:
        if os.path.exists(path):
            try:
                with open(path, "r") as f:
                    return json.load(f)
            except Exception:
                pass
    return []


if __name__ == "__main__":
    import uvicorn
    # P3 Item 26 Fix: Pure uvicorn runner without reload
    uvicorn.run("remediation_bot:app", host="0.0.0.0", port=5000)
