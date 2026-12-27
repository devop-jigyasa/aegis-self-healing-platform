# AEGIS Cluster Teardown & Resource Cleanup
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  AEGIS // Local Resource Teardown" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

Write-Host "Deleting Kind cluster 'aegis-cluster'..." -ForegroundColor Yellow
# Use the kind on PATH, otherwise the kind.exe that setup-cluster.ps1 downloaded next to this script
$kindCmd = "kind"
if (-not (Get-Command "kind" -ErrorAction SilentlyContinue) -and (Test-Path "$PSScriptRoot\kind.exe")) {
    $kindCmd = "$PSScriptRoot\kind.exe"
}
& $kindCmd delete cluster --name aegis-cluster

Write-Host "Removing local build images..." -ForegroundColor Yellow
docker rmi aegis-core:1.0.0 aegis-core:latest aegis-controller:1.0.0 aegis-controller:latest -f > $null 2>&1

Write-Host "Cleanup completed successfully! All local resources freed." -ForegroundColor Green
