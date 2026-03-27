class AgentWSClient {
    constructor(onEvent, onStatus) {
        this.ws = null;
        this.onEvent = onEvent;
        this.onStatus = onStatus;
    }

    connect() {
        const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${location.host}${location.pathname.replace(/\/$/, '')}/ws/agent`;
        this.ws = new WebSocket(wsUrl);

        this.ws.onopen = () => this.onStatus('connected');
        this.ws.onclose = () => this.onStatus('disconnected');
        this.ws.onerror = () => this.onStatus('error');

        this.ws.onmessage = (evt) => {
            try {
                const event = JSON.parse(evt.data);
                this.onEvent(event);
            } catch (e) {
                console.error('Failed to parse event:', e);
            }
        };
    }

    send(input) {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify({ input }));
            return true;
        }
        return false;
    }

    disconnect() {
        if (this.ws) {
            this.ws.close();
            this.ws = null;
        }
    }
}
