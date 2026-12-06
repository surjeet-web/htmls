#!/usr/bin/env bash
set -euo pipefail

TRANSCRIPT="${1:?usage: run_claims.sh <transcript.md> <profile.json> [out-dir]}"
PROFILE="${2:?usage: run_claims.sh <transcript.md> <profile.json> [out-dir]}"
ROOT="$(cd "$(dirname "$0")" && pwd)"

cd "$ROOT"
OUT="${3:-knowledge/$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["book_id"])' "$PROFILE")}"

python3 pipeline/claim_extract.py --transcript "$TRANSCRIPT" --out "$OUT" --profile "$PROFILE"
