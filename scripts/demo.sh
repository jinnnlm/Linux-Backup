#!/usr/bin/env bash
set -euo pipefail

if [[ "$(uname -s)" != "Linux" ]]; then
  printf '%s\n' 'Run this demo inside Kali Linux (not Git Bash on Windows).' >&2
  exit 1
fi
command -v rsync >/dev/null || { printf '%s\n' 'Install rsync first: sudo apt install rsync' >&2; exit 1; }
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
exec python3 "$PROJECT_DIR/scripts/demo_workflow.py" "$PROJECT_DIR"
