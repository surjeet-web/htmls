"""Run the council's deterministic auditor over a claims file, without a worker.

The `shape` auditor needs no model, so it can be run against a whole corpus outside any
workflow. This keeps one implementation of those rules: `pipeline/audit_all.py` shells out
to this script rather than re-deriving them.

    bash tools/uv.sh run --all-packages python tools/shape_audit.py claims.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

from worker.workflows.council import Claim, audit_shape


async def run(path: Path) -> int:
    payload = json.loads(path.read_text(encoding="utf-8"))
    claims = [Claim(**item) for item in payload["claims"]]
    findings = await audit_shape(claims)

    reasons = Counter(finding.reason.split(":")[0] for finding in findings)
    print(json.dumps({
        "claims": len(claims),
        "findings": len(findings),
        "by_reason": dict(reasons),
        "examples": [{"rule_id": f.rule_id, "reason": f.reason} for f in findings[:10]],
    }, indent=2))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("claims", type=Path)
    args = parser.parse_args()
    sys.exit(asyncio.run(run(args.claims)))


if __name__ == "__main__":
    main()
