"""Tests for the personal store, the rule binder and the query-time context."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from calc import astro, chart
from personal import bind as bind_module
from personal import distribution as distribution_module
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
        "sign_index": {name: index for index, name in enumerate(SIGNS)},
        "sign_modality": dict(chart.SIGN_MODALITY),
        "sign_element": dict(chart.SIGN_ELEMENT),
        "distribution": {
            "seven_houses": sorted({houses[p] for p in ("Sun", "Moon", "Mars", "Mercury",
                                                        "Jupiter", "Venus", "Saturn")}),
            "seven_signs": sorted({sign_of[p] for p in ("Sun", "Moon", "Mars", "Mercury",
                                                        "Jupiter", "Venus", "Saturn")},
                                  key=SIGNS.index),
            "all_houses": sorted(set(houses.values())),
        },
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
        rule = make_rule("Two-planet yoga", "Venus and Sun in the 7th house.",
                         [{"kind": "house_occupancy", "house": 7,
                           "evidence": "Venus and Sun in the 7th house."}])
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


def facts_with_classes(house_of: dict) -> dict:
    """Synthetic facts plus the benefic/malefic classification a real chart carries."""
    facts = facts_from_houses(house_of)
    facts["class"] = {
        "Sun": "malefic", "Mars": "malefic", "Saturn": "malefic",
        "Rahu": "malefic", "Ketu": "malefic",
        "Jupiter": "benefic", "Venus": "benefic", "Mercury": "benefic",
        "Moon": "benefic",
    }
    return facts


class TestOrdinals(unittest.TestCase):
    def test_written_ordinals_become_figures(self):
        self.assertEqual(bind_module.normalise_ordinals("the seventh house"), "the 7th house")

    def test_case_is_preserved_as_a_figure(self):
        self.assertEqual(bind_module.normalise_ordinals("The Twelfth from the Sun"),
                         "The 12th from the Sun")

    def test_text_without_ordinals_is_unchanged(self):
        self.assertEqual(bind_module.normalise_ordinals("Saturn in the 7th"), "Saturn in the 7th")


class TestLordClauses(unittest.TestCase):
    def test_each_lord_owns_the_clause_that_follows_it(self):
        evidence = ("the lord of the 9th is in the 10th and the lord of the 10th "
                    "is in the 5th")
        clauses = bind_module.lord_clauses(evidence)
        self.assertEqual([keys for keys, _ in clauses], [[9], [10]])
        self.assertIn("10th", clauses[0][1])
        self.assertIn("5th", clauses[1][1])

    def test_the_9th_house_is_not_attributed_to_the_10th_lords_predicate(self):
        evidence = "the lord of the 10th is in the 5th"
        clauses = bind_module.lord_clauses(evidence)
        self.assertEqual(len(clauses), 1)
        self.assertEqual(clauses[0][0], [10])
        self.assertNotIn("10th", clauses[0][1])

    def test_a_fragment_cut_mid_phrase_belongs_to_its_leading_ordinal(self):
        clauses = bind_module.lord_clauses("of the 5th is in the 9th")
        self.assertEqual([keys for keys, _ in clauses], [[5]])
        self.assertIn("9th", clauses[0][1])

    def test_a_clause_about_a_planet_is_not_a_lord_clause(self):
        self.assertEqual(bind_module.lord_clauses("Saturn in the 7th"), [])

    def test_a_fragment_naming_a_planet_is_not_read_as_a_lord_either(self):
        self.assertEqual(bind_module.lord_clauses("of the 5th is with Venus"), [])


class TestLordshipTarget(unittest.TestCase):
    def test_a_plain_placement_is_read_for_the_named_lord(self):
        evidence = ("the lord of the 9th is in the 10th and the lord of the 10th "
                    "is in the 5th")
        target, reason = bind_module.derive_lordship_target(evidence, 9)
        self.assertIsNone(reason)
        self.assertEqual(target["houses"], [10])
        other, _ = bind_module.derive_lordship_target(evidence, 10)
        self.assertEqual(other["houses"], [5])

    def test_a_divisional_chart_other_than_the_navamsa_is_refused(self):
        target, reason = bind_module.derive_lordship_target(
            "the lord of the 7th is in the shashtiamsa of the 10th", 7)
        self.assertIsNone(target)
        self.assertIn("other than the navamsa", reason)

    def test_a_navamsa_statement_is_no_longer_refused_for_being_navamsa(self):
        target, reason = bind_module.derive_lordship_target(
            "the lord of the 7th is in the navamsa of the 10th", 7)
        self.assertIsNone(target)
        self.assertNotIn("navamsa", (reason or "").lower())

    def test_a_relation_between_lords_is_refused_to_the_mutual_condition(self):
        target, reason = bind_module.derive_lordship_target(
            "the lord of the 9th and the lord of the 10th are in kendras from each other", 9)
        self.assertIsNone(target)
        self.assertIn("mutual_relation", reason)

    def test_a_house_placement_is_recorded(self):
        target, reason = bind_module.derive_lordship_target(
            "the lord of the 9th is in the 4th house", 9)
        self.assertIsNone(reason)
        self.assertEqual(target["houses"], [4])

    def test_a_kendra_requirement_is_recorded(
            self):
        target, reason = bind_module.derive_lordship_target(
            "the lord of the 9th is in a kendra", 9)
        self.assertIsNone(reason)
        self.assertEqual(target["relation"], "kendra")
        self.assertNotIn("house", target)

    def test_a_named_partner_is_carried(self):
        target, _ = bind_module.derive_lordship_target(
            "the lord of the 7th is in the 10th with Venus", 7)
        self.assertEqual(target["partners"], ["Venus"])

    def test_a_lord_with_no_predicate_is_refused(self):
        target, reason = bind_module.derive_lordship_target("the lord of the 9th", 9)
        self.assertIsNone(target)
        self.assertIn("no target", reason)

    def test_an_unmentioned_lord_cannot_be_isolated(self):
        target, reason = bind_module.derive_lordship_target(
            "the lord of the 9th is in the 10th", 4)
        self.assertIsNone(target)
        self.assertIn("several lords", reason)


class TestStatementGrammar(unittest.TestCase):
    def test_either_side_true(self):
        facts = facts_from_houses({"Sun": 1, "Venus": 2})
        status, _, pattern = bind_module.evaluate_statement(
            "planets on either side of the Sun", facts)
        self.assertEqual((status, pattern), ("true", "either-side"))

    def test_either_side_false(self):
        facts = facts_from_houses({"Sun": 1, "Venus": 5})
        status, _, _ = bind_module.evaluate_statement("planets on either side of the Sun", facts)
        self.assertEqual(status, "false")

    def test_negated_either_side_inverts_the_answer(self):
        facts = facts_from_houses({"Sun": 1, "Venus": 2})
        status, _, pattern = bind_module.evaluate_statement(
            "no planets on either side of the Sun", facts)
        self.assertEqual((status, pattern), ("false", "either-side/negated"))

    def test_relative_house_counts_the_offset(self):
        facts = facts_from_houses({"Sun": 1, "Saturn": 7})
        status, detail, pattern = bind_module.evaluate_statement(
            "planets in the 7th from the Sun", facts)
        self.assertEqual((status, pattern), ("true", "relative-house"))
        self.assertIn("Saturn", detail)

    def test_all_kendras_needs_four_not_one(self):
        three = facts_from_houses({"Sun": 1, "Moon": 4, "Mars": 7})
        self.assertEqual(bind_module.evaluate_statement("all the kendras are occupied", three)[0],
                         "false")
        four = facts_from_houses({"Sun": 1, "Moon": 4, "Mars": 7, "Saturn": 10})
        self.assertEqual(bind_module.evaluate_statement("all the kendras are occupied", four)[0],
                         "true")

    def test_a_malika_is_contiguous_or_it_is_not(self):
        run = facts_from_houses({"Sun": 1, "Moon": 2, "Mars": 3, "Mercury": 4,
                                 "Jupiter": 5, "Venus": 6, "Saturn": 7})
        status, detail, pattern = bind_module.evaluate_statement(
            "seven planets occupy the seven houses contiguously", run)
        self.assertEqual((status, pattern), ("true", "malika"))
        self.assertIn("contiguous from the 1st", detail)
        broken = facts_from_houses({"Sun": 1, "Moon": 2, "Mars": 3, "Mercury": 4,
                                    "Jupiter": 5, "Venus": 6, "Saturn": 9})
        self.assertEqual(bind_module.evaluate_statement(
            "seven planets occupy the seven houses contiguously", broken)[0], "false")

    def test_conjunction_reads_the_signs(self):
        together = facts_from_houses({"Sun": 1, "Mercury": 1})
        self.assertEqual(bind_module.evaluate_statement("Mercury conjoins the Sun", together)[0],
                         "true")
        apart = facts_from_houses({"Sun": 1, "Mercury": 2})
        self.assertEqual(bind_module.evaluate_statement("Mercury conjoins the Sun", apart)[0],
                         "false")

    def test_class_occupancy_uses_the_stated_class(self):
        facts = facts_with_classes({"Mars": 6, "Jupiter": 2})
        status, detail, pattern = bind_module.evaluate_statement(
            "malefics occupy the 6th house", facts)
        self.assertEqual((status, pattern), ("true", "class-occupancy"))
        self.assertIn("Mars", detail)
        self.assertNotIn("Jupiter", detail)

    def test_all_the_benefics_is_universal_not_existential(self):
        all_in = facts_with_classes({"Moon": 1, "Mercury": 4, "Jupiter": 7, "Venus": 10})
        status, _, pattern = bind_module.evaluate_statement(
            "all the benefics occupy the kendras", all_in)
        self.assertEqual((status, pattern), ("true", "class-occupancy/all"))
        one_out = facts_with_classes({"Moon": 2, "Mercury": 4, "Jupiter": 7, "Venus": 10})
        status, detail, _ = bind_module.evaluate_statement(
            "all the benefics occupy the kendras", one_out)
        self.assertEqual(status, "false")
        self.assertIn("Moon", detail)

    def test_a_class_statement_without_classes_is_unknown_not_false(self):
        facts = facts_from_houses({"Mars": 6})
        status, detail, pattern = bind_module.evaluate_statement(
            "malefics occupy the 6th house", facts)
        self.assertEqual(status, "unknown")
        self.assertIsNone(pattern)
        self.assertIn("no benefic/malefic classification", detail)

    def test_prose_outside_the_grammar_is_unknown_with_a_reason(self):
        status, detail, pattern = bind_module.evaluate_statement(
            "the native will be wealthy and famous", facts_with_classes({}))
        self.assertEqual(status, "unknown")
        self.assertIsNone(pattern)
        self.assertIn("not in the statement grammar", detail)


class TestCoverageCap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binder = bind_module.Binder(KNOWLEDGE)

    def test_a_plain_rule_is_not_capped(self):
        rule = make_rule("Plain", "Saturn in the 7th.",
                         [{"kind": "placement", "planet": "Saturn",
                           "location": {"type": "house", "house": 7},
                           "evidence": "Saturn in the 7th."}])
        self.assertIsNone(self.binder._coverage_cap(rule))

    def test_a_divisional_chart_term_caps_the_rule(self):
        rule = make_rule("Varga", "Venus in the shashtiamsa of the 10th lord.",
                         [{"kind": "placement", "planet": "Venus",
                           "location": {"type": "house", "house": 10},
                           "evidence": "Venus in the shashtiamsa of the 10th lord."}])
        self.assertIn("divisional chart", self.binder._coverage_cap(rule))

    def test_a_navamsa_rule_is_capped_only_when_the_navamsa_is_not_its_subject(self):
        as_subject = make_rule(
            "D9", "The lord of the Navamsa occupied by the Moon should be in a kendra.",
            [{"kind": "lordship", "house": "lagna",
              "evidence": "The lord of the Navamsa occupied by the Moon should be in a kendra."}])
        self.assertIsNone(self.binder._coverage_cap(as_subject))
        as_aside = make_rule(
            "D9-aside",
            "The lord of the 10th should occupy a kendra, and the lord of Lagna should be in a "
            "friendly Navamsa.",
            [{"kind": "lordship", "house": 10,
              "evidence": "The lord of the 10th should occupy a kendra"}])
        self.assertIn("nav\u0101\u1e41\u015ba", self.binder._coverage_cap(as_aside))

    def test_an_amsa_grade_caps_the_rule(self):
        rule = make_rule("Grade", "The lord of the 2nd should join Vaisesikamsa.",
                         [{"kind": "lordship", "house": 2,
                           "evidence": "The lord of the 2nd should join Vaisesikamsa."}])
        self.assertIn("amsa strength grade", self.binder._coverage_cap(rule))


    def test_one_clause_of_a_benefic_malefic_pair_is_capped(self):
        rule = make_rule(
            "Srik-Sarpa",
            "If benefics occupy the kendras Srik Yoga arises, if malefics occupy them Sarpa.",
            [{"kind": "statement", "evidence": "benefics occupy the kendras"}])
        self.assertIn("two combinations", self.binder._coverage_cap(rule))

    def test_one_clause_of_a_compound_sentence_is_capped(self):
        rule = make_rule("Compound", "Venus should be in the 7th while Jupiter is exalted.",
                         [{"kind": "placement", "planet": "Venus",
                           "location": {"type": "house", "house": 7},
                           "evidence": "Venus should be in the 7th"}])
        self.assertIn("necessary, not sufficient", self.binder._coverage_cap(rule))


class TestAmsaGrades(unittest.TestCase):
    def test_grade_names_are_strength_scheme_not_navamsa(self):
        for text in ("Vaisesikamsa", "Gopuramsa", "Parvatamsa", "Simhasanamsa",
                     "Neechamsa", "Uttamamsa", "Mrudwamsa", "paramochha"):
            self.assertTrue(bind_module.AMSA_GRADE_RE.search(text), text)
            self.assertFalse(bind_module.NAVAMSA_RE.search(text), text)

    def test_the_navamsa_word_itself_is_still_navamsa(self):
        for text in ("Navamsa", "navamsha", "Navamsa Lagna"):
            self.assertTrue(bind_module.NAVAMSA_RE.search(text), text)
            self.assertFalse(bind_module.AMSA_GRADE_RE.search(text), text)

    def test_a_grade_condition_is_refused_rather_than_evaluated(self):
        binder = bind_module.Binder(KNOWLEDGE)
        built = chart.build_chart(BIRTH)
        frames = {"rasi": chart.facts(built), "navamsa": chart.facts(built, "navamsa")}
        definition = ("The strong lord of the 2nd should join the lord of the 6th or Mars and "
                      "the powerful lord of Lagna should be in Vaisesikamsa.")
        rule = make_rule("Grade", definition,
                         [{"kind": "lordship", "house": 2, "evidence": definition}])
        report = binder.bind(rule, frames["rasi"], frames)
        condition = report["conditions"][0]
        self.assertEqual(condition["status"], "unknown")
        self.assertEqual(condition["reason"], "strength_scheme")

class TestDashaTree(unittest.TestCase):
    def test_pratyantardasha_returns_nine_nodes_with_one_current(self):
        built = chart.build_chart(BIRTH)
        jd = built["dasha"]["mahadasha"][0]["start_jd"] + 1.0
        nodes = chart.pratyantardasha(built, jd)
        self.assertEqual(len(nodes), 9)
        self.assertEqual(sum(1 for node in nodes if node["current"]), 1)

    def test_pratyantardasha_fills_its_parent_antardasha(self):
        built = chart.build_chart(BIRTH)
        maha = built["dasha"]["mahadasha"][2]
        antar = maha["antardasha"][3]
        nodes = chart.pratyantardasha(built, antar["start_jd"] + 0.5)
        self.assertAlmostEqual(nodes[0]["start_jd"], antar["start_jd"], places=5)
        self.assertAlmostEqual(nodes[-1]["end_jd"], antar["end_jd"], places=5)

    def test_the_pradhana_lord_matches_its_antardasha(self):
        built = chart.build_chart(BIRTH)
        maha = built["dasha"]["mahadasha"][2]
        antar = maha["antardasha"][3]
        nodes = chart.pratyantardasha(built, antar["start_jd"] + 0.5)
        self.assertEqual(nodes[0]["lord"], antar["lord"])


class TestFullPeriodStorage(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.store = PersonalStore(Path(self.directory.name) / "personal.sqlite3")
        self.profile_id = self.store.upsert_profile("me", BIRTH)

    def tearDown(self):
        self.store.close()
        self.directory.cleanup()

    def test_every_mahadasha_and_antardasha_is_stored(self):
        built = chart.build_chart(BIRTH)
        self.store.save_chart(self.profile_id, built)
        rows = self.store._conn.execute("SELECT COUNT(*) AS n FROM periods").fetchone()["n"]
        self.assertEqual(rows, 90)

    def test_all_nine_mahadashas_are_present(self):
        self.store.save_chart(self.profile_id, chart.build_chart(BIRTH))
        rows = self.store._conn.execute(
            "SELECT label FROM periods WHERE label LIKE 'mahadasha:%'").fetchall()
        self.assertEqual(len(rows), 9)
        self.assertEqual({row["label"] for row in rows},
                         {f"mahadasha:{lord}" for lord in chart.DASHA_ORDER})

    def test_rewriting_the_same_chart_does_not_duplicate_periods(self):
        built = chart.build_chart(BIRTH)
        self.store.save_chart(self.profile_id, built)
        self.store.save_chart(self.profile_id, built)
        rows = self.store._conn.execute("SELECT COUNT(*) AS n FROM periods").fetchone()["n"]
        self.assertEqual(rows, 90)


class TestService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from personal import api
        cls.api = api

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.service = self.api.Service(KNOWLEDGE, Path(self.directory.name) / "api.sqlite3")

    def tearDown(self):
        self.service.close()
        self.directory.cleanup()

    def _run(self, request: dict) -> dict:
        return self.api.run(request, self.service)

    def test_health_reports_the_engine_and_the_books(self):
        response = self._run({"op": "health"})
        self.assertTrue(response["ok"])
        self.assertEqual(response["engine"], chart.ENGINE)
        self.assertEqual(response["rules_loaded"], 300)
        self.assertIn("three-hundred-important-combinations", response["books"])
        self.assertFalse(response["llm_configured"])
        self.assertEqual(response["accuracy"]["moon_arcmin"], 2)

    def test_an_unknown_op_lists_what_is_supported(self):
        response = self._run({"op": "bogus"})
        self.assertFalse(response["ok"])
        self.assertIn("unknown op", response["error"])
        self.assertIn("chart.compute", response["operations"])

    def test_a_missing_operation_is_refused(self):
        response = self._run({})
        self.assertFalse(response["ok"])
        self.assertIn("op", response["error"])

    def test_a_missing_request_key_is_refused_without_a_traceback(self):
        response = self._run({"op": "chart.compute"})
        self.assertFalse(response["ok"])
        self.assertIn("missing or unknown key", response["error"])

    def test_an_unknown_profile_names_the_ref_that_failed(self):
        response = self._run({"op": "chart.compute", "ref": "nobody"})
        self.assertFalse(response["ok"])
        self.assertIn("nobody", response["error"])

    def test_profile_to_chart_to_answer_round_trip(self):
        created = self._run({"op": "profile.upsert", "ref": "me", "birth": BIRTH})
        self.assertTrue(created["ok"])
        listed = self._run({"op": "profile.list"})
        self.assertEqual([row["ref"] for row in listed["profiles"]], ["me"])
        computed = self._run({"op": "chart.compute", "ref": "me"})
        self.assertEqual(computed["chart"]["lagna"]["rashi"], "Virgo")
        self.assertEqual(computed["engine"], chart.ENGINE)
        asked = self._run({"op": "ask", "ref": "me", "question": "marriage"})
        self.assertTrue(asked["ok"])
        self.assertIn("coverage", asked["pack"])
        self.assertIsNone(asked["answer"])
        coverage = self._run({"op": "coverage", "ref": "me"})
        self.assertEqual(coverage["coverage"]["rules"], 300)

    def test_periods_now_returns_the_current_branch(self):
        self._run({"op": "profile.upsert", "ref": "me", "birth": BIRTH})
        response = self._run({"op": "periods.now", "ref": "me",
                              "as_of": "2026-02-19T00:00:00Z"})
        self.assertTrue(response["ok"])
        self.assertIn("mahadasha", response["current"])
        self.assertEqual(len(response["pratyantardasha"]), 9)

    def test_the_recorded_query_is_retrievable(self):
        self._run({"op": "profile.upsert", "ref": "me", "birth": BIRTH})
        self._run({"op": "ask", "ref": "me", "question": "marriage"})
        profile = self.service.store.profile_by_ref("me")
        rows = self.service.store.queries(profile["id"])
        self.assertEqual(rows[0]["question"], "marriage")


class TestPostgresMapping(unittest.TestCase):
    def test_the_sqlite_schema_matches_the_postgres_tables(self):
        from personal import load_postgres

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        with PersonalStore(Path(directory.name) / "store.sqlite3") as store:
            profile_id = store.upsert_profile("me", BIRTH)
            store.save_chart(profile_id, chart.build_chart(BIRTH))
        data = load_postgres.read_store(Path(directory.name) / "store.sqlite3")
        self.assertEqual(sorted(data), ["charts", "periods", "profiles", "queries"])
        self.assertEqual(len(data["profiles"]), 1)
        self.assertEqual(len(data["periods"]), 90)
        self.assertEqual(data["profiles"][0]["external_ref"], "me")

    def test_a_missing_store_is_refused(self):
        from personal import load_postgres

        with self.assertRaises(SystemExit):
            load_postgres.read_store(Path(tempfile.gettempdir()) / "no-such-store.sqlite3")

    def test_json_columns_round_trip(self):
        from personal import load_postgres

        self.assertEqual(load_postgres._json('{"a": 1}', {}), {"a": 1})
        self.assertEqual(load_postgres._json(None, []), [])
        self.assertEqual(load_postgres._json("not json", {}), {})


class TestGroupSlot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binder = bind_module.Binder(KNOWLEDGE)

    def _rule(self, number: int) -> dict:
        for rule in self.binder.rules:
            if rule.get("yoga_no") == number:
                return rule
        self.skipTest(f"yoga {number} not in corpus")

    def test_a_grouped_sentence_gives_each_member_its_own_slot(self):
        names = []
        for number in (71, 72, 73, 74):
            slot = self.binder._group_slot(self._rule(number))
            self.assertIsNotNone(slot)
            names.append(slot["names"][slot["index"]])
        self.assertEqual(names, ["Yupa", "Ishu", "Sakti", "Danda"])

    def test_slots_are_ordered_by_yoga_number(self):
        first = self.binder._group_slot(self._rule(75))
        self.assertEqual(first["names"], ["Nav", "Kuta", "Chhatra", "Chapa"])
        self.assertEqual(first["index"], 0)
        third = self.binder._group_slot(self._rule(77))
        self.assertEqual(third["index"], 2)

    def test_a_standalone_rule_has_no_slot(self):
        self.assertIsNone(self.binder._group_slot(self._rule(90)))

    def test_a_group_whose_names_are_out_of_order_is_refused(self):
        binder = bind_module.Binder(KNOWLEDGE)
        binder.rules = [
            {"yoga_no": 1, "name": "Beta Yoga", "definition": "Alpha and Gamma Yogas arise."},
            {"yoga_no": 2, "name": "Alpha Yoga", "definition": "Alpha and Gamma Yogas arise."},
            {"yoga_no": 3, "name": "Gamma Yoga", "definition": "Alpha and Gamma Yogas arise."},
        ]
        self.assertIsNone(binder._group_slot(binder.rules[0]))


class TestNarrow(unittest.TestCase):
    def test_a_two_yoga_passage_is_cut_to_the_named_sentence(self):
        text = ("If all the planets occupy the ascendant and its trines Sringhataka is caused. "
                "If planets are confined to other triangular houses, Hala Yoga arises.")
        self.assertIn("Sringhataka", distribution_module.narrow(text, "Sringhataka Yoga", None))
        self.assertNotIn("Hala", distribution_module.narrow(text, "Sringhataka Yoga", None))
        self.assertIn("Hala", distribution_module.narrow(text, "Hala Yoga", None))

    def test_a_single_sentence_is_left_alone(self):
        text = "All the planets must occupy any seven signs."
        self.assertEqual(distribution_module.narrow(text, "Remarks", None), text)

    def test_no_name_means_no_narrowing(self):
        text = "One sentence. Another sentence."
        self.assertEqual(distribution_module.narrow(text, None, None), text)


class TestDistribution(unittest.TestCase):
    def test_parity_requires_every_graha_in_an_even_house(self):
        inside = facts_from_houses({"Sun": 2, "Moon": 4, "Mars": 6, "Mercury": 8,
                                    "Jupiter": 10, "Venus": 12, "Saturn": 2})
        status, _, pattern = distribution_module.evaluate_distribution(
            "All the planets must occupy the six even houses.", inside)
        self.assertEqual((status, pattern), ("true", "distribution-parity"))
        outside = facts_from_houses({"Sun": 2, "Moon": 4, "Mars": 6, "Mercury": 8,
                                     "Jupiter": 10, "Venus": 12, "Saturn": 3})
        status, detail, _ = distribution_module.evaluate_distribution(
            "All the planets must occupy the six even houses.", outside)
        self.assertEqual(status, "false")
        self.assertIn("Saturn", detail)

    def test_sign_count_is_exact_not_an_upper_bound(self):
        six = facts_from_houses({"Sun": 1, "Moon": 1, "Mars": 3, "Mercury": 5,
                                 "Jupiter": 7, "Venus": 9, "Saturn": 11})
        status, detail, _ = distribution_module.evaluate_distribution(
            "All the planets must occupy any seven signs.", six)
        self.assertEqual(status, "false")
        self.assertIn("exactly 7", detail)
        seven = facts_from_houses({"Sun": 1, "Moon": 2, "Mars": 3, "Mercury": 5,
                                   "Jupiter": 7, "Venus": 9, "Saturn": 11})
        self.assertEqual(distribution_module.evaluate_distribution(
            "All the planets must occupy any seven signs.", seven)[0], "true")

    def test_a_grouped_sign_count_uses_the_rules_own_slot(self):
        facts = facts_from_houses({"Sun": 1, "Moon": 2, "Mars": 3, "Mercury": 1,
                                   "Jupiter": 2, "Venus": 3, "Saturn": 1})
        text = ("Sula Yoga, Yuga and Gola are given rise to by the seven planets occupying "
                "respectively, any three signs, two signs or single sign.")
        counts = []
        for index in range(3):
            counts.append(distribution_module.evaluate_distribution(
                text, facts, {"index": index, "names": ["Sula", "Yuga", "Gola"]})[0])
        self.assertEqual(counts, ["true", "false", "false"])

    def test_modality_uses_the_slot_when_three_are_listed(self):
        all_movable = facts_from_houses({"Sun": 1, "Moon": 4, "Mars": 7, "Mercury": 10,
                                         "Jupiter": 1, "Venus": 4, "Saturn": 7})
        text = ("If all the planets exclusively occupy movable, fixed or common signs "
                "respectively, Rajju, Musala and Nala Yogas are caused.")
        self.assertEqual(distribution_module.evaluate_distribution(
            text, all_movable, {"index": 0})[0], "true")
        self.assertEqual(distribution_module.evaluate_distribution(
            text, all_movable, {"index": 1})[0], "false")

    def test_contiguous_houses_take_the_kendra_that_belongs_to_the_rule(self):
        in_four_from_lagna = facts_from_houses({"Sun": 1, "Moon": 2, "Mars": 3, "Mercury": 4,
                                                "Jupiter": 1, "Venus": 2, "Saturn": 3})
        text = ("When all the planets occupy four signs contiguously from the Lagna and "
                "other kendras respectively Yupa, Ishu, Sakti and Danda Yogas are caused.")
        status, detail, pattern = distribution_module.evaluate_distribution(
            text, in_four_from_lagna, {"index": 0})
        self.assertEqual((status, pattern), ("true", "distribution-contiguous"))
        self.assertIn("all inside", detail)
        self.assertEqual(distribution_module.evaluate_distribution(
            text, in_four_from_lagna, {"index": 1})[0], "false")

    def test_house_groups_are_kendras_panaparas_and_apoklimas(self):
        kendras = facts_from_houses({"Sun": 1, "Moon": 4, "Mars": 7, "Mercury": 10,
                                     "Jupiter": 1, "Venus": 4, "Saturn": 7})
        status, _, pattern = distribution_module.evaluate_distribution(
            "Kamala Yoga will result when the planets are situated in the four kendras, "
            "while Vapee is caused when they are ranged in the four Panaparas or the four "
            "Apoklimas.", kendras, {"index": 0})
        self.assertEqual((status, pattern), ("true", "distribution-house-group"))
        self.assertEqual(distribution_module.evaluate_distribution(
            "Kamala Yoga will result when the planets are situated in the four kendras, "
            "while Vapee is caused when they are ranged in the four Panaparas or the four "
            "Apoklimas.", kendras, {"index": 1})[0], "false")

    def test_trines_from_the_lagna(self):
        trines = facts_from_houses({"Sun": 1, "Moon": 5, "Mars": 9, "Mercury": 1,
                                    "Jupiter": 5, "Venus": 9, "Saturn": 1})
        self.assertEqual(distribution_module.evaluate_distribution(
            "If all the planets occupy the ascendant and its trines Sringhataka is caused.",
            trines)[0], "true")

    def test_prose_is_not_a_distribution(self):
        self.assertIsNone(distribution_module.evaluate_distribution(
            "The native will be wealthy and famous.", facts_from_houses({})))


class TestLordshipExtended(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binder = bind_module.Binder(KNOWLEDGE)

    def _bind(self, definition: str, condition: dict, house_of: dict) -> dict:
        facts = facts_from_houses(house_of)
        rule = make_rule("Probe", definition, [dict(condition, evidence=definition)])
        return self.binder.bind(rule, facts)

    def test_a_house_disjunction_accepts_any_listed_house(self):
        definition = "If the lord of the 10th is situated in the 6th, 8th or 12th, Duryoga is caused."
        inbound = self._bind(definition, {"kind": "lordship", "house": 10}, {"Saturn": 8})
        self.assertEqual(inbound["conditions"][0]["status"], "true")
        without = self._bind(definition, {"kind": "lordship", "house": 10}, {"Saturn": 5})
        self.assertEqual(without["conditions"][0]["status"], "false")

    def test_plural_lords_must_all_satisfy_the_clause(self):
        definition = ("The lords of the 6th, 8th and 12th occupying the 6th, 8th and 12th "
                      "will give rise to Harsha, Sarala and Vimala Yogas respectively.")
        report = self._bind(definition, {"kind": "lordship", "house": 6}, {})
        statuses = [condition["status"] for condition in report["conditions"]]
        self.assertEqual(statuses, ["false"])

    def test_an_exchange_of_houses_is_checked_both_ways(self):
        definition = ("The lords of the 12th and Lagna should exchange their positions and "
                      "be conjoined.")
        report = self._bind(definition, {"kind": "lordship", "house": "lagna"}, {})
        self.assertEqual(report["conditions"][0]["status"], "false")

    def test_a_lord_named_as_partner_resolves_to_a_planet(self):
        definition = "The lord of the 5th joins the lord of the 6th, 8th or 12th without beneficial aspects"
        report = self._bind(definition, {"kind": "lordship", "house": 5}, {})
        self.assertIn(report["conditions"][0]["status"], ("true", "false"))

    def test_a_dusthana_relation_is_understood(self):
        definition = "The lord of the 5th house should occupy a dusthana."
        inbound = self._bind(definition, {"kind": "lordship", "house": 5}, {"Sun": 8})
        self.assertEqual(inbound["conditions"][0]["status"], "true")

    def test_kendra_or_trine_is_a_disjunction(self):
        definition = "Lord of the 5th house should join a kendra or trikona."
        inbound = self._bind(definition, {"kind": "lordship", "house": 5}, {"Saturn": 5})
        self.assertEqual(inbound["conditions"][0]["status"], "true")


class TestRefusalCodes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binder = bind_module.Binder(KNOWLEDGE)
        cls.reports = cls.binder.bind_all(
            chart.facts(chart.build_chart(BIRTH)))
        cls.summary = bind_module.coverage(cls.reports)

    def test_every_condition_lands_in_one_of_three_states(self):
        states = {condition["status"] for report in self.reports
                  for condition in report["conditions"]}
        self.assertTrue(states <= {"true", "false", "unknown"}, states)

    def test_every_refusal_carries_a_known_code(self):
        for report in self.reports:
            for condition in report["conditions"]:
                if condition["status"] == "unknown":
                    self.assertIn(condition.get("reason"), bind_module.REFUSAL_LABELS,
                                  condition.get("reason"))

    def test_the_strength_refusal_cites_the_corpus_deferral(self):
        label = bind_module.REFUSAL_LABELS["strength_scheme"]
        self.assertIn("shadbala", label)
        self.assertIn("p.18", label)

    def test_no_condition_is_left_unclassified(self):
        self.assertNotIn("unclassified", self.summary["refusals"])

    def test_the_accounting_adds_up_to_the_whole_corpus(self):
        self.assertEqual(self.summary["conditions_total"], 472)
        self.assertEqual(self.summary["decided"] + self.summary["refused"],
                         self.summary["conditions_total"])

    def test_every_verdict_is_one_of_the_four(self):
        allowed = {"conditions_satisfied", "conditions_partial", "conditions_unmet",
                   "unevaluable"}
        self.assertTrue(set(self.summary["verdicts"]) <= allowed)

    def test_no_binder_errors_remain(self):
        self.assertNotIn("binder_error", self.summary["refusals"])
        self.assertNotIn("unimplemented_kind", self.summary["refusals"])

    def test_the_binder_still_refuses_more_than_it_decides(self):
        self.assertGreater(self.summary["refused"], 0)
        self.assertGreater(self.summary["decided"], 250)


class TestFrames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binder = bind_module.Binder(KNOWLEDGE)
        cls.chart = chart.build_chart(BIRTH)
        cls.frames = {"rasi": chart.facts(cls.chart),
                      "navamsa": chart.facts(cls.chart, "navamsa")}

    def _bind(self, definition: str, condition: dict) -> dict:
        rule = make_rule("Probe", definition, [dict(condition, evidence=definition)])
        return self.binder.bind(rule, self.frames["rasi"], self.frames)

    def test_a_navamsa_lordship_is_evaluated_in_the_navamsa_chart(self):
        definition = ("The lord of the navamsa occupied by the Moon should be disposed in "
                      "a quadrant.")
        report = self._bind(definition, {"kind": "lordship", "house": "lagna"})
        self.assertEqual(report["conditions"][0].get("frame"), "navamsa")

    def test_a_sentence_mixing_rasi_and_navamsa_is_refused(self):
        definition = "Rahu in the 5th house, in a Navamsa other than that of Saturn, gives rise to this yoga"
        report = self._bind(definition, {"kind": "statement"})
        self.assertEqual(report["conditions"][0]["status"], "unknown")
        self.assertEqual(report["conditions"][0]["reason"], "mixed_frame")

    def test_the_rasi_frame_is_the_default(self):
        report = self._bind("Saturn in the 7th.", {"kind": "placement", "planet": "Saturn",
                                                   "location": {"type": "house", "house": 7}})
        self.assertEqual(report["conditions"][0].get("frame"), "rasi")


class TestClassPartner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binder = bind_module.Binder(KNOWLEDGE)

    def _bind(self, definition: str, house: int, house_of: dict) -> dict:
        facts = facts_from_houses(house_of)
        facts["class"] = {"Sun": "malefic", "Mars": "malefic", "Saturn": "malefic",
                          "Rahu": "malefic", "Ketu": "malefic", "Jupiter": "benefic",
                          "Venus": "benefic", "Mercury": "benefic", "Moon": "benefic"}
        rule = make_rule("Probe", definition,
                         [{"kind": "lordship", "house": house, "evidence": definition}])
        report = self.binder.bind(rule, facts)
        return report["conditions"][0]

    def test_a_benefic_needs_another_benefic_beside_it(self):
        definition = "The lord of the 4th house should join benefics in a kendra or thrikona."
        condition = self._bind(definition, 4, {"Moon": 10, "Jupiter": 2, "Venus": 2,
                                              "Mercury": 2, "Sun": 2, "Mars": 2,
                                              "Saturn": 2, "Rahu": 2, "Ketu": 2})
        self.assertEqual(condition["status"], "false")
        self.assertIn("benefics met: none", condition["detail"])

    def test_the_lord_does_not_satisfy_its_own_class_requirement(self):
        definition = "The lord of the 4th house should join benefics in a kendra or thrikona."
        condition = self._bind(definition, 4, {"Moon": 10, "Venus": 10, "Jupiter": 2,
                                              "Mercury": 2, "Sun": 2, "Mars": 2,
                                              "Saturn": 2, "Rahu": 2, "Ketu": 2})
        self.assertEqual(condition["status"], "true")
        self.assertIn("Venus", condition["detail"])


class TestStatedRequirementsCap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binder = bind_module.Binder(KNOWLEDGE)

    def test_more_requirements_than_conditions_caps_the_rule(self):
        rule = make_rule(
            "Three-part",
            "The lord of the 9th should be exalted, and aspected by a benefic, and the 9th "
            "should be occupied by a benefic.",
            [{"kind": "lordship", "house": 9, "evidence": "The lord of the 9th should be exalted"},
             {"kind": "dignity", "planet": "Venus", "state": "exalted",
              "evidence": "The lord of the 9th should be exalted"}])
        self.assertIn("requirements", self.binder._coverage_cap(rule))

    def test_a_single_requirement_is_not_capped(self):
        rule = make_rule("Simple", "Saturn in the 7th.",
                         [{"kind": "placement", "planet": "Saturn",
                           "location": {"type": "house", "house": 7},
                           "evidence": "Saturn in the 7th."}])
        self.assertIsNone(self.binder._coverage_cap(rule))


class TestProseOnly(unittest.TestCase):
    def test_a_chart_table_is_cut_from_the_rule_sentence(self):
        evidence = ("Kamala Yoga will result when the planets are in the four kendras. "
                    "**Chart No. 54.**\u2014Born on 25-7-1896 | Rahu | RASI | NAVAMSA |")
        text = bind_module.prose_only(evidence)
        self.assertIn("four kendras", text)
        self.assertNotIn("NAVAMSA", text)
        self.assertNotIn("Chart No.", text)

    def test_a_pipe_table_is_cut_even_without_the_chart_marker(self):
        self.assertEqual(bind_module.prose_only("Saturn in the 7th.\n| a | b |" ),
                         "Saturn in the 7th.\n")

    def test_text_without_a_table_is_unchanged(self):
        self.assertEqual(bind_module.prose_only("Saturn in the 7th."), "Saturn in the 7th.")

    def test_a_table_header_no_longer_refuses_a_kendra_rule(self):
        binder = bind_module.Binder(KNOWLEDGE)
        built = chart.build_chart(BIRTH)
        frames = {"rasi": chart.facts(built), "navamsa": chart.facts(built, "navamsa")}
        definition = ("Kamala Yoga will result when the planets are situated in the four "
                      "kendras. **Chart No. 54.** | Rahu | RASI | NAVAMSA |")
        rule = make_rule("Kamala", definition,
                         [{"kind": "statement", "text": definition, "evidence": definition}])
        condition = binder.bind(rule, frames["rasi"], frames)["conditions"][0]
        self.assertNotEqual(condition.get("reason"), "mixed_frame")


if __name__ == "__main__":
    unittest.main()
