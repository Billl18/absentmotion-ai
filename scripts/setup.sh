#!/usr/bin/env bash
set -e

mkdir -p scratch output

python3 -m pip install --user --no-cache-dir playwright pillow
python3 -m playwright install chromium || true

echo "SETUP_OK: AbsentMotion-AI ready."
