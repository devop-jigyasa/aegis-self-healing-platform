# AEGIS Automated Cluster & Platform Provisioner
$ErrorActionPreference = "Stop"

# Stop the script with a clear message when a native command (docker, kind, kubectl) fails
function Assert-Ok($what) {
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Failed: $what. Setup stopped; fix the error above and run the script again." -ForegroundColor Red
        exit 1
    }
}

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  AEGIS // Autonomous SRE & AIOps Platform Setup" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Check Docker daemon
Write-Host "[1/6] Checking Docker daemon..." -ForegroundColor Yellow
docker info > $null 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Docker Desktop is not running. Please start Docker Desktop first!" -ForegroundColor Red
    exit 1
}
Write-Host "  Docker is healthy." -ForegroundColor Green

# 2. Resolve Kind binary
Write-Host "[2/6] Verifying Kind installation..." -ForegroundColor Yellow
$kindPath = "$PSScriptRoot\kind.exe"
if (Get-Command "kind" -ErrorAction SilentlyContinue) {
    $kindCmd = "kind"
} elseif (Test-Path $kindPath) {
    $kindCmd = $kindPath
} else {
    Write-Host "  Downloading standalone kind.exe binary..." -ForegroundColor Yellow
    curl.exe -L -o $kindPath "https://github.com/kubernetes-sigs/kind/releases/download/v0.22.0/kind-windows-amd64"
    $kindCmd = $kindPath
}
Write-Host "  Using Kind: $kindCmd" -ForegroundColor Green

# 3. Create or reuse Kind cluster
Write-Host "[3/6] Setting up lightweight Kind cluster (aegis-cluster)..." -ForegroundColor Yellow
$clusters = & $kindCmd get clusters 2>$null
if ($clusters -notcontains "aegis-cluster") {
    & $kindCmd create cluster --name aegis-cluster --config "$PSScriptRoot\kind-config.yaml"
    Assert-Ok "creating the Kind cluster"
} else {
    Write-Host "  Cluster 'aegis-cluster' already exists. Reusing existing cluster." -ForegroundColor Green
}

# 4. Build Docker images (Fast lightweight build using repo relative paths)
Write-Host "[4/6] Building AEGIS microservices..." -ForegroundColor Yellow
$repoRoot = (Get-Item $PSScriptRoot).Parent.FullName
docker build -t aegis-core:1.0.0 -t aegis-core:latest "$repoRoot\app"
Assert-Ok "building the aegis-core image"
docker build -t aegis-controller:1.0.0 -t aegis-controller:latest "$repoRoot\controller"
Assert-Ok "building the aegis-controller image"

# 5. Load images into Kind
Write-Host "[5/6] Loading images into Kind cluster..." -ForegroundColor Yellow
& $kindCmd load docker-image aegis-core:1.0.0 --name aegis-cluster
Assert-Ok "loading aegis-core into Kind"
& $kindCmd load docker-image aegis-controller:1.0.0 --name aegis-cluster
Assert-Ok "loading aegis-controller into Kind"

# 6. Apply manifests & monitoring stack
Write-Host "[6/6] Provisioning runtime secrets, Kubernetes manifests, RBAC & Monitoring Stack..." -ForegroundColor Yellow
kubectl apply -f "$repoRoot\k8s\base\namespace.yaml"
Assert-Ok "applying namespaces (is kubectl pointing at kind-aegis-cluster?)"

function New-RandomSecretHex {
    $bytes = New-Object byte[] 24
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return ([System.BitConverter]::ToString($bytes) -replace '-', '').ToLower()
}

$webhookSecret = if ($env:WEBHOOK_SECRET) { $env:WEBHOOK_SECRET } else { New-RandomSecretHex }
$chaosSecret = if ($env:CHAOS_SECRET) { $env:CHAOS_SECRET } else { New-RandomSecretHex }

kubectl create secret generic aegis-secrets `
    --namespace aegis-system `
    --from-literal="WEBHOOK_SECRET=$webhookSecret" `
    --from-literal="CHAOS_SECRET=$chaosSecret" `
    --dry-run=client -o yaml | kubectl apply -f -
Assert-Ok "creating the aegis-system secret"

kubectl create secret generic aegis-secrets `
    --namespace production-apps `
    --from-literal="CHAOS_SECRET=$chaosSecret" `
    --dry-run=client -o yaml | kubectl apply -f -
Assert-Ok "creating the production-apps secret"

kubectl apply -f "$repoRoot\k8s\base\rbac.yaml"
kubectl apply -f "$repoRoot\k8s\base\network-policy.yaml"
kubectl apply -f "$repoRoot\k8s\base\app-deployment.yaml"
kubectl apply -f "$repoRoot\k8s\base\app-service.yaml"
kubectl apply -f "$repoRoot\k8s\base\controller-deployment.yaml"
kubectl apply -f "$repoRoot\k8s\monitoring\monitoring-stack.yaml"
kubectl apply -f "$repoRoot\k8s\monitoring\alert-rules.yaml"
Assert-Ok "applying the Kubernetes manifests"

Write-Host "Waiting for deployments to roll out..." -ForegroundColor Yellow
kubectl rollout status deployment/aegis-core -n production-apps --timeout=90s
Assert-Ok "rolling out aegis-core"
kubectl rollout status deployment/aegis-controller -n aegis-system --timeout=90s
Assert-Ok "rolling out aegis-controller"

Write-Host ""
Write-Host "==========================================================" -ForegroundColor Green
Write-Host "  AEGIS Platform is ONLINE & RUNNING!" -ForegroundColor Green
Write-Host "  Mission Control UI: http://localhost:8080" -ForegroundColor Cyan
Write-Host "  Telemetry Metrics:  http://localhost:8080/metrics" -ForegroundColor Cyan
Write-Host "  Health Probe:       http://localhost:8080/healthz" -ForegroundColor Cyan
Write-Host "  Controller API:     http://localhost:5000/api/circuit-breaker" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Green
