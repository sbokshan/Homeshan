#!/usr/bin/env bash
set -euo pipefail
source /home/homeshan/openwakeword-venv/bin/activate
exec python /home/homeshan/wakeword_listen.py "$@"
