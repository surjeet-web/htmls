"""Personal store: birth records, calculated charts and dasha periods.

Deliberately separate from the knowledge database. A chart is a *computed* artefact with
an engine version and an input hash; it is never merged into a rule record and it never
learns from one. Query-time joins happen in ``personal/context.py``, in memory.

Charts are cached against ``(profile, tradition, engine)`` plus a hash of the inputs, so
editing a birth record invalidates the cached chart instead of silently reusing a stale
one — the failure mode that makes personalisation untrustworthy.

Backed by SQLite through ``schema/personal_sqlite.sql``, which mirrors the ``personal``
schema in ``schema/schema.sql`` column for column.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

DDL_PATH = Path(__file__).resolve().parent.parent / "schema" / "personal_sqlite.sql"

BIRTH_FIELDS = ("date", "time", "tz", "utc_offset", "latitude", "longitude")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def input_hash(birth: dict, engine_version: str) -> str:
    payload = {field: birth.get(field) for field in BIRTH_FIELDS}
    payload["engine_version"] = engine_version
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()


class PersonalStore:
    def __init__(self, path: str | Path = "knowledge/personal.sqlite3"):
        self.path = Path(path)
        if self.path.parent and str(self.path.parent) not in ("", "."):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path))
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(DDL_PATH.read_text(encoding="utf-8"))
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "PersonalStore":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def upsert_profile(self, external_ref: str, birth: dict) -> str:
        now = _now()
        row = self._conn.execute(
            "SELECT id FROM profiles WHERE external_ref = ?", (external_ref,)
        ).fetchone()
        values = (
            str(birth.get("date")),
            birth.get("time"),
            birth.get("tz"),
            None if birth.get("utc_offset") is None else str(birth.get("utc_offset")),
            birth.get("latitude"),
            birth.get("longitude"),
        )
        if row:
            profile_id = row["id"]
            self._conn.execute(
                "UPDATE profiles SET birth_date=?, birth_time=?, timezone=?, utc_offset=?, "
                "latitude=?, longitude=?, updated_at=? WHERE id=?",
                values + (now, profile_id),
            )
        else:
            profile_id = str(uuid.uuid4())
            self._conn.execute(
                "INSERT INTO profiles (birth_date, birth_time, timezone, utc_offset, "
                "latitude, longitude, id, external_ref, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                values + (profile_id, external_ref, now, now),
            )
        self._conn.commit()
        return profile_id

    def profile(self, profile_id: str) -> dict | None:
        row = self._conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        return dict(row) if row else None

    def profile_by_ref(self, external_ref: str) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM profiles WHERE external_ref = ?", (external_ref,)
        ).fetchone()
        return dict(row) if row else None

    def list_profiles(self) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM profiles ORDER BY created_at").fetchall()
        return [dict(r) for r in rows]

    def delete_profile(self, profile_id: str) -> None:
        self._conn.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
        self._conn.commit()

    def birth_record(self, profile_id: str) -> dict:
        profile = self.profile(profile_id)
        if not profile:
            raise KeyError(f"unknown profile {profile_id!r}")
        return {
            "date": profile["birth_date"],
            "time": profile["birth_time"] or "12:00",
            "tz": profile["timezone"],
            "utc_offset": profile["utc_offset"],
            "latitude": profile["latitude"],
            "longitude": profile["longitude"],
        }

    def save_chart(self, profile_id: str, chart: dict, tradition: str = "vedic") -> str:
        engine = chart["engine"]
        version = chart.get("engine_version")
        digest = input_hash(self.birth_record(profile_id), version or "")
        payload = json.dumps(chart, ensure_ascii=False, sort_keys=True)

        row = self._conn.execute(
            "SELECT id, input_hash FROM charts WHERE profile_id=? AND tradition=? AND engine=?",
            (profile_id, tradition, engine),
        ).fetchone()
        chart_id = row["id"] if row else str(uuid.uuid4())

        self._conn.execute(
            "INSERT INTO charts (id, profile_id, tradition, engine, engine_version, input_hash, "
            "payload, computed_at) VALUES (?,?,?,?,?,?,?,?) "
            "ON CONFLICT(profile_id, tradition, engine) DO UPDATE SET "
            "engine_version=excluded.engine_version, input_hash=excluded.input_hash, "
            "payload=excluded.payload, computed_at=excluded.computed_at",
            (chart_id, profile_id, tradition, engine, version, digest, payload, _now()),
        )
        self._conn.commit()
        self.save_periods(profile_id, chart_id, chart)
        return chart_id

    def save_periods(self, profile_id: str, chart_id: str, chart: dict) -> int:
        dasha = chart.get("dasha") or {}
        self._conn.execute("DELETE FROM periods WHERE profile_id=? AND chart_id=?",
                           (profile_id, chart_id))
        rows = []
        for index, period in enumerate(dasha.get("mahadasha") or []):
            rows.append((
                str(uuid.uuid4()), profile_id, chart_id, "vimsottari",
                f"mahadasha:{period['lord']}", period.get("start"), period.get("end"),
                json.dumps(period, ensure_ascii=False),
            ))
            for antar in period.get("antardasha") or []:
                rows.append((
                    str(uuid.uuid4()), profile_id, chart_id, "vimsottari",
                    f"antardasha:{period['lord']}/{antar['lord']}",
                    antar.get("start"), antar.get("end"),
                    json.dumps(antar, ensure_ascii=False),
                ))
            if index > 3:
                break
        self._conn.executemany(
            "INSERT INTO periods (id, profile_id, chart_id, system, label, starts_at, ends_at, "
            "payload) VALUES (?,?,?,?,?,?,?,?)", rows,
        )
        self._conn.commit()
        return len(rows)

    def get_chart(self, profile_id: str, tradition: str = "vedic") -> dict | None:
        """Return the cached chart, but only if its inputs still match the profile."""
        row = self._conn.execute(
            "SELECT * FROM charts WHERE profile_id=? AND tradition=? ORDER BY computed_at DESC",
            (profile_id, tradition),
        ).fetchone()
        if not row:
            return None
        expected = input_hash(self.birth_record(profile_id), row["engine_version"] or "")
        if row["input_hash"] != expected:
            return {"__stale__": True, "computed_at": row["computed_at"],
                    "stored_hash": row["input_hash"], "expected_hash": expected}
        return json.loads(row["payload"])

    def record_query(self, profile_id: str, chart_id: str | None, question: str,
                     as_of: str | None, tradition: str, verdicts: dict,
                     evidence: list, answer: str | None, provider: str | None) -> str:
        query_id = str(uuid.uuid4())
        self._conn.execute(
            "INSERT INTO queries (id, profile_id, chart_id, question, as_of, tradition, verdicts, "
            "evidence, answer, provider, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (query_id, profile_id, chart_id, question, as_of, tradition,
             json.dumps(verdicts, ensure_ascii=False),
             json.dumps(evidence, ensure_ascii=False), answer, provider, _now()),
        )
        self._conn.commit()
        return query_id

    def queries(self, profile_id: str, limit: int = 20) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM queries WHERE profile_id=? ORDER BY created_at DESC LIMIT ?",
            (profile_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]
