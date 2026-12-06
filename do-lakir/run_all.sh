#!/usr/bin/env bash
set -euo pipefail

TRANSCRIPT="${1:?usage: run_all.sh <transcript.md> [out-dir]}"
OUT="${2:-knowledge/three-hundred-important-combinations}"
ROOT="$(cd "$(dirname "$0")" && pwd)"

cd "$ROOT"
python3 pipeline/ingest.py --transcript "$TRANSCRIPT" --out "$OUT"
python3 pipeline/extract_rules.py --transcript "$TRANSCRIPT" --out "$OUT"
python3 pipeline/validate.py --knowledge "$OUT"
