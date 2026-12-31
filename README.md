<div align="center">

# ⚡ AEGIS Self-Healing Platform
### **Autonomous Kubernetes SRE, Closed-Loop Incident Remediation & AIOps Telemetry Engine**

[![Live Cloud Demo](https://img.shields.io/badge/Live_Dashboard-Vercel-566D53?style=for-the-badge&logo=vercel&logoColor=white)](https://aegis-self-healing-platform-static.vercel.app/)
[![Backend API Status](https://img.shields.io/badge/API_Engine-Render-346170?style=for-the-badge&logo=render&logoColor=white)](https://aegis-self-healing-platform.onrender.com/healthz)
[![GitHub Repository](https://img.shields.io/badge/GitHub_Repo-aegis--self--healing--platform-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/devop-jigyasa/aegis-self-healing-platform)

<br/>

[![CI](https://github.com/devop-jigyasa/aegis-self-healing-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/devop-jigyasa/aegis-self-healing-platform/actions/workflows/ci.yml)
[![Kubernetes](https://img.shields.io/badge/Orchestration-Kubernetes_%26_Kind-326CE5?style=flat-square&logo=kubernetes&logoColor=white)](k8s/)
[![Autonomous SRE](https://img.shields.io/badge/Autonomous_SRE-Closed--Loop_Healing-844FBA?style=flat-square&logo=kubernetes&logoColor=white)](controller/)
[![Security Hardened](https://img.shields.io/badge/DevSecOps-Trivy_Scanned-FF6B6B?style=flat-square&logo=aqua&logoColor=white)](.github/workflows/ci.yml)
[![Cloud Parity](https://img.shields.io/badge/AWS_EKS-Terraform_Reference_Design-00D2B4?style=flat-square&logo=amazonaws&logoColor=white)](terraform/)
[![Observability](https://img.shields.io/badge/Observability-Prometheus_%26_Alertmanager-E6522C?style=flat-square&logo=prometheus&logoColor=white)](k8s/monitoring/)
[![License: MIT](https://img.shields.io/badge/License-MIT-F9C74F?style=flat-square)](LICENSE)

<br/>

**[🎥 Demo Video](https://youtu.be/vEY4h2ner58)** • 
**[🌐 Live Dashboard (app only)](https://aegis-self-healing-platform.onrender.com)** • 
**[🩺 Health Probe Endpoint](https://aegis-self-healing-platform.onrender.com/healthz)** • 
**[🏗️ Architecture Blueprint](#-system-architecture)** • 
**[⚡ Closed-Loop Remediation](#-autonomous-incident-remediation-engine)** • 
**[🛡️ DevSecOps Pipeline](#-devsecops-cicd-pipeline)** • 
**[🚀 Local Quickstart](#-quickstart-guide)**

<sub>The hosted dashboard runs only the app. Self-healing runs on a local Kind cluster: see the demo video and [Live Proof](#-live-proof-self-healing-on-a-kind-cluster).</sub>

---

</div>

## 📌 Executive Summary

**AEGIS** (*Autonomous Engineering for Guarded Infrastructure Self-Healing*) is a cloud-native **Site Reliability Engineering (SRE) & AIOps platform** architected to eliminate cascading container outages, automate root-cause remediation, and stream telemetry across Kubernetes clusters—at **$0.00 when run locally on Kind and free-tier hosting** *(applying the Terraform to AWS incurs charges)*.

In standard production environments, native container restarts are blind:
* A container crashing due to **Out-Of-Memory (OOMKill)**, thread locks, or unhandled exceptions is repeatedly restarted by `kubelet` without fixing the root cause, leading to destructive **`CrashLoopBackOff`** flapping and control-plane saturation.
* Human on-call triage results in a **commonly cited Mean Time to Recovery (MTTR) of 5 to 15+ minutes**, degrading customer SLAs and consuming critical engineering bandwidth.

**AEGIS resolves this through closed-loop autonomous SRE automation:**

* **Automated Closed-Loop Remediation:** Captures Prometheus alert webhooks, evaluates incident context against circuit breakers, executes targeted Kubernetes rolling rollouts or resource patches, and **verifies recovery by polling Deployment status** (measured results: see [Live Proof](#-live-proof-self-healing-on-a-kind-cluster)).
* **Sliding-Window Circuit Breaker Guardrails:** Algorithmic sliding-window lock preventing flapping remediation loops from destabilizing cluster control planes.
* **Local Zero-Cost Execution & AWS Reference Design:** Fully reproducible locally on **Docker Desktop & Kind** for `$0.00` (plus free-tier cloud demo hosting), with a **Terraform reference design for AWS (not applied or validated end-to-end)** covering VPC, EKS, and IRSA.
* **Shift-Left DevSecOps Pipeline:** Automated GitHub Actions workflow enforcing Python static analysis (`flake8`), **Aqua Security Trivy** CVE & secret gates (`exit-code: 1` for `HIGH`/`CRITICAL`), and multi-stage non-root container sandboxing (`UID 10001` / `10002`).
* **Deep Observability & AIOps Telemetry:** Native Prometheus RED metrics (Rate, Errors, Duration), custom alert rules, and signature-based **Root Cause Analysis (RCA)** post-mortem generation.

---

## ⚖️ Why This Platform Stands Out

| Operational Challenge | Traditional Tutorial Project | AEGIS Platform |
| :--- | :--- | :--- |
| **Incident Remediation** | Blind `kubelet` restarts causing `CrashLoopBackOff` | **Closed-loop remediation:** Intercepts Alertmanager webhooks, executes targeted patches, and **verifies recovery by polling Deployment status** |
| **Failure Safety** | Unchecked scripts causing infinite restart loops | **In-Memory Circuit Breaker:** Sliding 10-minute window with anti-flapping trip logic and cooldown enforcement |
| **Health Verification** | Assumes action succeeded without testing | **Deployment-status polling:** Continuously checks `observedGeneration`, `updatedReplicas`, `readyReplicas`, and `unavailableReplicas` until rollout completes |
| **Container Security** | Heavy root-user images with hundreds of CVEs | **Multi-stage Debian-slim build**, non-root user (`UID 10001` / `10002`), **Aqua Trivy dependency & secret scanning in CI** (source tree; built images are not scanned) |
| **Kubernetes RBAC** | Default unrestricted `cluster-admin` access | **Scoped `ClusterRole`** (`get`, `list`, `watch`, `patch` on `deployments`; `get`, `list`, `watch` on `pods`, `pods/log`, `events`) |
| **Observability** | Basic console print logs | **Prometheus metrics endpoints** (`/metrics`), 5 PromQL alerting rules, per-pod discovery, Alertmanager webhook routing |
| **AIOps Post-Mortems** | Manual post-incident documentation | **Automated RCA Engine:** Fetches container logs and applies signature-based RCA into formatted Markdown post-mortems |
| **Cloud Infrastructure** | Manual AWS Console creation (ClickOps) | **Terraform reference design** (VPC, EKS, IRSA scaffold) with Multi-AZ VPC, EKS Managed Node Groups, and IRSA role wiring |
| **Cloud Spend** | Generates costly AWS bills or stops working | **$0.00 when run locally on Kind and free-tier hosting** *(applying the Terraform to AWS incurs charges)* |

---

## 🎬 Live Proof: Self-Healing on a Kind Cluster

The full loop (alert → webhook → patch → verified recovery) runs on the local Kind cluster. The Vercel/Render demo has only the app and dashboard, with no Kubernetes or controller, so it cannot show healing. Setup steps are in [Quickstart, Option 2](#option-2-local-kubernetes-cluster-full-stack).

**🎥 Demo video:** [Watch the 2-minute self-healing demo (OOM and CrashLoopBackOff)](https://youtu.be/vEY4h2ner58)

| Scenario | Inject | What AEGIS did (from controller logs) | Detection (inject → alert) | Measured MTTR (average, range) |
| :--- | :---: | :--- | :---: | :---: |
| **OOMKilled** | `oom` | Memory limit `256Mi` → `320Mi`, rollout verified; duplicate alerts blocked (`REMEDIATION_IN_PROGRESS`, `COOLDOWN_ACTIVE`) | ~16 to 21s | 12.6s (12.4 to 12.8, 5 runs) |
| **CrashLoopBackOff** | `crashloop` | One rolling restart; duplicate alert blocked (`REMEDIATION_IN_PROGRESS`) | ~16 to 19s | 12.5s (12.5 to 12.7, 3 runs) |
| **CPU Saturation** | `cpu` | Replicas `2` → `3`, no restart | ~43 to 51s | 6.7s (6.5 to 7.0, 3 runs) |
| **Latency SLO Breach** | `latency` | One rolling restart; duplicate alert blocked (`REMEDIATION_IN_PROGRESS`) | ~68 to 104s | 12.6s (12.4 to 12.7, 3 runs) |
| **HTTP 500 Cascade** | `errors` | One rolling restart; duplicate alert blocked (`REMEDIATION_IN_PROGRESS`) | ~63 to 77s | 12.5s (12.4 to 12.7, 3 runs) |

> **How MTTR was measured:** 3 to 5 runs per scenario on a single-node Kind cluster. MTTR is the controller's own time from receiving the Alertmanager webhook to a verified healthy rollout (`/api/incidents`). It does **not** include the detection time in the fourth column, which is the delay between the injection and the alert reaching the controller (Prometheus scrape and rule timing); it ranged from about 16s (OOM, crash) to about 104s (latency). For CPU saturation, "recovered" means the extra replica is ready (scale-out capacity); the pod that is burning keeps burning until its 90-second burn ends.

**One real run (OOM, local Kind cluster):**

![Dashboard after the OOM injection: alert, remediation and MTTR in the incident stream](docs/images/live-proof-dashboard.png)

![AIOps report for the incident: what happened and what AEGIS did](docs/images/live-proof-report.png)

![Controller log: alert received, memory limit raised from 256Mi to 320Mi, duplicate alerts blocked, rollout verified](docs/images/live-proof-logs.png)

**Watch it live** in three terminals (Bash: `bash scripts/inject-chaos.sh errors`):
```powershell
kubectl get pods -n production-apps -w                    # 1. pods restarting
kubectl logs -n aegis-system deploy/aegis-controller -f   # 2. controller decisions
.\scripts\inject-chaos.ps1 -Scenario errors               # 3. inject the failure
```
Keep `http://localhost:8080` open. When the alert fires, the incident stream shows the real alert and remediation times, and **RUN AI DIAGNOSTICS** shows the incident ID, MTTR, what happened, what AEGIS did, the timeline and the log evidence of that incident. Each scenario gets its own report, built from the facts the controller recorded while acting.

**What to expect:**
* **OOM:** one injection allocates 240 MiB against the 256Mi limit. The `CrashLooping` rule excludes `OOMKilled` restarts, and an Alertmanager inhibit rule also suppresses it while `OOMKilled` fires, so the controller patches the memory limit (+25%). Reset the limit with `kubectl apply -f k8s/base/app-deployment.yaml`.
* **HTTP 500 and latency** are measured on `/api/work`, which the dashboard polls every 2 seconds, so keep the dashboard open (or run `while true; do curl -s localhost:8080/api/work >/dev/null; sleep 1; done`). The latency alert uses a 5-minute p95, so allow 2 to 3 minutes.
* **CPU:** replicas are never scaled back down automatically (`kubectl scale deployment aegis-core -n production-apps --replicas=2` to restore).
* **Chaos state lives in a single pod.** Requests are load-balanced across replicas, so the dashboard may show different pods' state from one refresh to the next.
* **The breaker allows 3 remediations per 10 minutes per Deployment.** Space repeated tests apart, or it trips by design.

**Bug found while testing:** the first HTTP 500 run restarted the Deployment three times in 20 seconds, because Alertmanager re-sent the same alert every ~10 seconds while the breaker was `HALF_OPEN`, and each copy counted as a new canary. The [In-Flight Guard and single-canary rule](#sliding-window-circuit-breaker-engine) fixed it: after the fix there is one restart and an MTTR of about 12.5s (all HTTP 500 runs in the table above are after the fix).

---

## 🏗️ System Architecture

<p align="center">
  <img src="docs/images/architecture.svg" alt="AEGIS Autonomous SRE System Architecture Blueprint" width="100%"/>
</p>

<details>
<summary><b>🔍 Click to inspect interactive Mermaid Architecture Source Code</b></summary>

```mermaid
flowchart TD
    subgraph Traffic ["🌐 1. Edge & Client Traffic Layer"]
        User(["Client Traffic / Chaos Signals"]) --> NodePort["Service NodePort Gateway (Port 30080 -> 8000)"]
    end

    subgraph Workloads ["☸️ 2. Workload Plane (Namespace: production-apps)"]
        NodePort --> AppSvc["ClusterIP: aegis-core-service"]
        AppSvc --> Pod1["aegis-core Pod 1 (UID: 10001)"]
        AppSvc --> Pod2["aegis-core Pod 2 (UID: 10001)"]
    end

    subgraph Observability ["📊 3. Telemetry & Alerting (Namespace: aegis-system)"]
        Prometheus["Prometheus Server (10s Scrape)"] -.->|Scrapes /metrics| Pod1
        Prometheus -.->|Scrapes /metrics| Pod2
        Prometheus --> AlertRules["PromQL Alert Evaluator"]
        AlertRules --> Alertmanager["Alertmanager Routing Engine"]
    end

    subgraph SRE_Core ["⚡ 4. AEGIS Autonomous SRE Core (Namespace: aegis-system)"]
        Alertmanager ==>|JSON Alert Webhook| Webhook["Webhook Receiver (/webhook/alert)"]
        Webhook --> CircuitBreaker{"Circuit Breaker (Max 3 / 10m)"}
        CircuitBreaker -->|State: CLOSED (Safe)| K8sPatcher["Kubernetes API Patcher"]
        K8sPatcher ==>|Rollout Restart / Memory Ceiling Patch| Workloads
        HealthPoller["Deployment Status Poller"] -.->|Poll Deployment status| Workloads
        HealthPoller -->|Rollout Confirmed| RCA["AIOps Post-Mortem Generator"]
    end

    subgraph MissionControl ["🖥️ 5. Mission Control UI & Telemetry Radar"]
        Cockpit["Chaos Injection Cockpit"] ==>|Simulate Failure| Pod1
        Cockpit ==>|Simulate Failure| Pod2
        RCA --> AuditStream["Real-Time Incident Audit Stream & MTTR Benchmark"]
    end

    classDef primary fill:#1e293b,stroke:#00f2fe,stroke-width:2px,color:#fff;
    classDef secondary fill:#064e3b,stroke:#10b981,stroke-width:2px,color:#fff;
    classDef alert fill:#450a0a,stroke:#ef4444,stroke-width:2px,color:#fff;
    classDef accent fill:#2e1065,stroke:#8b5cf6,stroke-width:2px,color:#fff;

    class NodePort,AppSvc,Pod1,Pod2 primary;
    class K8sPatcher,HealthPoller,CircuitBreaker secondary;
    class AlertRules,Alertmanager,Webhook alert;
    class Cockpit,AuditStream,RCA accent;
```
</details>

---

## 📂 Repository Layout

```text
aegis-self-healing-platform/
├── .github/
│   ├── workflows/
│   │   └── ci.yml                 # DevSecOps CI/CD Pipeline (Quality, Security, Manifests, Builds)
│   ├── ISSUE_TEMPLATE/
│   │   └── bug_report.md          # Bug report template
│   └── pull_request_template.md   # Pull request checklist
├── app/                           # Cloud-Native Microservice & Chaos Simulator
│   ├── static/                    # Mission Control UI (Cockpit, Radar, Timeline)
│   │   ├── index.html             # Real-time SRE telemetry dashboard
│   │   ├── style.css              # Glassmorphism dark theme & responsive layout
│   │   └── app.js                 # Event stream polling & chaos triggers
│   ├── main.py                    # FastAPI service exposing /healthz, /ready, /metrics, /chaos/*
│   ├── Dockerfile                 # Hardened multi-stage build (aegisuser: UID 10001)
│   └── requirements.txt           # Production dependencies (FastAPI, Prometheus Client, psutil)
├── controller/                    # Autonomous SRE & AIOps Healing Engine
│   ├── remediation_bot.py         # Alertmanager webhook listener & K8s rollout patcher
│   ├── circuit_breaker.py         # Sliding-window anti-flapping guardrail state machine
│   ├── aiops_engine.py            # Log-signature correlation & RCA post-mortem generator
│   ├── Dockerfile                 # Sandboxed controller container (UID 10002)
│   └── requirements.txt           # Kubernetes Python SDK & telemetry tools
├── docs/
│   └── images/
│       ├── architecture.svg       # Vector System Architecture Blueprint
│       ├── pipeline.svg           # DevSecOps CI/CD Pipeline Vector Diagram
│       └── circuit-breaker.svg    # SRE Circuit Breaker Finite State Machine
├── k8s/                           # Production Kubernetes Manifests
│   ├── base/
│   │   ├── kustomization.yaml     # Kustomize manifest declaration
│   │   ├── namespace.yaml         # Isolated namespaces (production-apps, aegis-system)
│   │   ├── rbac.yaml              # Scoped ClusterRole & IRSA-annotated ServiceAccount
│   │   ├── network-policy.yaml    # NetworkPolicy ingress/egress security boundaries
│   │   ├── app-deployment.yaml    # RollingUpdate deployment with probes & non-root context
│   │   ├── app-service.yaml       # NodePort & ClusterIP ingress service abstraction
│   │   └── controller-deployment.yaml # Autonomous SRE daemon deployment
│   └── monitoring/
│       ├── monitoring-stack.yaml  # Standalone Prometheus, Alertmanager & kube-state-metrics
│       └── alert-rules.yaml       # 5 Production PromQL alerting rules (CrashLoop, OOM, CPU, Errors, Latency)
├── tests/                         # Automated Unit & Integration Test Suite (30 tests)
│   ├── test_aiops.py              # AIOps RCA engine: per-scenario reports, recorded facts, no false claims
│   ├── test_app_endpoints.py      # FastAPI health, metrics, chaos auth & proxy tests
│   ├── test_circuit_breaker.py    # Circuit breaker state transitions & HALF_OPEN canary tests
│   ├── test_controller_webhook.py # Webhook shared-secret auth (constant-time compare) & unknown target rejection tests
│   └── test_e2e_remediation.py    # Alert → remediation flow tests (mocked Kubernetes client)
├── terraform/                     # AWS reference-design IaC (not applied end-to-end)
│   ├── main.tf                    # AWS & TLS Provider configurations
│   ├── vpc.tf                     # Multi-AZ VPC with Public/Private Subnets & NAT Gateway
│   ├── eks.tf                     # Amazon EKS Cluster with Managed Node Groups & IRSA Role
│   ├── outputs.tf                 # VPC, EKS, and Controller IRSA role ARNs
│   └── variables.tf               # Parameterized cluster configurations
├── scripts/                       # Automation & Chaos Tooling (PowerShell & Bash)
│   ├── setup-cluster.ps1 / .sh    # Kind cluster bootstrap & deployment scripts
│   ├── inject-chaos.ps1 / .sh     # Automated chaos injection test runners
│   ├── cleanup.ps1 / .sh          # Safe zero-trace resource tear-down scripts
│   └── kind-config.yaml           # Kind cluster spec with port-mappings (30080 -> 8080)
├── Makefile                       # Unified developer tasks (setup, test, lint, chaos)
├── render.yaml                    # Render backend service (chaos enabled, key-protected)
├── vercel.json                    # Vercel static-dashboard rewrite rules
├── requirements.txt               # Combined app + controller dependencies (CI)
├── .flake8                        # Lint configuration
├── reports/                       # Placeholder folder (real controller reports are written to /data in the pod)
├── .gitignore                     # Git tracking exclusions
├── LICENSE                        # MIT License
└── README.md                      # Platform documentation & operations manual
```

---

## 🛡️ DevSecOps CI/CD Pipeline

The `.github/workflows/ci.yml` pipeline triggers automatically on every push or pull request to `main`, enforcing automated quality, testing, security, and packaging gates:

<p align="center">
  <img src="docs/images/pipeline.svg" alt="AEGIS DevSecOps CI/CD Automated Pipeline Architecture" width="100%"/>
</p>

### DevSecOps Pipeline Stage Matrix

| Stage | Tooling | Scope | Security & Quality Gate |
| :---: | :---: | :---: | :--- |
| **1. Code Quality & Tests** | `flake8` & `pytest` | Python services & test suite | Enforces `flake8` syntax/style checks (`max-line-length 135`, extending ignore `E501,E203,W503`) and 30 `pytest` unit/integration tests |
| **2. Security Gate** | `Aqua Security Trivy` | Source code & dependencies | Scans the filesystem for CVEs & secrets (`exit-code: 1` on `CRITICAL`/`HIGH`). A second, report-only step (`exit-code: 0`) prints IaC/Kubernetes misconfigurations; the one known CRITICAL (AWS-0104, node egress to the NAT gateway) is intentional and annotated in `terraform/eks.tf`. Stages 1 and 3 run in one CI job, so CI has 3 jobs (quality + validation, security scan, image builds) |
| **3. Manifest Validation** | `kubectl kustomize`, `PyYAML` & `terraform validate` | Kubernetes manifests (`k8s/`) & Terraform (`terraform/`) | `kustomize` build, YAML parse and `terraform validate` (`init -backend=false`) |
| **4. Container Hardening** | `Docker Buildx` | Multi-stage image builds | Minimal attack surface, non-root execution (`UID 10001 / 10002`) |

---

## ☸️ Production Kubernetes & SRE Engineering

The platform's Kubernetes architecture follows strict production reliability and security standards:

* **Zero-Downtime Rolling Updates:**
  ```yaml
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  ```
* **Process Isolation & Non-Root Sandboxing:**
  ```yaml
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    allowPrivilegeEscalation: false
  ```
* **Intelligent Probe Separation:**
  * **Liveness Probe (`/healthz`):** Verifies process responsiveness. Kubelet restarts the container if unresponsive.
  * **Readiness Probe (`/ready`):** Verifies runtime health and capacity. Immediately sheds traffic on degradation without pod termination.
* **Scoped ClusterRole RBAC:**
  The autonomous controller runs under a dedicated `ServiceAccount` (`aegis-controller-sa`) bound to a cluster-wide `ClusterRole` (`aegis-remediation-role`) granted `get`, `list`, `watch`, and `patch` on `deployments` (`apps`), and `get`, `list`, and `watch` on `pods`, `pods/log`, and `events`.

---

## ⚡ Autonomous Incident Remediation Engine

Every failure archetype in AEGIS is monitored via PromQL, dispatched to the controller, verified via Deployment rollout status polling, and timed for MTTR reporting:

### Incident Remediation Matrix

| Failure Scenario | Prometheus Telemetry Signal | Autonomous Remediation Action |
| :--- | :--- | :--- |
| **CrashLoopBackOff** | `increase(restarts_total[5m]) >= 1` (excluding pods whose last termination reason is `OOMKilled`) | Injects `restartedAt` annotation, triggers rolling restart |
| **OOMKilled** | `status_last_terminated_reason == "OOMKilled"` | Patches deployment memory limit (+25% buffer, up to `MAX_MEMORY_LIMIT_MI` default `1024Mi`) |
| **CPU Saturation** | `process_cpu_usage_percent > 75%` | Scales replicas by `+1` (up to `MAX_REPLICAS`, default `5`) |
| **HTTP 500 Cascade** | `rate(status="500") / rate(total) > 0.05` | Triggers rolling restart of the target Deployment |
| **Latency SLO Breach** | `histogram_quantile(0.95, duration) > 1.5s` | Triggers rolling restart of the target Deployment |

Restart-based actions do not isolate traffic or undo the rollout. Measured MTTR per scenario is in [Live Proof](#-live-proof-self-healing-on-a-kind-cluster).

**Controller guardrails (environment variables):** `ALLOWED_DEPLOYMENTS` (default `aegis-core`; alerts for any other Deployment are rejected), `MAX_MEMORY_LIMIT_MI` (default `1024`), `MAX_REPLICAS` (default `5`).

### Sliding-Window Circuit Breaker Engine

Autonomous remediation requires safeguards against cascading failure loops. If an application contains an unrecoverable bug, continuous remediation attempts will saturate the cluster control plane:

<p align="center">
  <img src="docs/images/circuit-breaker.svg" alt="SRE Circuit Breaker Finite State Machine" width="100%"/>
</p>

<details>
<summary><b>🔍 Click to inspect interactive Mermaid State Machine Source Code</b></summary>

```mermaid
stateDiagram-v2
    direction LR

    [*] --> CLOSED : System Initialized

    state CLOSED {
        [*] --> Monitoring
        Monitoring --> AlertIntercepted : Alertmanager Webhook
        AlertIntercepted --> CheckGuardrail : Evaluate Window & Cooldown
        CheckGuardrail --> ExecuteRemediation : Permitted (SAFE)
        ExecuteRemediation --> VerifyRollout : Poll Deployment Status
        VerifyRollout --> Monitoring : Record Attempt & Outcome
    }

    CLOSED --> OPEN : Attempt Recorded (Cooldown) or >= 3 Attempts / 600s

    state OPEN {
        [*] --> HaltActions
        HaltActions --> CooldownOrTripped : Reject Remediations Until Cooldown Expires
    }

    OPEN --> HALF_OPEN : Cooldown Elapsed (>= 25s) & Window Not Exhausted

    state HALF_OPEN {
        [*] --> CanaryProbe
        CanaryProbe --> VerifyCanary : Single Canary Remediation Attempt
    }

    HALF_OPEN --> CLOSED : Canary Succeeded (Reset Window)
    HALF_OPEN --> OPEN : Canary Failed (Re-open Guardrail)
```
</details>

* **Sliding Window:** Tracks remediation attempts (both successes and failures) within a `600`-second (10-minute) sliding window per deployment resource (default, configurable via `CIRCUIT_BREAKER_WINDOW_SECONDS`).
* **Cooldown Safety Lock:** Enforces a `25`-second cooldown between successive actions to prevent race conditions (default, configurable via `CIRCUIT_BREAKER_COOLDOWN_SECONDS`).
* **Trip Limit:** Halts execution if `>= 3` actions occur within the window (default, configurable via `CIRCUIT_BREAKER_MAX_ATTEMPTS`).
* **In-Flight Guard:** Alertmanager re-sends a firing alert about every 10 seconds, and a remediation holds its HTTP response until recovery is verified. While a remediation for a Deployment is running, repeat alerts are rejected with `REMEDIATION_IN_PROGRESS` instead of triggering another restart.
* **Single Canary in `HALF_OPEN`:** Once the cooldown has passed, only one canary remediation is allowed; the other alerts wait for its outcome.
* **Cooldown After a Canary:** Even when a successful canary closes the circuit, the cooldown still applies, so a second alert for the same resource cannot trigger an extra restart right away.


---

## ☁️ Infrastructure as Code (Terraform Reference Design)

The IRSA ServiceAccount annotation in `k8s/base/rbac.yaml` contains an `ACCOUNT_ID` placeholder; it is only meaningful on EKS and is harmless on Kind.

`terraform validate` is free and runs offline; `terraform plan` requires AWS credentials (and `terraform apply` incurs AWS charges):

```bash
# 1. Navigate to the Terraform configuration
cd terraform

# 2. Initialize AWS providers and modules (use -backend=false for local offline validation)
terraform init -backend=false

# 3. Validate syntax and resource graph
terraform validate

# 4. Preview execution plan for VPC, EKS, and IAM roles (optionally allowlist your public IP)
terraform plan -var='cluster_endpoint_public_access_cidrs=["203.0.113.10/32"]'
```

> **Architecture & Cost Trade-Offs:** Deploys a Multi-AZ VPC (2 Public, 2 Private Subnets across Multi-AZ), an Amazon EKS v1.32 cluster with Managed Node Groups (via Launch Template + dedicated node security group), S3 + DynamoDB remote state locking (bucket and lock table are supplied at `terraform init -backend-config=...` time; none is hard-coded), IAM Roles for Service Accounts (IRSA) wired to `aegis-controller-sa`, VPC Flow Logs to CloudWatch, and an IMDSv2-enforced node launch template. For cost optimization, the VPC provisions a **single NAT Gateway** rather than per-AZ NAT Gateways (trading single-AZ egress redundancy for lower hourly NAT costs). Public EKS API access is disabled by default (`cluster_endpoint_public_access_cidrs = []`) until explicitly allowlisted with public routable CIDRs.

---

## 🚀 Quickstart Guide

### Option 1: Live Cloud Demo (Instant Edge Access)

Access the live production deployment running on free-tier hosting (the first request may be slow while the API cold-starts):

* **Mission Control UI (Vercel Global Edge):** [https://aegis-self-healing-platform-static.vercel.app](https://aegis-self-healing-platform-static.vercel.app/)
* **Backend API Engine (Render free tier):** [https://aegis-self-healing-platform.onrender.com](https://aegis-self-healing-platform.onrender.com)
* **Liveness Probe Endpoint:** [`/healthz`](https://aegis-self-healing-platform.onrender.com/healthz)
* **Readiness Probe Endpoint:** [`/ready`](https://aegis-self-healing-platform.onrender.com/ready)
* **Prometheus Telemetry Scrape:** [`/metrics`](https://aegis-self-healing-platform.onrender.com/metrics)

> **Note:** Chaos injection is enabled on the live demo (`CHAOS_ENABLED=true`) and protected by a `CHAOS_SECRET`. The dashboard shows **Unlock Controls**, and the demo key is shared on request. Render runs only the app (no Kubernetes or controller), so self-healing is shown on the local Kind cluster; see [Live Proof](#-live-proof-self-healing-on-a-kind-cluster). Press **Clean / Reset All** after every test.

---

### Option 2: Local Kubernetes Cluster (Full Stack)

#### Prerequisites
* [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed & running
* `kubectl` CLI installed
* `kind` CLI installed (automatically downloaded on Windows if missing)
* `make` (optional, for Makefile shortcuts)
* Bash (Linux/macOS) or PowerShell 5.1+ / 7+ (Windows)

#### 1. Clone & Bootstrap Cluster
```bash
git clone https://github.com/devop-jigyasa/aegis-self-healing-platform.git
cd aegis-self-healing-platform

# Windows (PowerShell):
.\scripts\setup-cluster.ps1

# Linux / macOS (Bash or Make):
bash scripts/setup-cluster.sh
# or: make setup
```

#### 2. Access Local Endpoints
| Component / Endpoint | URL / Access Path | Operational Function |
| :--- | :--- | :--- |
| **Mission Control Dashboard** | `http://localhost:8080` | Real-time SRE telemetry dashboard & radar |
| **Chaos Injection Cockpit** | `http://localhost:8080` | Interactive incident simulation controls (requires `X-Chaos-Secret` key when `CHAOS_SECRET` is set) |
| **Liveness Probe** | `http://localhost:8080/healthz` | Kubernetes process responsiveness probe |
| **Readiness Probe** | `http://localhost:8080/ready` | Dependency health & capacity verification |
| **Prometheus Telemetry** | `http://localhost:8080/metrics` | Real-time RED metrics scrape endpoint |

#### 3. Inject Chaos & Observe Self-Healing
Both PowerShell and Bash scripts accept either `crash` or `crashloop` for the CrashLoopBackOff scenario:
```bash
# Windows (PowerShell):
.\scripts\inject-chaos.ps1 -Scenario oom
.\scripts\inject-chaos.ps1 -Scenario crashloop

# Linux / macOS (Bash or Make):
bash scripts/inject-chaos.sh oom
bash scripts/inject-chaos.sh crash
# or: make chaos-oom / make chaos-crash

# Other scenarios: cpu, latency, errors, reset
bash scripts/inject-chaos.sh reset
```

**Browser cockpit key:** when the dashboard shows "Chaos Auth Required", paste the key from the cluster Secret:
```bash
# Linux / macOS
kubectl get secret aegis-secrets -n production-apps -o jsonpath='{.data.CHAOS_SECRET}' | base64 -d
```
```powershell
# Windows (PowerShell)
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl get secret aegis-secrets -n production-apps -o jsonpath='{.data.CHAOS_SECRET}')))
```

Expected results and tips for each scenario: [Live Proof](#-live-proof-self-healing-on-a-kind-cluster).

#### 4. Clean Teardown
```bash
# Windows (PowerShell):
.\scripts\cleanup.ps1

# Linux / macOS (Bash or Make):
bash scripts/cleanup.sh
# or: make clean
```

---

## 📊 Observability & SRE Metrics

The platform integrates native Prometheus instrumentation:

* **`aegis_http_requests_total`:** Counter partitioned by HTTP method, handler path, and status code.
* **`aegis_http_request_duration_seconds`:** Latency histogram with configured buckets (`0.05s` to `10.0s`); compute quantiles (such as p50, p90, p95, p99) using `histogram_quantile(...)`.
* **`aegis_process_memory_usage_mb`:** Real-time RSS memory tracking gauge.
* **`aegis_process_cpu_usage_percent`:** Real-time compute utilization gauge.
* **`aegis_remediation_actions_total`:** Counter exposed by the **controller** (`aegis-controller:5000/metrics`) tracking autonomous interventions by `action_type`, `status`, and `target_deployment`.

---

## 🔐 Secrets & Authentication

No plaintext secrets are stored in git. During cluster bootstrap, `setup-cluster.sh` and `setup-cluster.ps1` generate random 48-character hex tokens (or read `WEBHOOK_SECRET` and `CHAOS_SECRET` from your environment) and provision the Kubernetes Secret `aegis-secrets` in both `aegis-system` and `production-apps`:

```bash
# Optional: supply custom tokens before running setup-cluster
export WEBHOOK_SECRET="$(openssl rand -hex 24)"
export CHAOS_SECRET="$(openssl rand -hex 24)"
```

* **`WEBHOOK_SECRET`:** Mounted into Alertmanager at `/etc/alertmanager/secrets/webhook-secret` (via `credentials_file`) and injected into `aegis-controller`. The controller fails closed (`401`) if missing or mismatched using `hmac.compare_digest`.
* Both Secrets are **required**: if `aegis-secrets` is missing, the pods stay in `CreateContainerConfigError` instead of silently running unauthenticated. `setup-cluster.sh/.ps1` create it before the Deployments.
* **`CHAOS_SECRET`:** Injected into `aegis-core` to guard `/chaos/*` endpoints. `inject-chaos.sh` and `inject-chaos.ps1` read it from `$CHAOS_SECRET` or `kubectl get secret aegis-secrets -n production-apps` (with no hardcoded fallback). In the browser dashboard, when `chaos_auth_required` is `true`, chaos controls are locked until the user supplies the key.

---

## 🧪 Testing & Validation Commands

```bash
# Run automated test suite (30 unit & integration tests)
pytest tests/ -v

# Run Flake8 static analysis & style verification
flake8 app/ controller/ tests/ --count --max-line-length=135 --extend-ignore=E501,E203,W503 --statistics

# Run Trivy security scan locally (fails on HIGH/CRITICAL)
trivy fs --severity CRITICAL,HIGH --exit-code 1 .

# Report IaC / Kubernetes misconfigurations (informational)
trivy fs --scanners misconfig --severity CRITICAL,HIGH .

# Validate Terraform (no AWS credentials needed)
terraform -chdir=terraform init -backend=false && terraform -chdir=terraform validate

# Validate Kubernetes manifests (via Kustomize)
kubectl kustomize k8s/base/ > /dev/null

# Inspect circuit-breaker status (proxied through aegis-core)
curl http://localhost:8080/api/circuit-breaker

# Query the controller directly (requires port-forward)
kubectl port-forward -n aegis-system svc/aegis-controller 5000:5000
curl http://localhost:5000/api/circuit-breaker
```

---

## ⚠️ Known Limitations

* **In-Memory Circuit Breaker State:** Circuit breaker history and state (`CLOSED`, `OPEN`, `HALF_OPEN`) live in controller process memory and are not persisted across restarts or shared across replicas.
* **Rule-Based RCA:** Root-cause analysis uses alert names and log keyword signatures. It is not a machine-learning model.
* **Log sample comes from one pod:** The report's log evidence is read from the first pod the controller finds. Chaos and failures live in a single pod, so for HTTP 500 the sample can come from a healthy pod; the report then says so instead of inventing errors. A crashed pod is replaced by the rolling restart, so its previous-container logs and exit code can only be read before the restart.
* **Config Drift:** The controller patches the live Deployment (for example the memory limit goes from `256Mi` to `320Mi`), so the live cluster can differ from `k8s/base/app-deployment.yaml`. Re-apply the manifest to reset it.
* **Incident Storage:** `/data/incidents.json` lives on an `emptyDir` volume. It survives a container restart but not a pod deletion.
* **Single Controller Replica:** Only a single `aegis-controller` replica is supported due to in-memory breaker state and local `/data/incidents.json` file storage.
* **Scoped Unit Test Coverage:** Automated tests cover the core modules (`circuit_breaker`, `aiops_engine`, `app/main.py` endpoints, and `remediation_bot` webhook auth/allowlist) using mocked/offline Kubernetes clients, including a mocked alert-to-remediation flow (`test_e2e_remediation.py`); there is no test against a live cluster.
* **Terraform Reference Design:** The AWS VPC/EKS/IRSA configuration is checked with `terraform validate` in CI, but has not been applied or validated end-to-end against live AWS.
* **Free-Tier Hosting Cold Starts:** The public Vercel/Render demo may experience cold-start latency after periods of inactivity.
---

## 👤 Author & Engineering Profile

**Jigyasa**  
*Cloud & DevSecOps Platform Engineer*

* **GitHub:** [@devop-jigyasa](https://github.com/devop-jigyasa)
* **Project Repository:** [aegis-self-healing-platform](https://github.com/devop-jigyasa/aegis-self-healing-platform)
* **Live Edge UI:** [aegis-self-healing-platform-static.vercel.app](https://aegis-self-healing-platform-static.vercel.app/)
* **Backend API Engine:** [aegis-self-healing-platform.onrender.com](https://aegis-self-healing-platform.onrender.com)

---

## 📄 License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for complete details.
