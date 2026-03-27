# Agent Forge Deployment Guide

Deploy Agent Forge as a reverse-proxied FastAPI app behind nginx, hosted at `ringworks.io/agent-forge`.

## Prerequisites

- Python 3.11+
- git
- nginx (already serving the Ringworks .NET site)
- systemd

## Server Setup

### 1. Clone and install

```bash
sudo git clone <repo-url> /opt/agent-forge
cd /opt/agent-forge
sudo python3 -m venv venv
sudo ./venv/bin/pip install -r requirements.txt
```

### 2. Configure environment

```bash
sudo cp .env.example .env
sudo nano .env  # Fill in API keys and secrets
```

### 3. Set ownership

```bash
sudo chown -R www-data:www-data /opt/agent-forge
```

The SQLite database initializes automatically on first startup.

## systemd Service

Create `/etc/systemd/system/agent-forge.service`:

```ini
[Unit]
Description=Agent Forge - Agentic Workflow Platform
After=network.target

[Service]
Type=simple
User=www-data
Group=www-data
WorkingDirectory=/opt/agent-forge
Environment=PATH=/opt/agent-forge/venv/bin:/usr/bin
EnvironmentFile=/opt/agent-forge/.env
ExecStart=/opt/agent-forge/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8100
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

## nginx Configuration

Add this location block to the existing Ringworks site config (e.g., `/etc/nginx/sites-available/ringworks.io`):

```nginx
location /agent-forge/ {
    proxy_pass http://127.0.0.1:8100/;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;

    # WebSocket support
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_read_timeout 86400;
}
```

## Start the Service

```bash
sudo systemctl daemon-reload
sudo systemctl enable agent-forge
sudo systemctl start agent-forge
sudo nginx -t && sudo systemctl reload nginx
```

Verify it's running:

```bash
sudo systemctl status agent-forge
curl -s http://127.0.0.1:8100/docs  # Should return the FastAPI OpenAPI page
curl -s https://ringworks.io/agent-forge/docs  # Should return the same via nginx
```

## Updating

```bash
cd /opt/agent-forge
sudo -u www-data git pull
sudo -u www-data ./venv/bin/pip install -r requirements.txt
sudo systemctl restart agent-forge
```

## Troubleshooting

**Service won't start / port 8100 in use**

```bash
sudo ss -tlnp | grep 8100  # Find what's using the port
sudo systemctl restart agent-forge
```

Change the port in both the service file `ExecStart` and the nginx `proxy_pass` if 8100 conflicts.

**Permission errors on DB or .env**

```bash
sudo chown -R www-data:www-data /opt/agent-forge
sudo chmod 600 /opt/agent-forge/.env
```

**502 Bad Gateway from nginx**

The service is not running. Check logs:

```bash
sudo journalctl -u agent-forge -n 50 --no-pager
```

**WebSocket not connecting**

- Confirm the `Upgrade` and `Connection` headers are in the nginx config (see above).
- Check that `proxy_read_timeout` is set high enough (86400 = 24h).
- If behind Cloudflare or another CDN, enable WebSocket support in their dashboard.

**View application logs**

```bash
sudo journalctl -u agent-forge -f  # Follow live logs
```
