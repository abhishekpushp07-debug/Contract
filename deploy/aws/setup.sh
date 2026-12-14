#!/usr/bin/env bash
# Install or update the Contract archive website on a fresh Ubuntu 24.04 server
# (AWS Lightsail or EC2 in ap-south-1 Mumbai or ap-south-2 Hyderabad).
# Usage, as root:  DOMAIN=tenders.example.in REF=main bash setup.sh
#   DOMAIN  optional; with a domain pointed at this server Caddy gets HTTPS automatically
#   REF     git branch, tag or full commit to deploy (default: main)
set -euo pipefail

REPO="https://github.com/abhishekpushp07-debug/Contract.git"
REF="${REF:-main}"
DOMAIN="${DOMAIN:-}"
APP_DIR=/opt/contract
APP_USER=contract
PORT=3000

if [ "$(id -u)" -ne 0 ]; then echo "Run as root (sudo)." >&2; exit 1; fi

echo "== packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y ca-certificates curl git gnupg debian-keyring debian-archive-keyring apt-transport-https
if ! command -v node >/dev/null || [ "$(node -p 'process.versions.node.split(".")[0]')" -lt 22 ]; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
  apt-get install -y nodejs
fi
if ! command -v caddy >/dev/null; then
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -y
  apt-get install -y caddy
fi

echo "== swap (the Next.js build needs about 2 GB of memory)"
if [ "$(swapon --show --noheadings | wc -l)" -eq 0 ]; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "== code at $REF"
id "$APP_USER" >/dev/null 2>&1 || useradd --system --create-home --shell /usr/sbin/nologin "$APP_USER"
if [ ! -d "$APP_DIR/.git" ]; then
  git clone "$REPO" "$APP_DIR"
fi
git -C "$APP_DIR" fetch --tags origin
git -C "$APP_DIR" checkout --detach "origin/$REF" 2>/dev/null || git -C "$APP_DIR" checkout --detach "$REF"
chown -R "$APP_USER:$APP_USER" "$APP_DIR"
echo "deploying commit $(git -C "$APP_DIR" rev-parse HEAD)"

echo "== install and build"
sudo -u "$APP_USER" -H bash -c "cd $APP_DIR && npm ci --no-audit --no-fund && npm run build"

echo "== service"
cat > /etc/systemd/system/contract.service <<UNIT
[Unit]
Description=Contract archive website
After=network.target

[Service]
User=$APP_USER
WorkingDirectory=$APP_DIR
Environment=NODE_ENV=production
ExecStart=/usr/bin/npm start -- -H 127.0.0.1 -p $PORT
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable contract
systemctl restart contract

echo "== reverse proxy"
SITE="${DOMAIN:-:80}"
cat > /etc/caddy/Caddyfile <<CADDY
$SITE {
	encode zstd gzip
	reverse_proxy 127.0.0.1:$PORT
}
CADDY
systemctl reload caddy || systemctl restart caddy

echo "== health check"
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:$PORT/api/v1/tenders" -o /tmp/contract-health.json; then break; fi
  sleep 2
done
COUNT=$(node -e 'const r=require("/tmp/contract-health.json");const t=r.total??r.count??(r.results||r.tenders||r.items||[]).length;console.log(t)')
echo "archive invitations served: $COUNT (expected 18)"
echo "Open: ${DOMAIN:+https://$DOMAIN}${DOMAIN:-http://<server public IP>}"
