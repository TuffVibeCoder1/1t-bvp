#!/usr/bin/env bash
# 1TB-VP installer:  bash <(curl -Ls https://raw.githubusercontent.com/TuffVibeCoder1/1t-bvp/main/install.sh)
set -u
REPO="${TBVP_REPO:-https://github.com/TuffVibeCoder1/1t-bvp.git}"
if [ "$(id -u)" = 0 ]; then DIR="${TBVP_DIR:-/opt/1t-bvp}"; else DIR="${TBVP_DIR:-$HOME/1t-bvp}"; fi
# an earlier by-hand install is updated where it is, not installed twice
[ -z "${TBVP_DIR:-}" ] && [ -f "$HOME/1t-bvp/config.json" ] && DIR="$HOME/1t-bvp"
LOG="$(mktemp)"
if [ -t 1 ]; then C=$'\033[36m' G=$'\033[32m' R=$'\033[31m' B=$'\033[1m' D=$'\033[2m' N=$'\033[0m'; else C= G= R= B= D= N=; fi
STEPS=4 NOW=0

banner() {
  printf '\n%s╭──────────────────────────────────────────────╮%s\n' "$C" "$N"
  printf '%s│%s  ⚡ 1TB-VP installer                         %s│%s\n' "$C" "$B" "$N$C" "$N"
  printf '%s│%s  your server, your bots, your channels       %s│%s\n' "$C" "$D" "$N$C" "$N"
  printf '%s╰──────────────────────────────────────────────╯%s\n\n' "$C" "$N"
}

bar() {  # done out of STEPS, as a progress bar
  local filled=$(( $1 * 20 / STEPS )) i out=
  for ((i = 0; i < 20; i++)); do if ((i < filled)); then out+="█"; else out+="░"; fi; done
  printf '%s' "$out"
}

step() {  # step "name" command…
  local name="$1" frames='⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏' i=0 pid; shift
  "$@" >>"$LOG" 2>&1 &
  pid=$!
  if [ -t 1 ]; then
    while kill -0 "$pid" 2>/dev/null; do
      printf '\r  %s%s%s %s %3d%%  %s ' "$C" "${frames:i++%10:1}" "$N" "$(bar "$NOW")" $((NOW * 100 / STEPS)) "$name"
      sleep 0.1
    done
  fi
  if wait "$pid"; then
    NOW=$((NOW + 1))
    printf '\r\033[K  %s✔%s %s %3d%%  %s\n' "$G" "$N" "$(bar "$NOW")" $((NOW * 100 / STEPS)) "$name"
  else
    printf '\r\033[K  %s✘ %s failed%s\n\n' "$R" "$name" "$N"
    tail -n 15 "$LOG"
    printf '\nThe full log is in %s\n' "$LOG"
    exit 1
  fi
}

packages() {
  if command -v git >/dev/null && command -v python3 >/dev/null && python3 -c 'import venv, ensurepip' 2>/dev/null; then return 0; fi
  local sudo=
  if [ "$(id -u)" != 0 ]; then sudo="sudo -n"; fi
  if command -v apt-get >/dev/null; then $sudo apt-get update && $sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y git python3 python3-venv python3-pip
  elif command -v dnf >/dev/null; then $sudo dnf install -y git python3 python3-pip
  elif command -v yum >/dev/null; then $sudo yum install -y git python3 python3-pip
  elif command -v apk >/dev/null; then $sudo apk add git python3 py3-pip
  else echo "Install git and python3 (with venv) yourself, then run this again."; return 1
  fi
}

download() {
  if [ -d "$DIR/.git" ]; then git -C "$DIR" pull --ff-only; else git clone "$REPO" "$DIR"; fi
}

environment() {
  [ -x "$DIR/.venv/bin/pip" ] || python3 -m venv "$DIR/.venv"
}

libraries() {
  # psutil may have to be compiled on unusual machines
  "$DIR/.venv/bin/pip" install -q -r "$DIR/requirements.txt"
}

service() {
  [ "$(id -u)" = 0 ] && [ -d /run/systemd/system ] || return 0
  cat > /etc/systemd/system/t-bvp.service <<UNIT
[Unit]
Description=1TB-VP panel
After=network-online.target

[Service]
ExecStart=/bin/sh "$DIR/run.sh"
WorkingDirectory=$DIR
Restart=on-failure

[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload && systemctl enable t-bvp
}

banner
step "Installing what the server needs" packages
step "Downloading the panel" download
step "Preparing Python" environment
step "Installing libraries" libraries
service >>"$LOG" 2>&1 || echo "  (Could not set up start on boot; the panel still works.)"
# the questions read the keyboard even when this script arrived through a pipe
cd "$DIR" && .venv/bin/python manage.py install </dev/tty
