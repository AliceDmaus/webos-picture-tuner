#!/usr/bin/env bash
# Installs the page as a service on Linux (Raspberry Pi OS, Debian, Ubuntu and others with systemd).
# Safe to run again. Usage: ./install.sh [--ip TV_ADDRESS] [--mac TV_MAC] [--name NAME] [--all] [--no-service]
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
DIR="$PWD"
NAME=webos-picture-tuner

setup_args=()
service=yes
while [ $# -gt 0 ]; do
  case "$1" in
    --ip|--mac|--name) setup_args+=("$1" "${2:?$1 needs a value}"); shift 2 ;;
    --all) setup_args+=("$1"); shift ;;
    --no-service) service=no; shift ;;
    *) echo "usage: ./install.sh [--ip TV_ADDRESS] [--mac TV_MAC] [--name NAME] [--all] [--no-service]"; exit 1 ;;
  esac
done
if [ "$(id -u)" = 0 ] && [ -n "${SUDO_USER:-}" ]; then
  echo "Run this without sudo: it asks for it only to install the service."; exit 1
fi

command -v python3 >/dev/null || { echo "Python 3.9 or newer is needed: sudo apt install python3 python3-venv"; exit 1; }
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || { echo "Python 3.9 or newer is needed."; exit 1; }
if [ ! -x .venv/bin/pip ]; then
  rm -rf .venv
  python3 -m venv .venv || { echo "Install the venv module first: sudo apt install python3-venv"; exit 1; }
fi
.venv/bin/pip install --quiet --disable-pip-version-check -r requirements.txt

has_tv() { .venv/bin/python -c 'from tuner import config; config.load()' 2>/dev/null; }
if [ ${#setup_args[@]} -gt 0 ] || ! has_tv; then
  .venv/bin/python -m tuner setup ${setup_args[@]+"${setup_args[@]}"}
fi

[ "$service" = yes ] || { echo "Start it with: .venv/bin/python -m tuner"; exit 0; }
SUDO=sudo; [ "$(id -u)" = 0 ] && SUDO=
sed -e "s|@USER@|$(id -un)|" -e "s|@DIR@|$DIR|g" packaging/$NAME.service | $SUDO tee /etc/systemd/system/$NAME.service >/dev/null
$SUDO systemctl daemon-reload
$SUDO systemctl enable --quiet $NAME
$SUDO systemctl restart $NAME
port=$(.venv/bin/python -c 'from tuner import config; print(config.load()["port"])')
sleep 1
systemctl is-active --quiet $NAME || { echo "The service did not start. See: journalctl -u $NAME"; exit 1; }
# The address other devices see. "hostname -I" may list Docker's own network first.
address=$(ip -4 route get 192.0.2.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p')
echo "Running. Open http://${address:-$(hostname -I | awk '{print $1}')}:$port on your phone."
