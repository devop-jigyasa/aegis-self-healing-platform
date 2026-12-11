# AEGIS Chaos Injection CLI
param (
    [Alias("Scenario", "S")]
    [string]$Type = "menu"
)

function Show-Menu {
    Clear-Host
    Write-Host "==========================================================" -ForegroundColor Red
    Write-Host "  AEGIS // Chaos Engineering & Failure Injection Suite" -ForegroundColor Red
    Write-Host "==========================================================" -ForegroundColor Red
    Write-Host "1. Trigger Memory Leak (OOMKill Pressure)" -ForegroundColor Yellow
    Write-Host "2. Trigger Instant Process Crash (CrashLoopBackOff)" -ForegroundColor Yellow
    Write-Host "3. Trigger CPU Stress Burn (15s Spike)" -ForegroundColor Yellow
    Write-Host "4. Inject Latency SLO Breach (2.5s Delay)" -ForegroundColor Yellow
    Write-Host "5. Inject Cascading HTTP 500 Errors" -ForegroundColor Yellow
    Write-Host "6. Reset All Chaos to Nominal Health" -ForegroundColor Green
    Write-Host "7. Exit"
    Write-Host "==========================================================" -ForegroundColor Red
    $choice = Read-Host "Select failure scenario (1-7)"
    return $choice
}

function Resolve-ChaosSecret {
    if ($env:CHAOS_SECRET) {
        return $env:CHAOS_SECRET
    }
    if (Get-Command "kubectl" -ErrorAction SilentlyContinue) {
        $b64 = kubectl get secret aegis-secrets -n production-apps -o jsonpath="{.data.CHAOS_SECRET}" 2>$null
        if ($LASTEXITCODE -eq 0 -and -not [string]::IsNullOrWhiteSpace($b64)) {
            return [System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String($b64.Trim()))
        }
    }
    return $null
}

function Execute-Chaos($endpoint) {
    $secret = Resolve-ChaosSecret
    if ([string]::IsNullOrWhiteSpace($secret)) {
        Write-Host "[ERROR] CHAOS_SECRET is not set and could not be read from Kubernetes secret 'aegis-secrets' in namespace 'production-apps'." -ForegroundColor Red
        Write-Host "        Set `$env:CHAOS_SECRET or ensure kubectl is configured against the cluster." -ForegroundColor Yellow
        exit 1
    }
    $url = "http://localhost:8080/chaos/$endpoint"
    Write-Host "Sending authenticated POST request to $url..." -ForegroundColor Cyan
    try {
        $headers = @{ "X-Chaos-Secret" = $secret }
        $response = Invoke-RestMethod -Uri $url -Method Post -Headers $headers
        Write-Host "Response received:" -ForegroundColor Green
        $response | ConvertTo-Json -Depth 3 | Write-Host
    } catch {
        Write-Host "Failed or process terminated as expected: $_" -ForegroundColor Yellow
    }
}

switch ($Type.ToLower()) {
    "oom"       { Execute-Chaos "oom?megabytes=120" }
    "crash"     { Execute-Chaos "crash" }
    "crashloop" { Execute-Chaos "crash" }
    "cpu"       { Execute-Chaos "cpu?duration_sec=15" }
    "latency"   { Execute-Chaos "latency?seconds=2.5" }
    "errors"    { Execute-Chaos "errors?enable=true" }
    "reset"     { Execute-Chaos "reset" }
    default {
        $userChoice = Show-Menu
        switch ($userChoice) {
            "1" { Execute-Chaos "oom?megabytes=120" }
            "2" { Execute-Chaos "crash" }
            "3" { Execute-Chaos "cpu?duration_sec=15" }
            "4" { Execute-Chaos "latency?seconds=2.5" }
            "5" { Execute-Chaos "errors?enable=true" }
            "6" { Execute-Chaos "reset" }
            "7" { exit 0 }
            default { Write-Host "Invalid option" }
        }
    }
}
