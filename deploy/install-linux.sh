#!/usr/bin/env bash
set -euo pipefail

INSTALL_DIR="/var/www/tizia"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ $EUID -ne 0 ]]; then
    echo "Execute como root: sudo bash deploy/install-linux.sh"
    exit 1
fi

apt-get update
apt-get install -y python3 python3-pip nginx curl unzip

install -d -m 0755 "$INSTALL_DIR"
cp -a "$SCRIPT_DIR"/. "$INSTALL_DIR"/
chown -R www-data:www-data "$INSTALL_DIR"

mkdir -p "$INSTALL_DIR/motor/runtime"
cd "$INSTALL_DIR/motor/runtime"
if [[ ! -x llama-server ]]; then
    ASSET_URL="$(python3 - <<'PY'
import json
import urllib.request
data = json.load(urllib.request.urlopen("https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=20", timeout=30))
for release in data:
    for asset in release.get("assets", []):
        name = asset["name"]
        if name.startswith("llama-") and "bin-ubuntu-x64.zip" in name:
            print(asset["browser_download_url"])
            raise SystemExit
raise SystemExit("Ubuntu llama.cpp asset not found")
PY
)"
    curl -L --fail --retry 5 "$ASSET_URL" -o llama.zip
    unzip -o llama.zip
    chmod +x llama-server llama-cli 2>/dev/null || true
fi

mkdir -p "$INSTALL_DIR/motor/models"
cd "$INSTALL_DIR/motor/models"
if [[ ! -f qwen2.5-1.5b-instruct-q4_k_m.gguf ]]; then
    curl -L --fail --retry 5 \
      "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf?download=true" \
      -o qwen2.5-1.5b-instruct-q4_k_m.gguf
fi

install -m 0644 "$SCRIPT_DIR/deploy/tizia-motor.service" /etc/systemd/system/tizia-motor.service
cp /etc/nginx/sites-available/default /etc/nginx/sites-available/default.tizia-backup 2>/dev/null || true
install -m 0644 "$SCRIPT_DIR/deploy/nginx-tizia.conf" /etc/nginx/sites-available/tizia
ln -sfn /etc/nginx/sites-available/tizia /etc/nginx/sites-enabled/tizia
rm -f /etc/nginx/sites-enabled/default

nginx -t
systemctl daemon-reload
systemctl enable --now tizia-motor
systemctl restart nginx

if command -v apache2ctl >/dev/null 2>&1; then
    a2enmod proxy proxy_http rewrite
    install -m 0644 "$SCRIPT_DIR/deploy/apache-tizia.conf" /etc/apache2/sites-available/tizia.conf
    ln -sfn /etc/apache2/sites-available/tizia.conf /etc/apache2/sites-enabled/tizia.conf
    rm -f /etc/apache2/sites-enabled/000-default.conf
    apache2ctl configtest
    systemctl restart apache2
fi

echo "TIZIA instalada em $INSTALL_DIR"
