#!/usr/bin/env bash
set -Eeuo pipefail

# One-time host setup for direct 60s deployment.
# Run as ubuntu on the production server: bash deploy/bootstrap-server.sh

COMPOSE_DIR="/home/ubuntu/60s-docker"
DEPLOY_ROOT="/home/ubuntu/60s-site"
COMPOSE_FILE="$COMPOSE_DIR/docker-compose.yml"
NGINX_SITE="/etc/nginx/sites-available/60s.gbtgame.me"
NGINX_LINK="/etc/nginx/sites-enabled/60s.gbtgame.me"
CERT="/etc/nginx/ssl/gbtgame.crt"
KEY="/etc/nginx/ssl/gbtgame.key"

[[ -f "$COMPOSE_FILE" ]] || { echo "Missing $COMPOSE_FILE"; exit 1; }
docker inspect 60s-runner >/dev/null 2>&1 || { echo "Container 60s-runner is not running"; exit 1; }
[[ -f "$CERT" && -f "$KEY" ]] || { echo "Expected existing TLS certificate files were not found: $CERT / $KEY"; exit 1; }

if grep -RqsE 'server_name[[:space:]].*60s\.gbtgame\.me' /etc/nginx/sites-enabled /etc/nginx/conf.d 2>/dev/null; then
  echo "An Nginx vhost for 60s.gbtgame.me already exists. Inspect it and merge the root/proxy change manually; refusing to create a duplicate."
  exit 1
fi

RUNNER_UID="$(docker exec 60s-runner id -u runner)"
RUNNER_GID="$(docker exec 60s-runner id -g runner)"
sudo install -d -o "$RUNNER_UID" -g "$RUNNER_GID" -m 0755 "$DEPLOY_ROOT/releases"
printf '%s\n' '60s-server-deploy-v1' | sudo tee "$DEPLOY_ROOT/.60s-server-deploy-ready" >/dev/null
sudo chown "$RUNNER_UID:$RUNNER_GID" "$DEPLOY_ROOT/.60s-server-deploy-ready"
sudo chmod 0644 "$DEPLOY_ROOT/.60s-server-deploy-ready"

if ! grep -Fq "$DEPLOY_ROOT:/deploy" "$COMPOSE_FILE"; then
  sudo cp -a "$COMPOSE_FILE" "$COMPOSE_FILE.bak.$(date +%Y%m%d-%H%M%S)"
  sudo python3 - "$COMPOSE_FILE" "$DEPLOY_ROOT" <<'PY'
import sys
from pathlib import Path
compose = Path(sys.argv[1])
deploy_root = sys.argv[2]
text = compose.read_text()
marker = "      - runner_cache:/opt/hostedtoolcache"
if marker not in text:
    raise SystemExit("Could not find runner_cache volume entry; compose file left unchanged")
text = text.replace(marker, marker + f"\n      - {deploy_root}:/deploy", 1)
compose.write_text(text)
PY
fi

sudo systemctl stop 60s-runner.service || true
cd "$COMPOSE_DIR"
sudo docker compose up -d --no-build --force-recreate 60s-runner
sudo systemctl start 60s-runner.service

sudo tee "$NGINX_SITE" >/dev/null <<'NGINX'
server {
    listen 80;
    server_name 60s.gbtgame.me;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    server_name 60s.gbtgame.me;

    ssl_certificate /etc/nginx/ssl/gbtgame.crt;
    ssl_certificate_key /etc/nginx/ssl/gbtgame.key;
    ssl_protocols TLSv1.2 TLSv1.3;

    root /home/ubuntu/60s-site/current;
    index index.html;

    location / {
        try_files $uri $uri/ =404;
    }

    location ~* \.(?:css|js|webp|png|jpg|jpeg|svg|woff2?)$ {
        expires 7d;
        add_header Cache-Control "public, max-age=604800";
        try_files $uri =404;
    }

    location = /build-manifest.json {
        add_header Cache-Control "no-cache";
        try_files $uri =404;
    }
    location = /data-date.txt {
        add_header Cache-Control "no-cache";
        try_files $uri =404;
    }
}
NGINX

sudo ln -sfn "$NGINX_SITE" "$NGINX_LINK"
sudo nginx -t
sudo systemctl reload nginx

echo
echo "Server-side mount and Nginx vhost are prepared."
echo "Next: switch Cloudflare DNS for 60s.gbtgame.me to this server's public IP (proxied is fine), then merge the deployment PR."
echo "Do not merge before DNS points at this server; the workflow's final public SHA256 verification will otherwise check the old origin."
