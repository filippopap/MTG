#!/usr/bin/env bash
# Native install/upgrade. Run on Raspberry Pi OS Lite 64-bit as administrator.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Esegui: sudo bash gestione/raspberry/install.sh"; exit 1; }
[[ -d /run/systemd/system ]] || { echo "Serve un Linux avviato con systemd."; exit 1; }
SRC="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
APP=/opt/mtg-deck-studio
DATA=/var/lib/mtg-deck-studio
CONF=/etc/mtg-deck-studio
[[ -f "$SRC/web_dist/index.html" && -f "$SRC/../verified.json" ]] || { echo "Usa la cartella app di una release verificata dal supervisore (bundle non versionato)."; exit 1; }
if [[ "$(uname -m)" == armv7l ]]; then echo "Usa Raspberry Pi OS Lite 64-bit (aarch64) per le dipendenze Python."; exit 1; fi
apt-get update
apt-get install -y --no-install-recommends python3 python3-venv python3-tk ca-certificates fonts-dejavu-core curl
id mtgstudio >/dev/null 2>&1 || useradd --system --user-group --home-dir "$DATA" --shell /usr/sbin/nologin mtgstudio
install -d -m 0755 "$APP/releases"
install -d -o mtgstudio -g mtgstudio -m 0700 "$DATA"
install -d -m 0750 "$CONF"
if [[ ! -e "$CONF/server.env" ]]; then
  install -m 0600 /dev/null "$CONF/server.env"
  cat > "$CONF/server.env" <<'ENV'
MTG_DATA_DIR=/var/lib/mtg-deck-studio
MTG_ALLOWED_HOSTS=localhost,127.0.0.1
MTG_EDHREC_ENABLED=1
MTG_ALLOW_GUESTS=0
MTG_ALLOW_REGISTRATION=0
# SCRYCHECK_API_KEY=
# OTTERLY_API_KEY=
ENV
fi
# Install dependencies before stopping a working previous release.
python3 -m venv "$APP/venv"
"$APP/venv/bin/python" -m pip install --only-binary=:all: --disable-pip-version-check -r "$SRC/requirements.txt" -r "$SRC/requirements-web.txt"
version="$("$APP/venv/bin/python" -c 'import runpy,sys; print(runpy.run_path(sys.argv[1])["VERSION"])' "$SRC/core/version.py")"
release="$(mktemp -d "$APP/releases/$version.XXXXXXXX")"
chmod 0755 "$release"
tar -C "$SRC" --exclude=node_modules --exclude=__pycache__ --exclude=.angular --exclude=.git -cf - . | tar -C "$release" -xf -
chmod -R a+rX "$release"
# Password is created interactively, never stored in scripts or process args.
if [[ ! -s "$DATA/web_auth.json" ]]; then
  runuser -u mtgstudio -- "$APP/venv/bin/python" "$release/web_server.py" --profile server-lite --data-dir "$DATA" --init-only
fi
if [[ -f "$DATA/studio.sqlite3" ]]; then
  runuser -u mtgstudio -- "$APP/venv/bin/python" "$release/server_admin.py" --data-dir "$DATA" backup --keep 7
fi
systemctl stop mtg-deck-studio.service 2>/dev/null || true
# Keep previous release on disk; switch atomically.
ln -sfn "$release" "$APP/current.new"
mv -Tf "$APP/current.new" "$APP/current"
install -m 0644 "$SRC/gestione/raspberry/mtg-deck-studio.service" /etc/systemd/system/
install -m 0644 "$SRC/gestione/raspberry/mtg-deck-studio-maintenance.service" /etc/systemd/system/
install -m 0644 "$SRC/gestione/raspberry/mtg-deck-studio-maintenance.timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now mtg-deck-studio.service mtg-deck-studio-maintenance.timer
for _ in {1..20}; do
  if curl -fsS --max-time 2 http://127.0.0.1:8000/healthz >/dev/null; then
    echo "Installazione completata: $version. Servizio locale in esecuzione."
    echo "Per accesso remoto: sudo bash $APP/current/gestione/raspberry/enable-remote.sh"
    exit 0
  fi
  sleep 2
done
echo "Verifica fallita. Consulta: journalctl -u mtg-deck-studio -n 100 --no-pager" >&2
exit 1
