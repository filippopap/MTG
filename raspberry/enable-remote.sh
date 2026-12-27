#!/usr/bin/env bash
# Explicitly enable private tailnet access only. No router ports or Funnel.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Esegui con sudo."; exit 1; }
command -v tailscale >/dev/null || { echo "Installa Tailscale: https://tailscale.com/download/linux (Raspberry Pi OS), poi riesegui."; exit 1; }
systemctl enable --now tailscaled
tailscale up
dns="$(tailscale status --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')"
[[ "$dns" =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*\.ts\.net$ ]] || { echo "MagicDNS Tailscale non disponibile."; exit 1; }
# Avoid changing a node which already publishes services publicly.
if ! tailscale serve status --json | python3 -c 'import json,sys; c=json.load(sys.stdin); sys.exit(1 if any((c.get("AllowFunnel") or {}).values()) else 0)'; then
  echo "Configurazione Funnel pubblica rilevata o stato non verificabile: non abilito il server. Controlla tailscale funnel status." >&2
  exit 1
fi
conf=/etc/mtg-deck-studio/server.env
[[ -f "$conf" ]] || { echo "Installa prima MTG Deck Studio."; exit 1; }
# Restrict Host to loopback plus the exact private HTTPS DNS name.
sed -i '/^MTG_ALLOWED_HOSTS=/d' "$conf"
printf 'MTG_ALLOWED_HOSTS=localhost,127.0.0.1,%s\n' "$dns" >> "$conf"
chmod 0600 "$conf"
systemctl restart mtg-deck-studio
tailscale serve --bg 8000
tailscale serve status
echo "Apri https://$dns dai tuoi dispositivi collegati alla stessa tailnet."
echo "Non usare tailscale funnel e non inoltrare porte dal router."
