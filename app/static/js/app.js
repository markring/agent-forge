document.addEventListener('DOMContentLoaded', () => {
    // Tab switching
    const tabs = document.querySelectorAll('.tab');
    const contents = document.querySelectorAll('.tab-content');
    tabs.forEach(tab => {
        tab.addEventListener('click', () => {
            tabs.forEach(t => t.classList.remove('active'));
            contents.forEach(c => c.classList.remove('active'));
            tab.classList.add('active');
            document.getElementById(tab.dataset.tab).classList.add('active');
        });
    });

    // ── Single Agent ──────────────────────────────────────
    const agentInput = document.getElementById('agent-input');
    const agentBtn = document.getElementById('agent-run');
    const agentOutput = document.getElementById('agent-output');
    const statusDot = document.getElementById('status-dot');
    const statusText = document.getElementById('status-text');

    const wsToggle = document.getElementById('ws-toggle');
    let useWebSocket = false;
    let wsClient = null;

    wsToggle.addEventListener('click', () => {
        useWebSocket = !useWebSocket;
        wsToggle.textContent = useWebSocket ? 'Mode: WebSocket' : 'Mode: REST';
        if (useWebSocket) {
            connectWS();
        } else if (wsClient) {
            wsClient.disconnect();
            updateStatus('status-dot', 'status-text', 'disconnected');
        }
    });

    function connectWS() {
        wsClient = new AgentWSClient(
            (event) => renderEvent(event, agentOutput),
            (status) => updateStatus('status-dot', 'status-text', status)
        );
        wsClient.connect();
    }

    agentBtn.addEventListener('click', async () => {
        const input = agentInput.value.trim();
        if (!input) return;

        agentOutput.innerHTML = '';
        agentBtn.disabled = true;
        updateStatus('status-dot', 'status-text', 'running');

        if (useWebSocket && wsClient) {
            wsClient.send(input);
        } else {
            try {
                const { ok, data } = await safeFetch('api/agents/run', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ input, agent_name: 'default' }),
                });
                if (!ok) {
                    renderEvent({ type: 'error', agent_name: 'system', data: { message: data.detail || 'Request failed' } }, agentOutput);
                } else {
                    data.events.forEach(e => renderEvent(e, agentOutput));
                }
            } catch (err) {
                renderEvent({ type: 'error', agent_name: 'system', data: { message: err.message } }, agentOutput);
            }
            agentBtn.disabled = false;
            updateStatus('status-dot', 'status-text', 'connected');
        }
    });

    document.querySelectorAll('.example-chip:not(.orch-example)').forEach(chip => {
        chip.addEventListener('click', () => {
            agentInput.value = chip.dataset.prompt;
            agentInput.focus();
        });
    });

    // ── Multi-Agent Orchestration ─────────────────────────
    const orchInput = document.getElementById('orch-input');
    const orchBtn = document.getElementById('orch-run');
    const orchOutput = document.getElementById('orch-output');
    let orchMode = 'pipeline';

    // Mode toggle buttons
    document.querySelectorAll('.orch-mode-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.orch-mode-btn').forEach(b => {
                b.classList.remove('active');
                b.style.background = 'var(--surface-2)';
            });
            btn.classList.add('active');
            btn.style.background = '';
            orchMode = btn.dataset.mode;
        });
    });

    orchBtn.addEventListener('click', async () => {
        const goal = orchInput.value.trim();
        if (!goal) return;

        orchOutput.innerHTML = '';
        orchBtn.disabled = true;
        updateStatus('orch-status-dot', 'orch-status-text', 'running');

        try {
            const { ok, data } = await safeFetch('api/agents/orchestrate', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ goal, mode: orchMode }),
            });
            if (!ok) {
                renderEvent({ type: 'error', agent_name: 'system', data: { message: data.detail || 'Request failed' } }, orchOutput);
            } else {
                data.events.forEach(e => renderEvent(e, orchOutput));
            }
        } catch (err) {
            renderEvent({ type: 'error', agent_name: 'system', data: { message: err.message } }, orchOutput);
        }
        orchBtn.disabled = false;
        updateStatus('orch-status-dot', 'orch-status-text', 'connected');
    });

    document.querySelectorAll('.orch-example').forEach(chip => {
        chip.addEventListener('click', () => {
            orchInput.value = chip.dataset.prompt;
            orchInput.focus();
        });
    });

    // ── Task Decomposer ─────────────────────────────────
    const taskInput = document.getElementById('task-input');
    const taskBtn = document.getElementById('task-run');
    const taskOutput = document.getElementById('task-output');
    const taskPlan = document.getElementById('task-plan');
    const taskPlanSteps = document.getElementById('task-plan-steps');

    taskBtn.addEventListener('click', async () => {
        const goal = taskInput.value.trim();
        if (!goal) return;

        taskOutput.innerHTML = '';
        taskPlan.style.display = 'none';
        taskPlanSteps.innerHTML = '';
        taskBtn.disabled = true;
        updateStatus('task-status-dot', 'task-status-text', 'running');

        try {
            const { ok, data } = await safeFetch('api/tasks', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ goal }),
            });
            if (!ok) {
                renderTaskEvent({ type: 'error', data: { message: data.detail || 'Request failed' } }, taskOutput);
            } else {
                // Show plan
                if (data.plan && data.plan.length > 0) {
                    taskPlan.style.display = 'block';
                    data.plan.forEach(step => {
                        const stepEl = document.createElement('div');
                        stepEl.className = 'task-step';
                        stepEl.id = `task-step-${step.step}`;
                        const stepResult = (data.step_results || []).find(r => r.step === step.step);
                        const statusClass = stepResult ? (stepResult.status === 'completed' ? 'completed' : 'failed') : '';
                        const statusIcon = stepResult ? (stepResult.status === 'completed' ? '✓' : '✗') : '○';
                        stepEl.innerHTML = `<span class="step-status ${statusClass}">${statusIcon}</span> <strong>Step ${step.step}:</strong> ${step.action}`;
                        taskPlanSteps.appendChild(stepEl);
                    });
                }
                // Show events
                (data.events || []).forEach(e => renderTaskEvent(e, taskOutput));
            }
        } catch (err) {
            renderTaskEvent({ type: 'error', data: { message: err.message } }, taskOutput);
        }
        taskBtn.disabled = false;
        updateStatus('task-status-dot', 'task-status-text', 'connected');
    });

    document.querySelectorAll('.task-example').forEach(chip => {
        chip.addEventListener('click', () => {
            taskInput.value = chip.dataset.prompt;
            taskInput.focus();
        });
    });

    // ── Workflow builder (lazy init on tab switch) ─────────
    tabs.forEach(tab => {
        tab.addEventListener('click', () => {
            if (tab.dataset.tab === 'workflow-builder') {
                // Delay slightly so the tab content is visible before Drawflow measures
                setTimeout(() => initWorkflowBuilder(), 50);
            }
        });
    });
});

// ── Shared helpers ────────────────────────────────────────

async function safeFetch(url, opts) {
    const resp = await fetch(url, opts);
    let data;
    const text = await resp.text();
    try { data = JSON.parse(text); } catch { data = { detail: text || `HTTP ${resp.status}` }; }
    return { ok: resp.ok, data };
}

const AGENT_COLORS = {
    planner: '#a78bfa',
    researcher: '#60a5fa',
    writer: '#34d399',
    critic: '#fb923c',
    supervisor: '#a78bfa',
    orchestrator: '#6366f1',
    default: '#818cf8',
    system: '#ef4444',
};

function updateStatus(dotId, textId, status) {
    const dot = document.getElementById(dotId);
    const text = document.getElementById(textId);
    if (dot) dot.className = 'status-dot ' + status;
    if (text) text.textContent = status.charAt(0).toUpperCase() + status.slice(1);
}

function renderTaskEvent(event, container) {
    const div = document.createElement('div');
    div.className = `event event-${event.type}`;

    const label = document.createElement('div');
    label.className = 'event-label';

    const content = document.createElement('div');
    content.className = 'event-content';

    switch (event.type) {
        case 'planning':
            label.textContent = '🧠 Planning';
            label.style.color = '#a78bfa';
            content.textContent = `Decomposing goal: ${event.data.goal || ''}`;
            break;
        case 'plan_created':
            label.textContent = '📋 Plan Created';
            label.style.color = '#6366f1';
            const steps = event.data.steps || [];
            content.textContent = `${steps.length} steps: ${steps.map(s => s.action).join(' → ')}`;
            break;
        case 'step_start':
            label.textContent = `▶ Step ${event.data.step}`;
            label.style.color = '#f59e0b';
            content.textContent = event.data.action;
            // Highlight step in plan
            const startEl = document.getElementById(`task-step-${event.data.step}`);
            if (startEl) startEl.classList.add('running');
            break;
        case 'step_complete':
            label.textContent = `✓ Step ${event.data.step} Complete`;
            label.style.color = '#22c55e';
            content.textContent = event.data.output_preview || '';
            break;
        case 'step_failed':
            label.textContent = `✗ Step ${event.data.step} Failed`;
            label.style.color = '#ef4444';
            content.textContent = event.data.error || '';
            break;
        case 'replanning':
            label.textContent = `🔄 Re-planning (attempt ${event.data.attempt})`;
            label.style.color = '#a78bfa';
            break;
        case 'plan_revised':
            label.textContent = '📋 Plan Revised';
            label.style.color = '#6366f1';
            const newSteps = event.data.steps || [];
            content.textContent = `${newSteps.length} remaining steps`;
            break;
        case 'task_complete':
            label.textContent = '🏁 Task Complete';
            label.style.color = '#6366f1';
            content.textContent = event.data.final_output || '';
            content.style.whiteSpace = 'pre-wrap';
            break;
        case 'error':
            label.textContent = '❌ Error';
            content.textContent = event.data.message;
            break;
        default:
            label.textContent = event.type;
            content.textContent = JSON.stringify(event.data);
    }

    div.appendChild(label);
    div.appendChild(content);
    container.appendChild(div);
    container.scrollTop = container.scrollHeight;
}

function renderEvent(event, container) {
    const div = document.createElement('div');
    div.className = `event event-${event.type}`;

    const label = document.createElement('div');
    label.className = 'event-label';

    const content = document.createElement('div');
    content.className = 'event-content';

    const agentColor = AGENT_COLORS[event.agent_name] || AGENT_COLORS.default;

    switch (event.type) {
        case 'tool_call':
            label.textContent = `🔧 ${event.agent_name} → ${event.data.tool}`;
            label.style.color = agentColor;
            content.textContent = JSON.stringify(event.data.arguments, null, 2);
            break;
        case 'tool_result':
            label.textContent = `✅ ${event.data.tool} result`;
            content.textContent = event.data.result;
            break;
        case 'answer':
            label.textContent = `💡 ${event.agent_name}`;
            label.style.color = agentColor;
            content.textContent = event.data.content;
            break;
        case 'agent_start':
            label.textContent = `▶ ${event.agent_name} starting`;
            label.style.color = agentColor;
            if (event.data.phase) {
                content.textContent = `Phase: ${event.data.phase}`;
            } else if (event.data.task) {
                content.textContent = event.data.task;
            } else if (event.data.input_preview) {
                content.textContent = event.data.input_preview;
            }
            break;
        case 'agent_complete':
            label.textContent = `✓ ${event.agent_name} complete`;
            label.style.color = agentColor;
            content.textContent = event.data.output_preview || event.data.plan || '';
            break;
        case 'orchestration_complete':
            label.textContent = `🏁 Orchestration Complete`;
            label.style.color = AGENT_COLORS.orchestrator;
            content.textContent = event.data.final_output;
            break;
        case 'error':
            label.textContent = `❌ Error`;
            content.textContent = event.data.message;
            break;
        default:
            label.textContent = `${event.agent_name}: ${event.type}`;
            label.style.color = agentColor;
            content.textContent = JSON.stringify(event.data);
    }

    div.appendChild(label);
    div.appendChild(content);
    container.appendChild(div);
    container.scrollTop = container.scrollHeight;
}
