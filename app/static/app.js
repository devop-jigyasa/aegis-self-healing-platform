// AEGIS Mission Control Client-Side Logic

// Dynamically resolve API Base (supports both unified Render hosting and decoupled Vercel Edge frontend)
const API_BASE = window.location.hostname.includes("vercel.app")
    ? "https://aegis-self-healing-platform.onrender.com"
    : "";

let activeIncidentsCount = 0;
let lastKnownMem = 0;
let startTime = Date.now();
let chaosEnabled = true;
let chaosAuthRequired = false;
let lastChaosInjectedAt = null;
let hasLiveControllerMttr = false;

function setChaosButtonsDisabled(disabled) {
    document.querySelectorAll('.chaos-btn').forEach(btn => {
        btn.disabled = disabled;
        btn.style.opacity = disabled ? '0.45' : '';
        btn.style.cursor = disabled ? 'not-allowed' : '';
    });
}

function promptChaosKey() {
    const key = window.prompt('Enter X-Chaos-Secret to unlock chaos controls:');
    if (key && key.trim()) {
        sessionStorage.setItem('aegis_chaos_secret', key.trim());
        updateChaosControlsUI();
    }
}

function clearChaosKey() {
    sessionStorage.removeItem('aegis_chaos_secret');
    updateChaosControlsUI();
}

function updateChaosControlsUI() {
    const chaosPanel = document.querySelector('.chaos-cockpit');
    if (!chaosPanel) return;

    const existingDisabled = document.getElementById('chaos-disabled-notice');
    const existingAuth = document.getElementById('chaos-auth-notice');

    if (!chaosEnabled) {
        if (existingAuth) existingAuth.remove();
        if (!existingDisabled) {
            const notice = document.createElement('div');
            notice.id = 'chaos-disabled-notice';
            notice.style.cssText = 'background: rgba(255, 170, 0, 0.15); border: 1px solid #ffaa00; color: #ffaa00; padding: 8px 12px; border-radius: 4px; font-size: 0.8rem; margin-bottom: 12px;';
            notice.innerText = 'Notice: Chaos simulation is disabled in this environment (CHAOS_ENABLED=false).';
            chaosPanel.prepend(notice);
        }
        setChaosButtonsDisabled(true);
        return;
    }

    if (existingDisabled) existingDisabled.remove();

    if (chaosAuthRequired) {
        const hasKey = Boolean(sessionStorage.getItem('aegis_chaos_secret'));
        let authBar = existingAuth;
        if (!authBar) {
            authBar = document.createElement('div');
            authBar.id = 'chaos-auth-notice';
            authBar.style.cssText = 'display: flex; justify-content: space-between; align-items: center; gap: 8px; background: rgba(0, 242, 254, 0.08); border: 1px solid rgba(0, 242, 254, 0.35); color: var(--text-primary); padding: 8px 12px; border-radius: 4px; font-size: 0.8rem; margin-bottom: 12px;';
            chaosPanel.prepend(authBar);
        }
        if (hasKey) {
            authBar.innerHTML = '<span>🔑 Chaos Auth Active (<code>X-Chaos-Secret</code> loaded)</span><button type="button" class="action-btn" onclick="clearChaosKey()">Lock</button>';
            setChaosButtonsDisabled(false);
        } else {
            authBar.innerHTML = '<span>🔒 Chaos Auth Required (<code>X-Chaos-Secret</code>)</span><button type="button" class="action-btn" onclick="promptChaosKey()">Unlock Controls</button>';
            setChaosButtonsDisabled(true);
        }
    } else {
        if (existingAuth) existingAuth.remove();
        setChaosButtonsDisabled(false);
    }
}

// --- XSS Sanitization Helper ---
function escapeHtml(str) {
    if (str === null || str === undefined) return '';
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
}

// --- Format helpers ---
function formatUptime(seconds) {
    const hrs = Math.floor(seconds / 3600).toString().padStart(2, '0');
    const mins = Math.floor((seconds % 3600) / 60).toString().padStart(2, '0');
    const secs = Math.floor(seconds % 60).toString().padStart(2, '0');
    return `${hrs}:${mins}:${secs}`;
}

function getTimeString() {
    const now = new Date();
    return now.toTimeString().split(' ')[0];
}

// --- Add event to SRE Timeline ---
function addTimelineEvent(tag, tagClass, text) {
    const timeline = document.getElementById('timeline-list');
    if (!timeline) return;
    const item = document.createElement('div');
    item.className = 'timeline-item';
    item.innerHTML = `
        <div class="time-marker mono">${getTimeString()}</div>
        <div class="time-content">
            <span class="tag ${escapeHtml(tagClass)}">${escapeHtml(tag)}</span>
            <p>${escapeHtml(text)}</p>
        </div>
    `;
    timeline.insertBefore(item, timeline.firstChild);
}

// --- Fetch live telemetry ---
async function fetchTelemetry() {
    try {
        const res = await fetch(`${API_BASE}/api/status`);
        if (!res.ok) throw new Error('Unhealthy status returned');
        const data = await res.json();

        // Update indicators
        document.getElementById('hostname-display').innerText = `node // ${data.hostname}`;
        document.getElementById('uptime-display').innerText = formatUptime(data.uptime_seconds);

        // Memory
        document.getElementById('mem-val').innerText = data.memory_mb;
        const memPercent = Math.min(100, Math.round((data.memory_mb / 500) * 100));
        document.getElementById('mem-meter').style.width = `${memPercent}%`;

        // CPU
        document.getElementById('cpu-val').innerText = data.cpu_percent.toFixed(1);
        document.getElementById('cpu-meter').style.width = `${Math.min(100, data.cpu_percent)}%`;

        // Health Status
        const healthEl = document.getElementById('health-val');
        const probeEl = document.getElementById('probe-status');
        const clusterIndicator = document.getElementById('cluster-indicator');

        if (data.chaos_state.is_healthy && data.chaos_state.is_ready && !data.chaos_state.simulated_errors) {
            healthEl.innerText = "HEALTHY";
            healthEl.className = "kpi-val text-green";
            probeEl.innerText = "PASSING";
            probeEl.className = "text-green";
            clusterIndicator.className = "dot pulse-green";
        } else {
            healthEl.innerText = "DEGRADED";
            healthEl.className = "kpi-val text-crimson";
            probeEl.innerText = "FAILING";
            probeEl.className = "text-crimson";
            clusterIndicator.className = "dot";
            clusterIndicator.style.backgroundColor = "var(--crimson)";
        }

        // Active incidents counter
        let activeCount = 0;
        if (!data.chaos_state.is_healthy) activeCount++;
        if (!data.chaos_state.is_ready) activeCount++;
        if (data.chaos_state.cpu_stress_active) activeCount++;
        if (data.chaos_state.artificial_latency_sec > 0) activeCount++;
        if (data.chaos_state.memory_leak_mb > 0) activeCount++;
        if (data.chaos_state.simulated_errors) activeCount++;

        document.getElementById('incident-counter').innerText = `${activeCount} ACTIVE INCIDENTS`;
        if (activeCount > 0) {
            document.getElementById('incident-counter').style.background = 'rgba(255, 51, 102, 0.2)';
            document.getElementById('incident-counter').style.color = 'var(--crimson)';
        } else {
            document.getElementById('incident-counter').style.background = 'rgba(255, 255, 255, 0.05)';
            document.getElementById('incident-counter').style.color = 'var(--text-secondary)';
        }

        // Check environment chaos & auth status
        chaosEnabled = data.chaos_enabled !== false;
        chaosAuthRequired = Boolean(data.chaos_auth_required);
        updateChaosControlsUI();

    } catch (err) {
        document.getElementById('health-val').innerText = "OFFLINE";
        document.getElementById('health-val').className = "kpi-val text-crimson";
        document.getElementById('probe-status').innerText = "DISCONNECTED";
        document.getElementById('probe-status').className = "text-crimson";
    }
}

// --- Chaos actions ---
async function triggerChaos(type) {
    let url = '';
    let eventTag = 'CHAOS';
    let eventClass = 'tag-alert';
    let eventMsg = '';

    switch(type) {
        case 'oom':
            url = '/chaos/oom?megabytes=240';
            eventMsg = 'Injected synthetic memory hog (+240MB). Simulating OOMKill pressure.';
            break;
        case 'crash':
            url = '/chaos/crash';
            eventMsg = 'Injected SIGKILL / exit(1). Simulating container CrashLoopBackOff.';
            break;
        case 'cpu':
            url = '/chaos/cpu?duration_sec=90';
            eventMsg = 'Injected CPU mathematical burn loop (90s). Simulating HPA/CPU alert.';
            break;
        case 'latency':
            url = '/chaos/latency?seconds=2.5';
            eventMsg = 'Injected 2.5s artificial latency on all requests. SLO breached.';
            break;
        case 'errors':
            url = '/chaos/errors?enable=true';
            eventMsg = 'Injected HTTP 500 error cascade on business routes.';
            break;
        case 'reset':
            url = '/chaos/reset';
            eventTag = 'HEALED';
            eventClass = 'tag-ok';
            eventMsg = 'Reset all injected chaos flags. System restored to baseline.';
            break;
    }

    if (!chaosEnabled) {
        addTimelineEvent('CHAOS_DISABLED', 'tag-alert', 'Chaos simulation is disabled in this environment (CHAOS_ENABLED=false).');
        return;
    }

    const headers = {};
    if (chaosAuthRequired) {
        let key = sessionStorage.getItem('aegis_chaos_secret');
        if (!key) {
            key = window.prompt('Enter X-Chaos-Secret to authorize chaos injection:');
            if (!key || !key.trim()) {
                addTimelineEvent('AUTH_REQUIRED', 'tag-alert', 'Chaos action cancelled: X-Chaos-Secret is required.');
                return;
            }
            key = key.trim();
            sessionStorage.setItem('aegis_chaos_secret', key);
            updateChaosControlsUI();
        }
        headers['X-Chaos-Secret'] = key;
    }

    try {
        const res = await fetch(`${API_BASE}${url}`, {
            method: 'POST',
            headers
        });

        if (res.status === 403) {
            const err = await res.json().catch(() => ({}));
            addTimelineEvent('CHAOS_DISABLED', 'tag-alert', err.error || 'Chaos simulation disabled in production (403 Forbidden).');
            return;
        }

        if (res.status === 401) {
            sessionStorage.removeItem('aegis_chaos_secret');
            updateChaosControlsUI();
            addTimelineEvent('AUTH_DENIED', 'tag-alert', 'Chaos simulation rejected: Invalid or missing X-Chaos-Secret (401 Unauthorized).');
            return;
        }

        if (!res.ok) {
            addTimelineEvent('ERROR', 'tag-alert', `Chaos request failed (HTTP ${res.status}). Nothing was injected.`);
            return;
        }

        const result = await res.json().catch(() => ({}));
        if (type === 'oom' && typeof result.allocated_mb === 'number') {
            eventMsg = `Server confirmed: allocated ${result.allocated_mb} MB (total leaked ${result.total_leaked_mb} MB). Watch Resident Memory.`;
        }
        addTimelineEvent(eventTag, eventClass, eventMsg);

        if (type === 'reset') {
            if (lastChaosInjectedAt !== null && !hasLiveControllerMttr) {
                const elapsedSec = Math.max(0.1, (Date.now() - lastChaosInjectedAt) / 1000).toFixed(1);
                const mttrEl = document.getElementById('mttr-val');
                const mttrSub = document.getElementById('mttr-sub');
                if (mttrEl) mttrEl.innerText = elapsedSec;
                if (mttrSub) mttrSub.innerHTML = 'Manual Recovery Elapsed <span class="text-cyan">(Standalone Mode)</span>';
            }
            lastChaosInjectedAt = null;
        } else {
            lastChaosInjectedAt = Date.now();
        }
    } catch (err) {
        console.error('Chaos execution error:', err);
        addTimelineEvent('ERROR', 'tag-alert', 'Could not reach the API. Nothing was injected.');
    }
}

// --- AIOps diagnostics: shows the controller's real incident data, never invented numbers ---
function renderIncidentPanel(inc) {
    const output = document.getElementById('aiops-content');
    if (!output) return;
    const mttr = typeof inc.mttr_seconds === 'number' ? `${inc.mttr_seconds.toFixed(1)}s` : 'not measured';
    const report = inc.post_mortem_md ? `<pre class="mono">${escapeHtml(inc.post_mortem_md)}</pre>` : '';
    output.innerHTML = `
        <div style="color: var(--violet); font-weight: 700; margin-bottom: 8px;">
            ✦ Live AIOps Incident Analysis [${escapeHtml(inc.incident_id)}]
        </div>
        <p><strong>Alert Triggered:</strong> <code>${escapeHtml(inc.alert_name)}</code></p>
        <p><strong>Resource:</strong> <code>${escapeHtml(inc.resource)}</code></p>
        <p><strong>Remediation Action:</strong> <code>${escapeHtml(inc.remediation_action)}</code></p>
        <p><strong>MTTR:</strong> <span class="mono text-cyan" style="font-weight:700;">${escapeHtml(mttr)}</span></p>
        ${report}
    `;
}

function renderDiagnosticsMessage(title, body) {
    const output = document.getElementById('aiops-content');
    if (!output) return;
    output.innerHTML = `
        <div style="color: var(--violet); font-weight: 700; margin-bottom: 8px;">✦ ${escapeHtml(title)}</div>
        <p>${escapeHtml(body)}</p>
    `;
}

async function runDiagnostics() {
    try {
        const res = await fetch(`${API_BASE}/api/incidents`);
        if (!res.ok) {
            renderDiagnosticsMessage(
                'No controller connected',
                'This environment runs only the AEGIS app, so there is no remediation controller to analyse incidents. Run the local Kind cluster to see real incident reports here.'
            );
            return;
        }
        const incidents = await res.json();
        if (!incidents || incidents.length === 0) {
            renderDiagnosticsMessage(
                'No incidents recorded yet',
                'The controller is connected. Inject a failure (for example Memory Leak) and wait for the alert; the real analysis will appear here.'
            );
            return;
        }
        renderIncidentPanel(incidents[incidents.length - 1]);
        addTimelineEvent('AIOPS', 'tag-ai', 'Loaded the latest incident analysis from the controller.');
    } catch (e) {
        renderDiagnosticsMessage('Could not load incidents', 'The API did not respond. Try again in a few seconds.');
    }
}

// Track seen incident IDs to avoid duplicate timeline events
const seenIncidentIds = new Set();

// Start polling live incident stream from controller
async function fetchIncidents() {
    try {
        const res = await fetch(`${API_BASE}/api/incidents`);
        if (!res.ok) {
            const mttrEl = document.getElementById('mttr-val');
            const mttrSub = document.getElementById('mttr-sub');
            if (mttrEl && mttrEl.innerText === '--' && mttrSub) {
                mttrSub.innerHTML = 'Controller not connected (standalone). Live MTTR appears when it is.';
            }
            return;
        }
        const incidents = await res.json();
        if (incidents && incidents.length > 0) {
            const latest = incidents[incidents.length - 1];
            
            // Update live MTTR display
            const mttrEl = document.getElementById('mttr-val');
            const mttrSub = document.getElementById('mttr-sub');
            if (mttrEl && typeof latest.mttr_seconds === 'number') {
                hasLiveControllerMttr = true;
                mttrEl.innerText = latest.mttr_seconds.toFixed(1);
                if (mttrSub) {
                    mttrSub.innerHTML = 'Live controller MTTR';
                }
            }

            // Stream new incidents into timeline
            incidents.forEach(inc => {
                if (inc.incident_id && !seenIncidentIds.has(inc.incident_id)) {
                    seenIncidentIds.add(inc.incident_id);
                    addTimelineEvent('ALERT', 'tag-alert', `Alertmanager fired ${inc.alert_name || 'incident'} on ${inc.resource || 'workload'}.`);
                    addTimelineEvent('REMEDIATION', 'tag-healing', `AEGIS Controller executed ${inc.remediation_action || 'remediation'} (MTTR: ${inc.mttr_seconds || 0}s).`);
                }
            });

            const output = document.getElementById('aiops-content');
            if (output && !output.innerHTML.includes(escapeHtml(latest.incident_id))) {
                renderIncidentPanel(latest);
            }
        }
    } catch (e) {}
}

setInterval(fetchTelemetry, 1500);
fetchTelemetry();
setInterval(fetchIncidents, 3000);
fetchIncidents();
// Generate lightweight background traffic to non-exempt /api/work so HTTP 500 and latency alerts can fire
setInterval(() => {
    fetch(`${API_BASE}/api/work`).catch(() => {});
}, 2000);
