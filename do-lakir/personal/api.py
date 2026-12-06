"""Stable programmatic boundary for the personalization layer.

The Go service is meant to own the HTTP surface, and the ingestion worker owns book
processing. This module is the seam between them and the personal layer: plain functions,
plus a JSON-in/JSON-out entry point so a Go process can call it as a subprocess without
depending on any Python ABI.

    python3 -m personal.api --request request.json
    echo '{"op":"chart.compute","ref":"me"}' | python3 -m personal.api

Operations:

    profile.upsert   {ref, birth:{date,time,tz|utc_offset,latitude,longitude}}
    profile.list     {}
    chart.compute    {ref, as_of?, recompute?}
    periods.now      {ref, as_of}
    ask              {ref, question, as_of?, tradition?, top?, llm?}
    coverage         {ref, as_of?}
    health           {}

Every operation answers with ``{"ok": true, ...}`` or ``{"ok": false, "error": ...}``.
Nothing raises across the boundary, because a caller that has to distinguish a Python
traceback from a refusal will eventually treat both as failure.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from calc import astro, chart as chart_module          # noqa: E402
from personal import bind as bind_module               # noqa: E402
from personal import context as context_module         # noqa: E402
from personal.store import PersonalStore               # noqa: E402
from pipeline import llm as llm_module                 # noqa: E402

ENGINE = chart_module.ENGINE
ENGINE_VERSION = chart_module.ENGINE_VERSION


class Service:
    def __init__(self, knowledge: str | Path = "knowledge",
                 db: str | Path = "knowledge/personal.sqlite3"):
        self.knowledge = Path(knowledge)
        self.store = PersonalStore(db)
        self.builder = context_module.ContextBuilder(self.knowledge, store=self.store)

    def close(self) -> None:
        self.store.close()

    def _profile(self, ref: str) -> dict:
        profile = self.store.profile_by_ref(ref)
        if not profile:
            raise ValueError(f"no profile with ref {ref!r}")
        return profile

    def profile_upsert(self, ref: str, birth: dict) -> dict:
        profile_id = self.store.upsert_profile(ref, birth)
        return {"profile_id": profile_id, "ref": ref}

    def profile_list(self) -> dict:
        return {"profiles": [
            {"ref": row["external_ref"], "id": row["id"], "date": row["birth_date"],
             "time": row["birth_time"], "tz": row["timezone"],
             "utc_offset": row["utc_offset"], "latitude": row["latitude"],
             "longitude": row["longitude"]}
            for row in self.store.list_profiles()
        ]}

    def chart_compute(self, ref: str, as_of: str | None = None,
                      recompute: bool = False) -> dict:
        profile = self._profile(ref)
        result = self.builder.chart_for(profile["id"], as_of=as_of, recompute=recompute)
        return {"chart": result["chart"], "source": result["source"],
                "note": result["note"], "engine": ENGINE, "engine_version": ENGINE_VERSION}

    def periods_now(self, ref: str, as_of: str) -> dict:
        profile = self._profile(ref)
        result = self.builder.chart_for(profile["id"])
        built = result["chart"]
        jd = _julian_day(as_of)
        current = chart_module.current_periods(built["dasha"], jd)
        return {"as_of": as_of, "current": current,
                "pratyantardasha": chart_module.pratyantardasha(built, jd)}

    def ask(self, ref: str, question: str, as_of: str | None = None,
            tradition: str = "vedic", top: int = context_module.MAX_EVIDENCE,
            llm: bool = False) -> dict:
        profile = self._profile(ref)
        result = self.builder.chart_for(profile["id"], as_of=as_of)
        pack = self.builder.build(result["chart"], question, tradition=tradition,
                                  as_of=as_of, top=top)
        answer = None
        note = None
        if llm and not pack.get("refused"):
            answer, note = self.builder.answer(pack)

        provider = None
        if answer:
            config = llm_module.provider_config()
            provider = f"{config['model']}@{config['base_url']}"
            if config["api_key"]:
                provider = provider.replace(config["api_key"], "***")

        self.store.record_query(
            profile["id"], result["chart_id"], question, as_of, tradition,
            pack.get("coverage", {}).get("verdicts", {}), pack.get("evidence", []),
            answer, provider,
        )
        return {"pack": pack, "answer": answer, "answer_note": note, "provider": provider,
                "chart_source": result["source"]}

    def coverage(self, ref: str, as_of: str | None = None) -> dict:
        profile = self._profile(ref)
        result = self.builder.chart_for(profile["id"], as_of=as_of)
        facts = chart_module.facts(result["chart"])
        frames = {"rasi": facts, "navamsa": chart_module.facts(result["chart"], "navamsa")}
        reports = []
        for _, binder in self.builder.binders:
            reports.extend(binder.bind_all(facts, frames))
        summary = bind_module.coverage(reports)
        by_kind: dict[str, dict[str, int]] = {}
        for report in reports:
            for condition in report["conditions"]:
                bucket = by_kind.setdefault(condition["kind"], {})
                bucket[condition["status"]] = bucket.get(condition["status"], 0) + 1
        return {"coverage": summary, "by_kind": by_kind}

    def health(self) -> dict:
        return {
            "engine": ENGINE,
            "engine_version": ENGINE_VERSION,
            "books": [name for name, _ in self.builder.binders],
            "rules_loaded": sum(len(binder.rules) for _, binder in self.builder.binders),
            "store": str(self.store.path),
            "profiles": len(self.store.list_profiles()),
            "llm_configured": llm_module.available(),
            "llm_model": llm_module.provider_config()["model"],
            "accuracy": {"sun_arcmin": 1, "moon_arcmin": 2, "planet_arcmin": 3},
        }


def _julian_day(as_of: str) -> float:
    from datetime import datetime, timezone

    moment = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
    if moment.tzinfo is not None:
        moment = moment.astimezone(timezone.utc).replace(tzinfo=None)
    return astro.julian_day(moment.year, moment.month, moment.day,
                            moment.hour + moment.minute / 60.0 + moment.second / 3600.0)


def run(request: dict, service: Service) -> dict:
    operation = (request.get("op") or "").strip()
    if not operation:
        return {"ok": False, "error": "request needs an 'op'"}

    handlers = {
        "profile.upsert": lambda: service.profile_upsert(request["ref"], request["birth"]),
        "profile.list": service.profile_list,
        "chart.compute": lambda: service.chart_compute(
            request["ref"], request.get("as_of"), bool(request.get("recompute"))),
        "periods.now": lambda: service.periods_now(request["ref"], request["as_of"]),
        "ask": lambda: service.ask(
            request["ref"], request.get("question", ""), request.get("as_of"),
            request.get("tradition", "vedic"),
            int(request.get("top", context_module.MAX_EVIDENCE)),
            bool(request.get("llm"))),
        "coverage": lambda: service.coverage(request["ref"], request.get("as_of")),
        "health": service.health,
    }
    handler = handlers.get(operation)
    if handler is None:
        return {"ok": False, "error": f"unknown op {operation!r}",
                "operations": sorted(handlers)}
    try:
        payload = handler()
    except KeyError as exc:
        return {"ok": False, "error": f"missing or unknown key: {exc}"}
    except (ValueError, TypeError, FileNotFoundError) as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    return {"ok": True, "op": operation, **payload}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--knowledge", default="knowledge")
    parser.add_argument("--db", default="knowledge/personal.sqlite3")
    parser.add_argument("--request", help="JSON request file; stdin if omitted")
    args = parser.parse_args(argv)

    raw = Path(args.request).read_text(encoding="utf-8") if args.request else sys.stdin.read()
    try:
        request = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"invalid JSON: {exc}"}))
        return 2

    with_context = Service(args.knowledge, args.db)
    try:
        response = run(request, with_context)
    finally:
        with_context.close()
    print(json.dumps(response, indent=1, ensure_ascii=False, default=str))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
