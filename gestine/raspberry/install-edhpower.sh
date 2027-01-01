#!/usr/bin/env bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Esegui con sudo."; exit 1; }
[[ -x /opt/mtg-deck-studio/venv/bin/python ]] || { echo "Installa prima il server."; exit 1; }
apt-get update
apt-get install -y --no-install-recommends chromium
/opt/mtg-deck-studio/venv/bin/python -m pip install --only-binary=:all: playwright
conf=/etc/mtg-deck-studio/server.env
sed -i '/^EDHPOWER_CHROMIUM_PATH=/d' "$conf"
printf 'EDHPOWER_CHROMIUM_PATH=/usr/bin/chromium\n' >> "$conf"
systemctl restart mtg-deck-studio
echo "Componente opzionale installato. Sul Pi 3 il calcolo Chromium può eccedere la RAM; usa il desktop se necessario."
