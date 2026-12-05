"""Tests for the personal store, the rule binder and the query-time context."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from calc import astro, chart
from personal import bind as bind_module
from personal import context as context_module
from personal.store import PersonalStore

KNOWLEDGE = Path(__file__).resolve().parent.parent / "knowledge" / "three-hundred-important-combinations"

BIRTH = {
    "date": "1990-05-14",
    "time": "14:30",
    "tz": "Asia/Kolkata",
    "latitude": 13.0827,
    "longitude": 80.2707,
}

PLANETS = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu")
SIGNS = chart.RASHIS


def facts_from_houses(house_of: dict) -> dict:
    """A synthetic fact set, so binder tests do not depend on a real ephemeris."""
    houses = {name: house_of.get(name, 1) for name in PLANETS}
    sign_of = {name: SIGNS[(houses[name] - 1) % 12] for name in PLANETS}
    relative = {}
    for first in PLANETS:
        for second in PLANETS:
            relative[f"{first}_from_{second}"] = (houses[first] - houses[second]) % 12 + 1
    occupants = {str(h): [n for n in PLANETS if houses[n] == h] for h in range(1, 13)}
    return {
        "lagna_rashi": SIGNS[0],
        "lagna_degree": 0.0,
        "moon_nakshatra": "Aśvinī",
        "moon_rashi": sign_of["Moon"],
        "house_of": houses,
        "occupants": occupants,
        "lord_of_house": {str(h): chart.RASHI_LORD[SIGNS[h - 1]] for h in range(1, 13)},
        "sign_of": sign_of,
        "relative_house": relative,
        "retrograde": {name: False for name in PLANETS},
        "dignity": {name: "neutral" for name in PLANETS},
        "combust": {name: False for name in ("Mars", "Mercury", "Jupiter", "Venus", "Saturn")},
        "panchanga": {},
        "dasha": {},
    }


def make_rule(name: str, definition: str, conditions: list[dict], **extra) -> dict:
    rule = {
        "rule_id": f"test-{name}",
        "yoga_no": 1,
        "name": name,
        "category": ["marriage"],
        "subjects": ["Venus"],
        "conditions": conditions,
        "definition": definition,
        "interpretation": {"result_text": "", "results": []},
        "exceptions": None,
        "remarks": "",
        "source": {"title": "test", "pdf_page": 1, "citation": "test - PDF p.1",
                   "definition_quote": definition},
        "extraction": {"confidence": 0.9},
    }
    rule.update(extra)
    return rule


class TestStore(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.store = PersonalStore(Path(self.directory.name) / "personal.sqlite3")
        self.profile_id = self.store.upsert_profile("me", BIRTH)

    def tearDown(self):
        self.store.close()
        self.directory.cleanup()

    def test_upsert_is_idempotent_on_ref(self):
        again = self.store.upsert_profile("me", BIRTH)
        self.assertEqual(again, self.profile_id)
        self.assertEqual(len(self.store.list_profiles()), 1)

    def test_chart_is_cached_and_reloaded(self):
        built = chart.build_chart(BIRTH)
        self.store.save_chart(self.profile_id, built)
        cached = self.store.get_chart(self.profile_id)
        self.assertEqual(cached["lagna"]["rashi"], built["lagna"]["rashi"])
        self.assertNotIn("__stale__", cached)

    def test_editing_the_birth_record_invalidates_the_cache(self):
        built = chart.build_chart(BIRTH)
        self.store.save_chart(self.profile_id, built)
        self.store.upsert_profile("me", {**BIRTH, "time": "09:15"})
        stale = self.store.get_chart(self.profile_id)
        self.assertTrue(stale.get("__stale__"))

    def test_periods_are_written(self):
        built = chart.build_chart(BIRTH)
        self.store.save_chart(self.profile_id, built)
        rows = self.store._conn.execute("SELECT COUNT(*) AS n FROM periods").fetchone()
        self.assertGreater(rows["n"], 20)

    def test_unknown_profile_is_an_error(self):
        with self.assertRaises(KeyError):
            self.store.birth_record("does-not-exist")

    def test_delete_profile_cascades(self):
        self.store.save_chart(self.profile_id, chart.build_chart(BIRTH))
        self.store.delete_profile(self.profile_id)
        rows = self.store._conn.execute("SELECT COUNT(*) AS n FROM charts").fetchone()
        self.assertEqual(rows["n"], 0)


class TestBinder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binder = bind_module.Binder(KNOWLEDGE)

    def test_placement_true_and_false(self):
        facts = facts_from_houses({"Saturn": 7})
        rule = make_rule("Probe", "Saturn in the 7th.",
                         [{"kind": "placement", "planet": "Saturn",
                           "location": {"type": "house", "house": 7},
                           "evidence": "Saturn in the 7th."}])
        self.assertEqual(self.binder.bind(rule, facts)["verdict"], "conditions_satisfied")

        facts = facts_from_houses({"Saturn": 3})
        self.assertEqual(self.binder.bind(rule, facts)["verdict"], "conditions_unmet")

    def test_relative_reference_is_recovered_from_the_quote(self):
        facts = facts_from_houses({"Moon": 1, "Venus": 12})
        rule = make_rule("Anapha-like", "Planets in the 12th from the Moon.",
                         [{"kind": "relative_placement", "offset": 12, "reference": "Moon",
                           "evidence": "Planets in the 12th from the Moon."}])
        self.assertEqual(self.binder.bind(rule, facts)["verdict"], "conditions_satisfied")

    def test_house_occupancy_honours_the_stated_exclusion(self):
        facts = facts_from_houses({"Sun": 1, "Moon": 3})
        rule = make_rule("Vesi-like", "Planets other than the Moon occupy the 2nd from the Sun.",
                         [{"kind": "house_occupancy", "house": 2,
                           "evidence": "Planets other than the Moon occupy the 2nd from the Sun."}])
        report = self.binder.bind(rule, facts)
        detail = report["conditions"][0]["detail"]
        self.assertIn("Sun", detail)
        self.assertNotIn("Moon", detail.replace("excluding Moon", ""))

    def test_second_planet_in_the_definition_demotes_the_verdict(self):
        facts = facts_from_houses({"Venus": 7})
        rule = make_rule("Two-planet yoga", "Venus and Sun should occupy the 7th house.",
                         [{"kind": "house_occupancy", "house": 7,
                           "evidence": "Venus and Sun should occupy the 7th house."}])
        report = self.binder.bind(rule, facts)
        self.assertEqual(report["verdict"], "conditions_partial")
        self.assertIn("Sun", report["reason"])
        self.assertIn("necessary, not sufficient", report["reason"])

    def test_excluded_planet_is_not_treated_as_untested(self):
        facts = facts_from_houses({"Saturn": 1, "Venus": 2})
        rule = make_rule("Exclusion yoga", "Planets other than Saturn occupy the 2nd house.",
                         [{"kind": "house_occupancy", "house": 2,
                           "evidence": "Planets other than Saturn occupy the 2nd house."}])
        report = self.binder.bind(rule, facts)
        self.assertEqual(report["verdict"], "conditions_satisfied")

    def test_statement_conditions_are_unevaluable_not_false(self):
        facts = facts_from_houses({})
        rule = make_rule("Prose yoga", "When there are no planets on both sides of the Moon.",
                         [{"kind": "statement", "text": "no planets on both sides",
                           "evidence": "no planets on both sides"}])
        report = self.binder.bind(rule, facts)
        self.assertEqual(report["verdict"], "unevaluable")
        self.assertEqual(report["conditions"][0]["status"], "unknown")

    def test_unknown_condition_blocks_a_satisfied_verdict(self):
        facts = facts_from_houses({"Saturn": 7})
        rule = make_rule("Mixed yoga", "Saturn in the 7th and something unsaid.",
                         [{"kind": "placement", "planet": "Saturn",
                           "location": {"type": "house", "house": 7},
                           "evidence": "Saturn in the 7th."},
                          {"kind": "not_a_real_kind", "evidence": "something unsaid"}])
        self.assertEqual(self.binder.bind(rule, facts)["verdict"], "conditions_partial")

    def test_rule_with_no_conditions_is_unevaluable(self):
        rule = make_rule("Empty yoga", "A rule the extractor could not structure.", [])
        self.assertEqual(self.binder.bind(rule, facts_from_houses({}))["verdict"], "unevaluable")

    def test_dignity_of_nodes_is_refused(self):
        facts = facts_from_houses({})
        facts["dignity"]["Rahu"] = "not_stated"
        rule = make_rule("Node dignity", "Rahu should be exalted.",
                         [{"kind": "dignity", "state": "exalted", "evidence": "Rahu should be exalted."}])
        report = self.binder.bind(rule, facts)
        self.assertEqual(report["conditions"][0]["status"], "unknown")

    def test_whole_corpus_binds_without_errors(self):
        facts = facts_from_houses(dict(zip(PLANETS, [1, 4, 7, 10, 2, 5, 8, 11, 3])))
        reports = self.binder.bind_all(facts)
        self.assertEqual(len(reports), 300)
        for report in reports:
            for condition in report["conditions"]:
                self.assertNotIn("binder error", condition["detail"])
            self.assertIn(report["verdict"],
                          ("conditions_satisfied", "conditions_partial",
                           "conditions_unmet", "unevaluable"))


class TestContext(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.store = PersonalStore(Path(cls.directory.name) / "personal.sqlite3")
        cls.profile_id = cls.store.upsert_profile("me", BIRTH)
        cls.builder = context_module.ContextBuilder(KNOWLEDGE.parent, store=cls.store)
        cls.result = cls.builder.chart_for(cls.profile_id)

    @classmethod
    def tearDownClass(cls):
        cls.store.close()
        cls.directory.cleanup()

    def test_chart_is_computed_then_served_from_cache(self):
        self.assertEqual(self.result["source"], "computed")
        self.assertEqual(self.builder.chart_for(self.profile_id)["source"], "cache")

    def test_stale_cache_is_recomputed_with_a_note(self):
        self.store.upsert_profile("me", {**BIRTH, "time": "06:00"})
        refreshed = self.builder.chart_for(self.profile_id)
        self.assertEqual(refreshed["source"], "computed")
        self.assertIn("stale", refreshed["note"])
        self.store.upsert_profile("me", BIRTH)

    def test_pack_carries_citations_and_coverage(self):
        pack = self.builder.build(self.result["chart"], "marriage")
        self.assertIn("coverage", pack)
        self.assertIn("binding_note", pack)
        self.assertGreater(sum(pack["coverage"]["verdicts"].values()), 0)
        for record in pack["evidence"]:
            self.assertTrue(record["citation"])
            self.assertTrue(record["n"] >= 1)

    def test_refused_tradition_explains_itself(self):
        pack = self.builder.build(self.result["chart"], "career", tradition="western")
        self.assertTrue(pack["refused"])
        self.assertIn("Western", pack["reason"])
        self.assertEqual(pack["evidence"], [])

    def test_transit_question_is_flagged_as_outside_the_corpus(self):
        built = chart.build_chart(BIRTH, as_of="2026-02-19T00:00:00Z")
        pack = self.builder.build(built, "what should I focus on this month?",
                                  as_of="2026-02-19T00:00:00Z")
        joined = " ".join(pack["limitations"]).lower()
        self.assertIn("transit", joined)
        self.assertTrue(pack["transits"])

    def test_unevaluable_rules_are_disclosed_not_hidden(self):
        pack = self.builder.build(self.result["chart"], "marriage")
        joined = " ".join(pack["limitations"])
        self.assertIn("could not be", joined)
        self.assertIn("not evidence that it is absent", joined)

    def test_answer_without_provider_returns_a_reason(self):
        pack = self.builder.build(self.result["chart"], "marriage")
        answer, note = self.builder.answer(pack)
        self.assertIsNone(answer)
        self.assertIn("LLM", note)

    def test_prompt_contains_the_evidence_and_the_warning(self):
        pack = self.builder.build(self.result["chart"], "marriage")
        messages = self.builder.prompt(pack)
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("Never introduce a rule", messages[0]["content"])
        self.assertIn("EVIDENCE", messages[1]["content"])
        self.assertIn("LIMITATIONS TO STATE", messages[1]["content"])

    def test_markdown_render_is_stable(self):
        pack = self.builder.build(self.result["chart"], "marriage")
        text = context_module.render_markdown(pack, answer_note="no provider")
        self.assertIn("## Chart", text)
        self.assertIn("## What the binder could and could not reach", text)


if __name__ == "__main__":
    unittest.main()
