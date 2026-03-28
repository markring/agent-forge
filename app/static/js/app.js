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

    const agentWS = new AgentWSClient(
        (event) => handleAgentEvent(event),
        (status) => updateStatus('status-dot', 'status-text', status)
    );
    agentWS.connect();

    function handleAgentEvent(event) {
        // Flow bar highlighting
        if (event.type === 'thinking') flowActivate('agent-flow', 'llm');
        else if (event.type === 'tool_call') flowActivate('agent-flow', 'tool');
        else if (event.type === 'tool_result') flowActivate('agent-flow', 'result');
        else if (event.type === 'token') flowActivate('agent-flow', 'answer');
        else if (event.type === 'answer') flowComplete('agent-flow');

        switch (event.type) {
            case 'thinking': {
                const div = document.createElement('div');
                div.className = 'event event-thinking';
                div.innerHTML = '<div class="event-content"><span class="spinner"></span> Thinking...</div>';
                agentOutput.appendChild(div);
                break;
            }
            case 'token': {
                let streamDiv = agentOutput.querySelector('.streaming-text');
                if (!streamDiv) {
                    const wrapper = document.createElement('div');
                    wrapper.className = 'event event-answer';
                    const label = document.createElement('div');
                    label.className = 'event-label';
                    label.textContent = event.agent_name ? `${event.agent_name}` : 'Agent';
                    label.style.color = AGENT_COLORS[event.agent_name] || AGENT_COLORS.default;
                    streamDiv = document.createElement('div');
                    streamDiv.className = 'event-content streaming-text';
                    wrapper.appendChild(label);
                    wrapper.appendChild(streamDiv);
                    agentOutput.appendChild(wrapper);
                }
                streamDiv.textContent += event.data.token || event.data.content || '';
                break;
            }
            case 'tool_call': {
                const div = document.createElement('div');
                div.className = 'event event-tool_call';
                const agentColor = AGENT_COLORS[event.agent_name] || AGENT_COLORS.default;
                div.innerHTML = `<div class="event-label" style="color:${agentColor}">🔧 ${event.agent_name || 'Agent'} → ${event.data.tool}</div>` +
                    `<div class="event-content">${JSON.stringify(event.data.arguments, null, 2)}</div>`;
                agentOutput.appendChild(div);
                break;
            }
            case 'tool_result': {
                const div = document.createElement('div');
                div.className = 'event event-tool_result';
                div.innerHTML = `<div class="event-label">✅ ${event.data.tool} result</div>` +
                    `<div class="event-content">${event.data.result}</div>`;
                agentOutput.appendChild(div);
                break;
            }
            case 'answer': {
                // Remove streaming div if present, replace with final
                const existing = agentOutput.querySelector('.streaming-text');
                if (existing) existing.closest('.event').remove();
                // Remove thinking indicators
                agentOutput.querySelectorAll('.event-thinking').forEach(el => el.remove());
                const div = document.createElement('div');
                div.className = 'event event-answer';
                const agentColor = AGENT_COLORS[event.agent_name] || AGENT_COLORS.default;
                div.innerHTML = `<div class="event-label" style="color:${agentColor}">💡 ${event.agent_name || 'Agent'}</div>` +
                    `<div class="event-content" style="white-space:pre-wrap">${event.data.content}</div>`;
                agentOutput.appendChild(div);
                agentBtn.disabled = false;
                updateStatus('status-dot', 'status-text', 'connected');
                break;
            }
            case 'error': {
                const div = document.createElement('div');
                div.className = 'event event-error';
                div.innerHTML = `<div class="event-label">❌ Error</div><div class="event-content">${event.data.message}</div>`;
                agentOutput.appendChild(div);
                agentBtn.disabled = false;
                updateStatus('status-dot', 'status-text', 'connected');
                break;
            }
            default: {
                const div = document.createElement('div');
                div.className = `event event-${event.type}`;
                const agentColor = AGENT_COLORS[event.agent_name] || AGENT_COLORS.default;
                div.innerHTML = `<div class="event-label" style="color:${agentColor}">${event.agent_name || ''}: ${event.type}</div>` +
                    `<div class="event-content">${JSON.stringify(event.data)}</div>`;
                agentOutput.appendChild(div);
            }
        }
        agentOutput.scrollTop = agentOutput.scrollHeight;
    }

    agentBtn.addEventListener('click', () => {
        const input = agentInput.value.trim();
        if (!input) return;
        agentOutput.innerHTML = '';
        agentBtn.disabled = true;
        flowReset('agent-flow');
        flowActivate('agent-flow', 'prompt');
        updateStatus('status-dot', 'status-text', 'running');
        agentWS.send(input);
    });

    document.querySelectorAll('.example-chip:not(.orch-example):not(.task-example)').forEach(chip => {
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

    const orchFlowConfigs = {
        pipeline: [
            ['goal', 'Goal'], ['researcher', 'Researcher'], ['writer', 'Writer'], ['critic', 'Critic'], ['output', 'Output']
        ],
        supervisor: [
            ['goal', 'Goal'], ['supervisor', 'Supervisor'], ['researcher', 'Researcher'], ['writer', 'Writer'], ['critic', 'Critic'], ['synthesize', 'Synthesize'], ['output', 'Output']
        ]
    };

    function renderOrchFlow(mode) {
        const bar = document.getElementById('orch-flow');
        const steps = orchFlowConfigs[mode];
        bar.innerHTML = '<span class="flow-label">Flow:</span>';
        steps.forEach((s, i) => {
            if (i > 0) bar.appendChild(Object.assign(document.createElement('span'), { className: 'flow-dot' }));
            const el = document.createElement('span');
            el.className = 'flow-step';
            el.dataset.step = s[0];
            el.textContent = s[1];
            bar.appendChild(el);
        });
    }
    renderOrchFlow('pipeline');

    document.querySelectorAll('.orch-mode-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.orch-mode-btn').forEach(b => {
                b.classList.remove('active');
                b.style.background = 'var(--surface-2)';
            });
            btn.classList.add('active');
            btn.style.background = '';
            orchMode = btn.dataset.mode;
            renderOrchFlow(orchMode);
        });
    });

    const orchWS = new OrchWSClient(
        (event) => handleOrchEvent(event),
        (status) => updateStatus('orch-status-dot', 'orch-status-text', status)
    );
    orchWS.connect();

    function handleOrchEvent(event) {
        const agentColor = AGENT_COLORS[event.agent_name] || AGENT_COLORS.default;

        // Flow bar highlighting
        if (event.type === 'agent_start') {
            if (event.agent_name === 'supervisor' && event.data.phase === 'planning') {
                flowActivate('orch-flow', 'supervisor');
            } else if (event.agent_name === 'supervisor' && event.data.phase === 'synthesis') {
                flowActivate('orch-flow', 'synthesize');
            } else if (event.agent_name !== 'orchestrator') {
                flowActivate('orch-flow', event.agent_name);
            }
        } else if (event.type === 'orchestration_complete') {
            flowComplete('orch-flow');
        }

        switch (event.type) {
            case 'agent_start': {
                const div = document.createElement('div');
                div.className = 'event event-agent_start';
                div.setAttribute('data-agent', event.agent_name);
                let detail = '';
                if (event.data.phase) detail = `Phase: ${event.data.phase}`;
                else if (event.data.task) detail = event.data.task;
                else if (event.data.input_preview) detail = event.data.input_preview;
                div.innerHTML = `<div class="event-label" style="color:${agentColor}"><span class="spinner"></span> ▶ ${event.agent_name} starting</div>` +
                    (detail ? `<div class="event-content">${detail}</div>` : '');
                orchOutput.appendChild(div);
                break;
            }
            case 'thinking': {
                const div = document.createElement('div');
                div.className = 'event event-thinking';
                div.innerHTML = `<div class="event-content" style="color:${agentColor}"><span class="spinner"></span> ${event.agent_name || 'Agent'} is thinking...</div>`;
                orchOutput.appendChild(div);
                break;
            }
            case 'token': {
                // Find or create streaming div for current agent
                let streamDiv = orchOutput.querySelector(`.streaming-text[data-agent="${event.agent_name}"]`);
                if (!streamDiv) {
                    const wrapper = document.createElement('div');
                    wrapper.className = 'event event-token';
                    const label = document.createElement('div');
                    label.className = 'event-label';
                    label.textContent = event.agent_name || 'Agent';
                    label.style.color = agentColor;
                    streamDiv = document.createElement('div');
                    streamDiv.className = 'event-content streaming-text';
                    streamDiv.setAttribute('data-agent', event.agent_name);
                    wrapper.appendChild(label);
                    wrapper.appendChild(streamDiv);
                    orchOutput.appendChild(wrapper);
                }
                streamDiv.textContent += event.data.token || event.data.content || '';
                break;
            }
            case 'tool_call': {
                const div = document.createElement('div');
                div.className = 'event event-tool_call';
                div.innerHTML = `<div class="event-label" style="color:${agentColor}">🔧 ${event.agent_name || 'Agent'} → ${event.data.tool}</div>` +
                    `<div class="event-content">${JSON.stringify(event.data.arguments, null, 2)}</div>`;
                orchOutput.appendChild(div);
                break;
            }
            case 'tool_result': {
                const div = document.createElement('div');
                div.className = 'event event-tool_result';
                div.innerHTML = `<div class="event-label">✅ ${event.data.tool} result</div>` +
                    `<div class="event-content">${event.data.result}</div>`;
                orchOutput.appendChild(div);
                break;
            }
            case 'answer': {
                // Agent's final answer — remove its streaming div and show nothing
                // (the agent_complete event will show the summary)
                orchOutput.querySelectorAll(`.streaming-text[data-agent="${event.agent_name}"]`).forEach(el => el.closest('.event')?.remove());
                orchOutput.querySelectorAll('.event-thinking').forEach(el => el.remove());
                break;
            }
            case 'agent_complete': {
                // Remove thinking indicators and streaming divs for this agent
                orchOutput.querySelectorAll('.event-thinking').forEach(el => el.remove());
                orchOutput.querySelectorAll(`.streaming-text[data-agent="${event.agent_name}"]`).forEach(el => el.closest('.event')?.remove());
                // Replace the most recent agent_start spinner with a checkmark
                const startDivs = orchOutput.querySelectorAll(`.event-agent_start[data-agent="${event.agent_name}"]`);
                const startDiv = startDivs[startDivs.length - 1];
                if (startDiv) {
                    const label = startDiv.querySelector('.event-label');
                    if (label) label.innerHTML = `<span style="color:${agentColor}">✓ ${event.agent_name} complete</span>`;
                }
                const div = document.createElement('div');
                div.className = 'event event-agent_complete';
                div.innerHTML = `<div class="event-label" style="color:${agentColor}">✓ ${event.agent_name} complete</div>` +
                    `<div class="event-content">${event.data.output_preview || event.data.plan || ''}</div>`;
                orchOutput.appendChild(div);
                break;
            }
            case 'orchestration_complete': {
                // Remove any remaining streaming divs and spinners
                orchOutput.querySelectorAll('.streaming-text').forEach(el => el.closest('.event')?.remove());
                orchOutput.querySelectorAll('.event-thinking').forEach(el => el.remove());
                orchOutput.querySelectorAll('.spinner').forEach(el => el.remove());
                const div = document.createElement('div');
                div.className = 'event event-orchestration_complete';
                div.innerHTML = `<div class="event-label" style="color:${AGENT_COLORS.orchestrator}">🏁 Orchestration Complete</div>` +
                    `<div class="event-content" style="white-space:pre-wrap">${event.data.final_output}</div>`;
                orchOutput.appendChild(div);
                orchBtn.disabled = false;
                updateStatus('orch-status-dot', 'orch-status-text', 'connected');
                break;
            }
            case 'error': {
                const div = document.createElement('div');
                div.className = 'event event-error';
                div.innerHTML = `<div class="event-label">❌ Error</div><div class="event-content">${event.data.message}</div>`;
                orchOutput.appendChild(div);
                orchBtn.disabled = false;
                updateStatus('orch-status-dot', 'orch-status-text', 'connected');
                break;
            }
            default: {
                const div = document.createElement('div');
                div.className = `event event-${event.type}`;
                div.innerHTML = `<div class="event-label" style="color:${agentColor}">${event.agent_name || ''}: ${event.type}</div>` +
                    `<div class="event-content">${JSON.stringify(event.data)}</div>`;
                orchOutput.appendChild(div);
            }
        }
        orchOutput.scrollTop = orchOutput.scrollHeight;
    }

    orchBtn.addEventListener('click', () => {
        const goal = orchInput.value.trim();
        if (!goal) return;
        orchOutput.innerHTML = '';
        orchBtn.disabled = true;
        flowReset('orch-flow');
        flowActivate('orch-flow', 'goal');
        updateStatus('orch-status-dot', 'orch-status-text', 'running');
        orchWS.send(goal, orchMode);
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

    const taskWS = new TaskWSClient(
        (event) => handleTaskEvent(event),
        (status) => updateStatus('task-status-dot', 'task-status-text', status)
    );
    taskWS.connect();

    function handleTaskEvent(event) {
        // Flow bar highlighting
        if (event.type === 'planning') flowActivate('task-flow', 'planner');
        else if (event.type === 'plan_created') flowActivate('task-flow', 'execute');
        else if (event.type === 'step_start') flowActivate('task-flow', 'execute');
        else if (event.type === 'replanning') flowActivate('task-flow', 'replan');
        else if (event.type === 'plan_revised') flowActivate('task-flow', 'execute');
        else if (event.type === 'task_complete') flowComplete('task-flow');

        switch (event.type) {
            case 'planning': {
                const div = document.createElement('div');
                div.className = 'event event-thinking';
                div.innerHTML = `<div class="event-content"><span class="spinner"></span> Planning...</div>`;
                taskOutput.appendChild(div);
                break;
            }
            case 'plan_created': {
                // Remove planning indicator
                taskOutput.querySelectorAll('.event-thinking').forEach(el => el.remove());
                const steps = event.data.steps || [];
                taskPlan.style.display = 'block';
                taskPlanSteps.innerHTML = '';
                steps.forEach(step => {
                    const stepEl = document.createElement('div');
                    stepEl.className = 'task-step';
                    stepEl.id = `task-step-${step.step}`;
                    stepEl.innerHTML = `<span class="step-status">○</span> <strong>Step ${step.step}:</strong> ${step.action}`;
                    taskPlanSteps.appendChild(stepEl);
                });
                const div = document.createElement('div');
                div.className = 'event event-plan_created';
                div.innerHTML = `<div class="event-label" style="color:#6366f1">📋 Plan Created</div>` +
                    `<div class="event-content">${steps.length} steps: ${steps.map(s => s.action).join(' → ')}</div>`;
                taskOutput.appendChild(div);
                break;
            }
            case 'step_start': {
                const stepEl = document.getElementById(`task-step-${event.data.step}`);
                if (stepEl) {
                    stepEl.classList.add('running');
                    stepEl.querySelector('.step-status').innerHTML = '<span class="spinner"></span>';
                }
                const div = document.createElement('div');
                div.className = 'event event-step_start';
                div.setAttribute('data-step', event.data.step);
                div.innerHTML = `<div class="event-label" style="color:#f59e0b"><span class="spinner"></span> ▶ Step ${event.data.step}</div>` +
                    `<div class="event-content">${event.data.action || ''}</div>`;
                taskOutput.appendChild(div);
                break;
            }
            case 'thinking': {
                const div = document.createElement('div');
                div.className = 'event event-thinking';
                div.innerHTML = `<div class="event-content"><span class="spinner"></span> Executing step...</div>`;
                taskOutput.appendChild(div);
                break;
            }
            case 'token': {
                // Stream text under current step
                let streamDiv = taskOutput.querySelector('.streaming-text');
                if (!streamDiv) {
                    const wrapper = document.createElement('div');
                    wrapper.className = 'event event-token';
                    streamDiv = document.createElement('div');
                    streamDiv.className = 'event-content streaming-text';
                    wrapper.appendChild(streamDiv);
                    taskOutput.appendChild(wrapper);
                }
                streamDiv.textContent += event.data.token || event.data.content || '';
                break;
            }
            case 'answer': {
                // Inner agent answer — clean up streaming, the step_complete will show summary
                taskOutput.querySelectorAll('.streaming-text').forEach(el => el.closest('.event')?.remove());
                taskOutput.querySelectorAll('.event-thinking').forEach(el => el.remove());
                break;
            }
            case 'step_complete': {
                // Remove streaming divs and thinking indicators
                taskOutput.querySelectorAll('.streaming-text').forEach(el => el.closest('.event')?.remove());
                taskOutput.querySelectorAll('.event-thinking').forEach(el => el.remove());
                // Replace step_start spinner with checkmark
                const startEvent = taskOutput.querySelector(`.event-step_start[data-step="${event.data.step}"]`);
                if (startEvent) {
                    const label = startEvent.querySelector('.event-label');
                    if (label) label.innerHTML = `<span style="color:#22c55e">✓ Step ${event.data.step}</span>`;
                }
                const stepEl = document.getElementById(`task-step-${event.data.step}`);
                if (stepEl) {
                    stepEl.classList.remove('running');
                    stepEl.classList.add('completed');
                    stepEl.querySelector('.step-status').textContent = '✓';
                    stepEl.querySelector('.step-status').classList.add('completed');
                }
                const div = document.createElement('div');
                div.className = 'event event-step_complete';
                div.innerHTML = `<div class="event-label" style="color:#22c55e">✓ Step ${event.data.step} Complete</div>` +
                    `<div class="event-content">${event.data.output_preview || ''}</div>`;
                taskOutput.appendChild(div);
                break;
            }
            case 'step_failed': {
                taskOutput.querySelectorAll('.streaming-text').forEach(el => el.closest('.event').remove());
                taskOutput.querySelectorAll('.event-thinking').forEach(el => el.remove());
                const stepEl = document.getElementById(`task-step-${event.data.step}`);
                if (stepEl) {
                    stepEl.classList.remove('running');
                    stepEl.classList.add('failed');
                    stepEl.querySelector('.step-status').textContent = '✗';
                    stepEl.querySelector('.step-status').classList.add('failed');
                }
                const div = document.createElement('div');
                div.className = 'event event-step_failed';
                div.innerHTML = `<div class="event-label" style="color:#ef4444">✗ Step ${event.data.step} Failed</div>` +
                    `<div class="event-content">${event.data.error || ''}</div>`;
                taskOutput.appendChild(div);
                break;
            }
            case 'replanning': {
                const div = document.createElement('div');
                div.className = 'event event-thinking';
                div.innerHTML = `<div class="event-content"><span class="spinner"></span> Re-planning (attempt ${event.data.attempt})...</div>`;
                taskOutput.appendChild(div);
                break;
            }
            case 'plan_revised': {
                taskOutput.querySelectorAll('.event-thinking').forEach(el => el.remove());
                const newSteps = event.data.steps || [];
                const div = document.createElement('div');
                div.className = 'event event-plan_revised';
                div.innerHTML = `<div class="event-label" style="color:#6366f1">📋 Plan Revised</div>` +
                    `<div class="event-content">${newSteps.length} remaining steps</div>`;
                taskOutput.appendChild(div);
                break;
            }
            case 'task_complete': {
                // Clean up streaming and thinking
                taskOutput.querySelectorAll('.streaming-text').forEach(el => el.closest('.event').remove());
                taskOutput.querySelectorAll('.event-thinking').forEach(el => el.remove());
                const div = document.createElement('div');
                div.className = 'event event-task_complete';
                div.innerHTML = `<div class="event-label" style="color:#6366f1">🏁 Task Complete</div>` +
                    `<div class="event-content" style="white-space:pre-wrap">${event.data.final_output || ''}</div>`;
                taskOutput.appendChild(div);
                taskBtn.disabled = false;
                updateStatus('task-status-dot', 'task-status-text', 'connected');
                break;
            }
            case 'error': {
                const div = document.createElement('div');
                div.className = 'event event-error';
                div.innerHTML = `<div class="event-label">❌ Error</div><div class="event-content">${event.data.message}</div>`;
                taskOutput.appendChild(div);
                taskBtn.disabled = false;
                updateStatus('task-status-dot', 'task-status-text', 'connected');
                break;
            }
            default: {
                const div = document.createElement('div');
                div.className = `event event-${event.type}`;
                div.innerHTML = `<div class="event-label">${event.type}</div>` +
                    `<div class="event-content">${JSON.stringify(event.data)}</div>`;
                taskOutput.appendChild(div);
            }
        }
        taskOutput.scrollTop = taskOutput.scrollHeight;
    }

    taskBtn.addEventListener('click', () => {
        const goal = taskInput.value.trim();
        if (!goal) return;
        taskOutput.innerHTML = '';
        taskPlan.style.display = 'none';
        taskPlanSteps.innerHTML = '';
        taskBtn.disabled = true;
        flowReset('task-flow');
        flowActivate('task-flow', 'goal');
        updateStatus('task-status-dot', 'task-status-text', 'running');
        taskWS.send(goal);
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
                setTimeout(() => initWorkflowBuilder(), 50);
            }
        });
    });
});

// ── Flow bar helpers ─────────────────────────────────────

function flowActivate(barId, stepName) {
    const bar = document.getElementById(barId);
    if (!bar) return;
    bar.querySelectorAll('.flow-step').forEach(s => {
        if (s.classList.contains('active')) {
            s.classList.remove('active');
            s.classList.add('done');
        }
    });
    const step = bar.querySelector(`.flow-step[data-step="${stepName}"]`);
    if (step) {
        step.classList.remove('done');
        step.classList.add('active');
    }
}

function flowComplete(barId) {
    const bar = document.getElementById(barId);
    if (!bar) return;
    bar.querySelectorAll('.flow-step').forEach(s => {
        s.classList.remove('active');
        s.classList.add('done');
    });
}

function flowReset(barId) {
    const bar = document.getElementById(barId);
    if (!bar) return;
    bar.querySelectorAll('.flow-step').forEach(s => {
        s.classList.remove('active', 'done');
    });
}

// ── Shared helpers ────────────────────────────────────────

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
