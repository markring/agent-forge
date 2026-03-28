class AgentWSClient {
    constructor(onEvent, onStatus) {
        this.ws = null;
        this.onEvent = onEvent;
        this.onStatus = onStatus;
    }

    connect() {
        const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
        this.ws = new WebSocket(`${protocol}//${location.host}/ws/agent`);
        this.ws.onopen = () => this.onStatus('connected');
        this.ws.onclose = () => this.onStatus('disconnected');
        this.ws.onerror = () => this.onStatus('error');
        this.ws.onmessage = (evt) => {
            try { this.onEvent(JSON.parse(evt.data)); } catch(e) { console.error('Parse error:', e); }
        };
    }

    send(input) {
        if (this.ws?.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify({ input }));
            return true;
        }
        return false;
    }

    disconnect() { if (this.ws) { this.ws.close(); this.ws = null; } }
}

class OrchWSClient {
    constructor(onEvent, onStatus) {
        this.ws = null;
        this.onEvent = onEvent;
        this.onStatus = onStatus;
    }

    connect() {
        const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
        this.ws = new WebSocket(`${protocol}//${location.host}/ws/orchestrate`);
        this.ws.onopen = () => this.onStatus('connected');
        this.ws.onclose = () => this.onStatus('disconnected');
        this.ws.onerror = () => this.onStatus('error');
        this.ws.onmessage = (evt) => {
            try { this.onEvent(JSON.parse(evt.data)); } catch(e) { console.error('Parse error:', e); }
        };
    }

    send(goal, mode) {
        if (this.ws?.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify({ goal, mode }));
            return true;
        }
        return false;
    }

    disconnect() { if (this.ws) { this.ws.close(); this.ws = null; } }
}

class TaskWSClient {
    constructor(onEvent, onStatus) {
        this.ws = null;
        this.onEvent = onEvent;
        this.onStatus = onStatus;
    }

    connect() {
        const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
        this.ws = new WebSocket(`${protocol}//${location.host}/ws/task`);
        this.ws.onopen = () => this.onStatus('connected');
        this.ws.onclose = () => this.onStatus('disconnected');
        this.ws.onerror = () => this.onStatus('error');
        this.ws.onmessage = (evt) => {
            try { this.onEvent(JSON.parse(evt.data)); } catch(e) { console.error('Parse error:', e); }
        };
    }

    send(goal) {
        if (this.ws?.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify({ goal }));
            return true;
        }
        return false;
    }

    disconnect() { if (this.ws) { this.ws.close(); this.ws = null; } }
}
