// Workflow builder — runs inline within the main page's Workflow Builder tab.
// Drawflow is initialized lazily when the tab is first activated.

let wfEditor = null;
let wfInitialized = false;
let savedWorkflowId = null;

function initWorkflowBuilder() {
    if (wfInitialized) return;
    const container = document.getElementById('drawflow');
    if (!container) return;

    wfEditor = new Drawflow(container);
    wfEditor.reroute = true;
    wfEditor.start();
    wfInitialized = true;

    // ── Node templates ──────────────────────────────────────

    const nodeTemplates = {
        'input-node': {
            html: `<div class="title-box">📥 Input</div><div class="box">Workflow input</div>`,
            inputs: 0, outputs: 1,
            data: { type: 'input' },
        },
        'output-node': {
            html: `<div class="title-box">📤 Output</div><div class="box">Workflow output</div>`,
            inputs: 1, outputs: 0,
            data: { type: 'output' },
        },
        'agent-node': (role) => ({
            html: `<div class="title-box">🤖 ${capitalize(role)}</div><div class="box">${role}</div>`,
            inputs: 1, outputs: 1,
            data: { type: 'agent', role, system_prompt: '' },
        }),
        'tool-node': (tool) => ({
            html: `<div class="title-box">🔧 ${capitalize(tool)}</div><div class="box">${tool}</div>`,
            inputs: 1, outputs: 1,
            data: { type: 'tool', tool_name: tool, arguments: {} },
        }),
        'condition-node': {
            html: `<div class="title-box">🔀 Condition</div><div class="box">keyword match</div>`,
            inputs: 1, outputs: 1,
            data: { type: 'condition', condition: '' },
        },
    };

    function capitalize(s) { return s.charAt(0).toUpperCase() + s.slice(1).replace('_', ' '); }

    // ── Drag and drop from palette ──────────────────────────

    document.querySelectorAll('.node-palette-item').forEach(item => {
        item.addEventListener('dragstart', (e) => {
            e.dataTransfer.setData('node-type', item.dataset.node);
            e.dataTransfer.setData('node-role', item.dataset.role || '');
            e.dataTransfer.setData('node-tool', item.dataset.tool || '');
        });
    });

    container.addEventListener('dragover', (e) => e.preventDefault());

    container.addEventListener('drop', (e) => {
        e.preventDefault();
        const nodeType = e.dataTransfer.getData('node-type');
        const role = e.dataTransfer.getData('node-role');
        const tool = e.dataTransfer.getData('node-tool');

        let template;
        if (nodeType === 'agent-node') {
            template = nodeTemplates['agent-node'](role || 'assistant');
        } else if (nodeType === 'tool-node') {
            template = nodeTemplates['tool-node'](tool || 'calculator');
        } else {
            template = nodeTemplates[nodeType];
        }
        if (!template) return;

        const rect = container.getBoundingClientRect();
        wfEditor.addNode(
            nodeType,
            template.inputs, template.outputs,
            e.clientX - rect.left, e.clientY - rect.top,
            nodeType, template.data, template.html
        );
    });

    // ── Node selection + config panel ────────────────────────

    wfEditor.on('nodeSelected', (nodeId) => {
        showNodeConfig(nodeId);
    });

    wfEditor.on('nodeUnselected', () => {
        document.getElementById('node-config').innerHTML =
            '<p style="color: var(--text-muted); font-size: 0.85rem;">Select a node to configure it.</p>';
    });

    function showNodeConfig(nodeId) {
        const node = wfEditor.getNodeFromId(nodeId);
        const configEl = document.getElementById('node-config');
        const data = node.data;

        let html = `<p style="font-size: 0.8rem; color: var(--text-muted);">Node #${nodeId} (${data.type || node.name})</p>`;

        if (data.type === 'agent') {
            html += `
                <label style="display:block; font-size:0.8rem; color:var(--text-muted); margin-top:0.5rem;">Role</label>
                <select style="width:100%; background:var(--surface-2); border:1px solid var(--border); border-radius:6px; padding:0.4rem; color:var(--text); font-size:0.8rem;"
                    onchange="window._updateNodeData(${nodeId}, 'role', this.value)">
                    ${['researcher', 'writer', 'critic', 'assistant'].map(r =>
                        `<option value="${r}" ${r === data.role ? 'selected' : ''}>${capitalize(r)}</option>`
                    ).join('')}
                </select>
                <label style="display:block; font-size:0.8rem; color:var(--text-muted); margin-top:0.5rem;">System Prompt</label>
                <textarea style="width:100%; min-height:60px; background:var(--surface-2); border:1px solid var(--border); border-radius:6px; padding:0.4rem; color:var(--text); font-size:0.8rem; font-family:inherit; resize:vertical;"
                    placeholder="Custom system prompt..."
                    onchange="window._updateNodeData(${nodeId}, 'system_prompt', this.value)"
                >${data.system_prompt || ''}</textarea>
            `;
        } else if (data.type === 'tool') {
            html += `
                <label style="display:block; font-size:0.8rem; color:var(--text-muted); margin-top:0.5rem;">Tool</label>
                <select style="width:100%; background:var(--surface-2); border:1px solid var(--border); border-radius:6px; padding:0.4rem; color:var(--text); font-size:0.8rem;"
                    onchange="window._updateNodeData(${nodeId}, 'tool_name', this.value)">
                    <option value="calculator" ${data.tool_name === 'calculator' ? 'selected' : ''}>Calculator</option>
                    <option value="text_analyzer" ${data.tool_name === 'text_analyzer' ? 'selected' : ''}>Text Analyzer</option>
                </select>
            `;
        } else if (data.type === 'condition') {
            html += `
                <label style="display:block; font-size:0.8rem; color:var(--text-muted); margin-top:0.5rem;">Keyword</label>
                <input type="text" style="width:100%; background:var(--surface-2); border:1px solid var(--border); border-radius:6px; padding:0.4rem; color:var(--text); font-size:0.8rem;"
                    value="${data.condition || ''}"
                    onchange="window._updateNodeData(${nodeId}, 'condition', this.value)"
                    placeholder="e.g. 'error'">
            `;
        }

        configEl.innerHTML = html;
    }

    window._updateNodeData = (nodeId, key, value) => {
        const node = wfEditor.getNodeFromId(nodeId);
        node.data[key] = value;
        wfEditor.updateNodeDataFromId(nodeId, node.data);
    };

    // ── Save / Load / Clear ─────────────────────────────────

    document.getElementById('btn-save').addEventListener('click', async () => {
        const exportData = wfEditor.export();
        const name = document.getElementById('workflow-name').value || 'Untitled';
        const definition = buildDefinition(exportData);

        try {
            let resp;
            if (savedWorkflowId) {
                resp = await fetch('api/workflows/' + savedWorkflowId, {
                    method: 'PUT',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ name, definition }),
                });
            } else {
                resp = await fetch('api/workflows', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ name, definition }),
                });
            }
            const data = await resp.json();
            savedWorkflowId = data.id;
            showWfOutput([{ type: 'info', data: { message: `Saved "${name}" (${data.id.slice(0, 8)}...)` } }]);
        } catch (err) {
            showWfOutput([{ type: 'error', data: { message: err.message } }]);
        }
    });

    document.getElementById('btn-load').addEventListener('click', async () => {
        try {
            const resp = await fetch('api/workflows');
            const workflows = await resp.json();
            if (workflows.length === 0) {
                showWfOutput([{ type: 'info', data: { message: 'No saved workflows found' } }]);
                return;
            }
            const wf = workflows[0];
            savedWorkflowId = wf.id;
            document.getElementById('workflow-name').value = wf.name;
            wfEditor.clear();
            restoreFromDefinition(wf.definition, wfEditor, nodeTemplates);
            showWfOutput([{ type: 'info', data: { message: `Loaded "${wf.name}"` } }]);
        } catch (err) {
            showWfOutput([{ type: 'error', data: { message: err.message } }]);
        }
    });

    document.getElementById('btn-clear').addEventListener('click', () => {
        wfEditor.clear();
        savedWorkflowId = null;
        document.getElementById('workflow-name').value = 'My Workflow';
    });

    // ── Run workflow ────────────────────────────────────────

    document.getElementById('btn-run').addEventListener('click', async () => {
        const input = document.getElementById('run-input').value.trim();
        if (!input) { showWfOutput([{ type: 'error', data: { message: 'Enter input text first' } }]); return; }

        const exportData = wfEditor.export();
        const definition = buildDefinition(exportData);
        const runBtn = document.getElementById('btn-run');
        runBtn.disabled = true;
        runBtn.textContent = 'Running...';
        clearNodeStates(container);

        try {
            let workflowId = savedWorkflowId;
            if (!workflowId) {
                const saveResp = await fetch('api/workflows', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        name: document.getElementById('workflow-name').value || 'Untitled',
                        definition,
                    }),
                });
                const saveData = await saveResp.json();
                workflowId = saveData.id;
                savedWorkflowId = workflowId;
            } else {
                await fetch('api/workflows/' + workflowId, {
                    method: 'PUT',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ definition }),
                });
            }

            const resp = await fetch(`api/workflows/${workflowId}/run`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ input }),
            });
            const data = await resp.json();

            if (!resp.ok) {
                showWfOutput([{ type: 'error', data: { message: data.detail || 'Run failed' } }]);
            } else {
                (data.events || []).forEach(evt => highlightNode(evt, container));
                showWfOutput(data.events || []);
            }
        } catch (err) {
            showWfOutput([{ type: 'error', data: { message: err.message } }]);
        }

        runBtn.disabled = false;
        runBtn.textContent = 'Run';
    });
}

// ── Helpers ──────────────────────────────────────────────

function buildDefinition(drawflowExport) {
    const homeData = drawflowExport?.drawflow?.Home?.data || {};
    const nodes = [];
    const connections = [];

    for (const [id, node] of Object.entries(homeData)) {
        nodes.push({ id, type: node.data?.type || 'agent', config: node.data || {} });
        for (const outputGroup of Object.values(node.outputs || {})) {
            for (const conn of (outputGroup.connections || [])) {
                connections.push({ from: id, to: String(conn.node) });
            }
        }
    }
    return { nodes, connections };
}

function restoreFromDefinition(definition, editor, nodeTemplates) {
    const nodes = definition.nodes || [];
    const connections = definition.connections || [];
    const spacing = 220;

    nodes.forEach((n, i) => {
        const type = n.type || 'agent';
        let template;
        if (type === 'agent') template = nodeTemplates['agent-node'](n.config?.role || 'assistant');
        else if (type === 'tool') template = nodeTemplates['tool-node'](n.config?.tool_name || 'calculator');
        else if (type === 'condition') template = nodeTemplates['condition-node'];
        else if (type === 'input') template = nodeTemplates['input-node'];
        else if (type === 'output') template = nodeTemplates['output-node'];
        else template = nodeTemplates['input-node'];

        const nodeClass = type === 'agent' ? 'agent-node' :
                          type === 'tool' ? 'tool-node' :
                          type === 'condition' ? 'condition-node' :
                          type === 'input' ? 'input-node' : 'output-node';

        editor.addNode(
            nodeClass, template.inputs, template.outputs,
            50 + (i * spacing), 150, nodeClass,
            { ...n.config, type }, template.html
        );
    });

    connections.forEach(conn => {
        try {
            const fromIdx = nodes.findIndex(n => String(n.id) === String(conn.from));
            const toIdx = nodes.findIndex(n => String(n.id) === String(conn.to));
            if (fromIdx >= 0 && toIdx >= 0) {
                editor.addConnection(fromIdx + 1, toIdx + 1, 'output_1', 'input_1');
            }
        } catch (e) { /* skip */ }
    });
}

function highlightNode(event, container) {
    if (!event.node_id) return;
    const nodeEl = container.querySelector(`#node-${event.node_id}`);
    if (!nodeEl) return;
    nodeEl.classList.remove('running', 'completed', 'error');
    if (event.type === 'node_start') nodeEl.classList.add('running');
    else if (event.type === 'node_complete') nodeEl.classList.add('completed');
    else if (event.type === 'node_error') nodeEl.classList.add('error');
}

function clearNodeStates(container) {
    container.querySelectorAll('.drawflow-node').forEach(el => {
        el.classList.remove('running', 'completed', 'error');
    });
}

function showWfOutput(events) {
    const outputEl = document.getElementById('run-output');
    outputEl.innerHTML = '';
    events.forEach(evt => {
        const div = document.createElement('div');
        div.style.cssText = 'padding: 0.3rem 0; border-bottom: 1px solid var(--border); font-size: 0.75rem;';

        if (evt.type === 'node_start') {
            div.innerHTML = `<span style="color: var(--warning);">▶ Node ${evt.node_id} (${evt.node_type})</span>`;
        } else if (evt.type === 'node_complete') {
            div.innerHTML = `<span style="color: var(--success);">✓ Node ${evt.node_id}</span><br><span style="color: var(--text-muted);">${(evt.data?.output_preview || '').substring(0, 150)}</span>`;
        } else if (evt.type === 'node_error') {
            div.innerHTML = `<span style="color: var(--error);">✗ Node ${evt.node_id}: ${evt.data?.error || 'Error'}</span>`;
        } else if (evt.type === 'workflow_complete') {
            div.innerHTML = `<span style="color: var(--accent);">🏁 Complete</span><br><span style="color: var(--text);">${(evt.data?.final_output || '').substring(0, 300)}</span>`;
        } else if (evt.type === 'info') {
            div.innerHTML = `<span style="color: var(--accent);">ℹ ${evt.data?.message || ''}</span>`;
        } else if (evt.type === 'error') {
            div.innerHTML = `<span style="color: var(--error);">❌ ${evt.data?.message || ''}</span>`;
        }

        outputEl.appendChild(div);
    });
    outputEl.scrollTop = outputEl.scrollHeight;
}
