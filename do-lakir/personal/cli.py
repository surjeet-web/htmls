"""Command line for the personalization and calculation layer.

    python3 personal/cli.py selfcheck
    python3 personal/cli.py profile-add --ref me --date 1990-05-14 --time 14:30 \
        --tz Asia/Kolkata --lat 13.0827 --lon 80.2707
    python3 personal/cli.py chart --ref me
    python3 personal/cli.py ask --ref me "What does the chart say about marriage?"
    python3 personal/cli.py coverage --ref me

The ``ask`` command prints the evidence pack by default. It only produces an interpreted
answer with ``--llm`` and a configured provider; otherwise the pack is the answer, which
is the honest outcome when no model is available.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from calc import chart as chart_module          # noqa: E402
from calc import selfcheck                     # noqa: E402
from calc import units                         # noqa: E402
from personal import bind as bind_module       # noqa: E402
from personal import context as context_module # noqa: E402
from personal.store import PersonalStore       # noqa: E402


def _store(args) -> PersonalStore:
    return PersonalStore(args.db)


def _resolve(store: PersonalStore, ref: str) -> dict:
    profile = store.profile_by_ref(ref)
    if not profile:
        raise SystemExit(f"no profile with ref {ref!r}; add one with profile-add")
    return profile


def command_profile_add(args) -> None:
    with _store(args) as store:
        profile_id = store.upsert_profile(args.ref, {
            "date": args.date, "time": args.time, "tz": args.tz,
            "utc_offset": args.utc_offset, "latitude": args.lat, "longitude": args.lon,
        })
        print(f"profile {args.ref} stored as {profile_id}")


def command_profile_list(args) -> None:
    with _store(args) as store:
        rows = store.list_profiles()
        if not rows:
            print("no profiles")
            return
        print(f"{'ref':20s} {'date':12s} {'time':8s} {'zone':18s} {'lat':>9s} {'lon':>10s}")
        for row in rows:
            zone = row["timezone"] or row["utc_offset"] or ""
            lat = "" if row["latitude"] is None else f"{row['latitude']:.4f}"
            lon = "" if row["longitude"] is None else f"{row['longitude']:.4f}"
            print(f"{row['external_ref']:20s} {row['birth_date']:12s} "
                  f"{(row['birth_time'] or ''):8s} {zone:18s} {lat:>9s} {lon:>10s}")


def command_chart(args) -> None:
    with _store(args) as store:
        profile = _resolve(store, args.ref)
        builder = context_module.ContextBuilder(args.knowledge, store=store)
        result = builder.chart_for(profile["id"], as_of=args.as_of, recompute=args.recompute)
        built = result["chart"]
        if args.json:
            print(json.dumps(built, indent=1, ensure_ascii=False))
            return
        print(f"engine {built['engine']} {built['engine_version']}  "
              f"({result['source']}{', ' + result['note'] if result['note'] else ''})")
        print(f"ayanāṁśa {built['ayanamsa']['model']} {built['ayanamsa']['deg']:.6f}°")
        print(f"lagna    {built['lagna']['rashi']} {built['lagna']['dms']} "
              f"({built['lagna']['nakshatra']} pada {built['lagna']['pada']})")
        print()
        print(f"{'planet':9s} {'sign':12s} {'deg':>12s} {'house':>5s}  {'nakshatra':20s} "
              f"{'pada':>4s} {'dignity':12s} flags")
        for name, position in built["positions"].items():
            flags = []
            if position.get("retrograde"):
                flags.append("retro")
            if position.get("combust"):
                flags.append("combust")
            print(f"{name:9s} {position['rashi']:12s} {position['dms']:>12s} "
                  f"{position['house']:5d}  {position['nakshatra']:20s} "
                  f"{position['pada']:4d} {position['dignity']:12s} {' '.join(flags)}")
        panchanga = built["panchanga"]
        print()
        print(f"vāra {panchanga['vara']['name']}, tithi {panchanga['tithi']['name']}, "
              f"yoga {panchanga['yoga']['name']}, karana {panchanga['karana']['index']}")
        dasha = built["dasha"]
        print(f"Vimśottarī balance {dasha['balance_years']} years of {dasha['nakshatra_lord']} "
              f"({dasha['nakshatra']})")
        for period in dasha["mahadasha"][:5]:
            print(f"  {period['lord']:8s} {period['start'][:10]} → {period['end'][:10]}")
        if built.get("transits"):
            current = built["transits"]["current_periods"]
            print(f"as of {built['transits']['as_of']}: mahādaśā {current['mahadasha']}, "
                  f"antardaśā {current['antardasha']}")
        warnings = built["accuracy"]["warnings"]
        if warnings:
            print()
            print(f"{len(warnings)} accuracy note(s):")
            for warning in warnings:
                print(f"  - {warning}")
        print()
        print(built["accuracy"]["statement"])


def command_ask(args) -> None:
    with _store(args) as store:
        profile = _resolve(store, args.ref)
        builder = context_module.ContextBuilder(args.knowledge, store=store)
        result = builder.chart_for(profile["id"], as_of=args.as_of, recompute=args.recompute)
        pack = builder.build(result["chart"], args.question, tradition=args.tradition,
                             as_of=args.as_of, top=args.top)

        answer = None
        note = None
        if args.llm and not pack.get("refused"):
            answer, note = builder.answer(pack)
        elif not pack.get("refused"):
            note = ("interpreted answer not requested (--llm) "
                    if not args.llm else None)

        if args.json:
            payload = dict(pack)
            payload["answer"] = answer
            payload["answer_note"] = note
            payload["chart_meta"] = {"source": result["source"], "note": result["note"]}
            print(json.dumps(payload, indent=1, ensure_ascii=False))
        else:
            print(context_module.render_markdown(pack, answer=answer, answer_note=note))

        store.record_query(profile["id"], result["chart_id"], args.question, args.as_of,
                           args.tradition, pack.get("coverage", {}).get("verdicts", {}),
                           pack.get("evidence", []), answer,
                           "llm" if answer else None)


def command_coverage(args) -> None:
    with _store(args) as store:
        profile = _resolve(store, args.ref)
        builder = context_module.ContextBuilder(args.knowledge, store=store)
        result = builder.chart_for(profile["id"], as_of=args.as_of)
        facts = chart_module.facts(result["chart"])
        frames = {"rasi": facts, "navamsa": chart_module.facts(result["chart"], "navamsa")}
        reports = []
        for _, binder in builder.binders:
            reports.extend(binder.bind_all(facts, frames))
        summary = bind_module.coverage(reports)
        print(json.dumps(summary, indent=1))
        print()
        by_kind: dict[str, dict[str, int]] = {}
        for report in reports:
            for condition in report["conditions"]:
                bucket = by_kind.setdefault(condition["kind"], {})
                bucket[condition["status"]] = bucket.get(condition["status"], 0) + 1
        print(f"{'kind':22s} {'true':>5s} {'false':>6s} {'unknown':>8s}")
        for kind in sorted(by_kind):
            row = by_kind[kind]
            print(f"{kind:22s} {row.get('true', 0):5d} {row.get('false', 0):6d} "
                  f"{row.get('unknown', 0):8d}")


def command_selfcheck(args) -> None:
    passed, total = selfcheck.run()
    raise SystemExit(0 if passed == total else 1)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", default="knowledge/personal.sqlite3",
                        help="SQLite file for the personal schema")
    parser.add_argument("--knowledge", default="knowledge",
                        help="directory containing one or more books with rules.json")
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("profile-add", help="create or update a birth profile")
    add.add_argument("--ref", required=True)
    add.add_argument("--date", required=True)
    add.add_argument("--time", default="12:00")
    add.add_argument("--tz")
    add.add_argument("--utc-offset")
    add.add_argument("--lat", type=float, required=True)
    add.add_argument("--lon", type=float, required=True)
    add.set_defaults(func=command_profile_add)

    listing = sub.add_parser("profile-list", help="list stored profiles")
    listing.set_defaults(func=command_profile_list)

    chart_cmd = sub.add_parser("chart", help="compute and show a chart")
    chart_cmd.add_argument("--ref", required=True)
    chart_cmd.add_argument("--as-of")
    chart_cmd.add_argument("--recompute", action="store_true")
    chart_cmd.add_argument("--json", action="store_true")
    chart_cmd.set_defaults(func=command_chart)

    ask = sub.add_parser("ask", help="assemble evidence for a question")
    ask.add_argument("--ref", required=True)
    ask.add_argument("question")
    ask.add_argument("--as-of")
    ask.add_argument("--tradition", default="vedic")
    ask.add_argument("--top", type=int, default=12)
    ask.add_argument("--recompute", action="store_true")
    ask.add_argument("--llm", action="store_true")
    ask.add_argument("--json", action="store_true")
    ask.set_defaults(func=command_ask)

    cov = sub.add_parser("coverage", help="report how much of the corpus the binder reached")
    cov.add_argument("--ref", required=True)
    cov.add_argument("--as-of")
    cov.set_defaults(func=command_coverage)

    check = sub.add_parser("selfcheck", help="run the calculation self-checks")
    check.set_defaults(func=command_selfcheck)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
