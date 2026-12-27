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

function getTimeString(epochSeconds) {
    const when = (typeof epochSeconds === 'number' && epochSeconds > 0) ? new Date(epochSeconds * 1000) : new Date();
    return when.toTimeString().split(' ')[0];
}

// --- Add event to SRE Timeline ---
function addTimelineEvent(tag, tagClass, text, epochSeconds) {
    const timeline = document.getElementById('timeline-list');
    if (!timeline) return;
    const item = document.createElement('div');
    item.className = 'timeline-item';
    item.innerHTML = `
        <div class="time-marker mono">${getTimeString(epochSeconds)}</div>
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
        document.getElementById('hostname-display').innerText = `pod // ${data.hostname}`;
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

        if (data.chaos_state.is_healthy && data.chaos_state.is_ready && !data.chaos_state.simulated_errors && !(data.chaos_state.artificial_latency_sec > 0) && !data.chaos_state.cpu_stress_active) {
            healthEl.innerText = "HEALTHY";
            healthEl.className = "kpi-val text-green";
            probeEl.innerText = "PASSING";
            probeEl.className = "text-green";
            clusterIndicator.className = "dot pulse-green";
            clusterIndicator.style.backgroundColor = "";
        } else {
            healthEl.innerText = "DEGRADED";
            healthEl.className = "kpi-val text-crimson";
            // Liveness follows /healthz (is_healthy). Injected 500s or "not ready" alone do not fail liveness.
            probeEl.innerText = data.chaos_state.is_healthy ? "PASSING" : "FAILING";
            probeEl.className = data.chaos_state.is_healthy ? "text-green" : "text-crimson";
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

        const counterEl = document.getElementById('incident-counter');
        counterEl.innerText = `${activeCount} Active Incidents`;
        counterEl.classList.toggle('is-active', activeCount > 0);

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
        if (type === 'oom') {
            addTimelineEvent('ERROR', 'tag-alert', 'Connection dropped before a reply. For Memory Leak this is expected: the pod is OOM-killed mid-request. Watch the incident stream for the automatic recovery.');
        } else {
            addTimelineEvent('ERROR', 'tag-alert', 'Could not reach the API. Nothing was injected.');
        }
    }
}

// --- Report text: turns the controller's simple markdown into clean HTML (all text is escaped first) ---
function renderReportText(md) {
    const inline = (s) => escapeHtml(s)
        .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
        .replace(/`([^`]+)`/g, '<code>$1</code>');
    let lines = String(md).split('\n');
    // The header block above the first rule is already shown in the cards, so skip it
    const rule = lines.findIndex(l => l.trim() === '---');
    if (rule >= 0) lines = lines.slice(rule + 1);

    let html = '';
    let inList = false;
    let inCode = false;
    const closeList = () => { if (inList) { html += '</ul>'; inList = false; } };

    lines.forEach(raw => {
        const line = raw.trim();
        if (line.startsWith('```')) {
            closeList();
            html += inCode ? '</pre>' : '<pre class="log-block mono">';
            inCode = !inCode;
            return;
        }
        if (inCode) { html += escapeHtml(raw) + '\n'; return; }
        if (!line) { closeList(); return; }
        if (line.startsWith('### ')) { closeList(); html += `<h4 class="rpt-h">${inline(line.slice(4))}</h4>`; return; }
        if (line.startsWith('* ')) {
            if (!inList) { html += '<ul class="rpt-list">'; inList = true; }
            html += `<li>${inline(line.slice(2))}</li>`;
            return;
        }
        closeList();
        html += `<p class="rpt-p">${inline(line)}</p>`;
    });
    closeList();
    if (inCode) html += '</pre>';
    return html;
}

// --- AIOps diagnostics: shows the controller's real incident data, never invented numbers ---
function renderIncidentPanel(inc) {
    const output = document.getElementById('aiops-content');
    if (!output) return;
    const recovered = (typeof inc.mttr_seconds === 'number' && inc.mttr_seconds > 0);
    const mttr = recovered ? `${inc.mttr_seconds.toFixed(1)}s` : 'not recovered';
    const report = inc.post_mortem_md ? `<div class="report-body">${renderReportText(inc.post_mortem_md)}</div>` : '';
    output.innerHTML = `
        <div class="report-head">
            <span class="report-kicker">Live incident analysis</span>
            <span class="report-id mono">${escapeHtml(inc.incident_id)}</span>
        </div>
        <div class="report-grid">
            <div class="report-cell"><div class="k">Alert</div><div class="v mono">${escapeHtml(inc.alert_name)}</div></div>
            <div class="report-cell"><div class="k">Resource</div><div class="v mono">${escapeHtml(inc.resource)}</div></div>
            <div class="report-cell"><div class="k">Action</div><div class="v mono">${escapeHtml(inc.remediation_action)}</div></div>
            <div class="report-cell"><div class="k">MTTR</div><div class="v big ${recovered ? 'ok' : 'bad'}">${escapeHtml(mttr)}</div></div>
        </div>
        ${report}
    `;
}

function renderDiagnosticsMessage(title, body) {
    const output = document.getElementById('aiops-content');
    if (!output) return;
    output.innerHTML = `
        <div class="report-kicker">${escapeHtml(title)}</div>
        <p class="report-note">${escapeHtml(body)}</p>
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
            
            // Update live MTTR display (only when the last incident really recovered)
            const mttrEl = document.getElementById('mttr-val');
            const mttrSub = document.getElementById('mttr-sub');
            if (mttrEl && typeof latest.mttr_seconds === 'number' && latest.mttr_seconds > 0) {
                hasLiveControllerMttr = true;
                mttrEl.innerText = latest.mttr_seconds.toFixed(1);
                if (mttrSub) {
                    mttrSub.innerHTML = 'Live controller MTTR';
                }
            }

            // Stream new incidents into timeline using the incident's own time (not the page load time)
            incidents.forEach(inc => {
                if (inc.incident_id && !seenIncidentIds.has(inc.incident_id)) {
                    seenIncidentIds.add(inc.incident_id);
                    const doneAt = typeof inc.timestamp === 'number' ? inc.timestamp : undefined;
                    const mttr = typeof inc.mttr_seconds === 'number' ? inc.mttr_seconds : 0;
                    const startedAt = doneAt !== undefined ? doneAt - mttr : undefined;
                    const result = mttr > 0 ? `(MTTR: ${mttr}s)` : '(recovery not verified)';
                    addTimelineEvent('ALERT', 'tag-alert', `Alertmanager fired ${inc.alert_name || 'incident'} on ${inc.resource || 'workload'}.`, startedAt);
                    addTimelineEvent('REMEDIATION', 'tag-healing', `AEGIS Controller executed ${inc.remediation_action || 'remediation'} ${result}.`, doneAt);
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
