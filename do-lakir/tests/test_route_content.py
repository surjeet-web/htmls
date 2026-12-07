"""Tests for the knowledge router.

Run from the do-lakir directory:

    python3 -m unittest discover -s tests -v

The point of the router is that classification is per passage, so most of these tests are
about a single passage's fate: what it is, where it goes, and whether the router is allowed
to publish it (it is not).
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import route_content as router

KNOWLEDGE = Path(__file__).resolve().parent.parent / "knowledge"


class TestClassification(unittest.TestCase):
    def classify(self, text, **kwargs):
        return router.classify_passage(text, **kwargs)

    def test_arithmetic_is_a_calculation_for_the_algorithm(self):
        types, destinations, _ = self.classify(
            "Multiply the vikalai by 60 and divide by 12 to obtain the nāḻikai.")
        self.assertIn("calculation", types)
        self.assertIn("algorithm", destinations)

    def test_an_explanation_goes_to_the_knowledge_base(self):
        types, destinations, _ = self.classify(
            "A prominent Mount of Venus means the person is warm and sociable.")
        self.assertIn("interpretation", types)
        self.assertIn("ai_knowledge", destinations)

    def test_an_instruction_goes_to_practice(self):
        types, destinations, _ = self.classify(
            "Observe the palm of five people and note down each mount.")
        self.assertIn("practice", types)
        self.assertIn("practice", destinations)

    def test_a_condition_with_a_result_is_a_prediction_rule(self):
        types, destinations, _ = self.classify(
            "A square palm with short fingers.", structured_conditions=2, has_result=True)
        self.assertIn("prediction rule", types)
        self.assertIn("algorithm", destinations)

    def test_a_condition_without_a_result_is_not_a_prediction_rule(self):
        types, _, _ = self.classify("A square palm.", structured_conditions=2,
                                    has_result=False)
        self.assertNotIn("prediction rule", types)

    def test_a_table_is_media(self):
        types, destinations, _ = self.classify("| 5051 | 1872 |\n| --- | --- |")
        self.assertIn("media", types)
        self.assertIn("asset_library", destinations)

    def test_nothing_recognisable_falls_back_to_reference(self):
        types, destinations, _ = self.classify("The book was printed in Tirunelveli.")
        self.assertEqual(types, ["reference"])
        self.assertEqual(destinations, ["reference_only"])

    def test_two_kinds_of_content_become_one_hybrid_unit(self):
        types, destinations, _ = self.classify(
            "Multiply the vikalai by 60; this means the day has advanced.")
        self.assertIn("calculation", types)
        self.assertIn("interpretation", types)
        self.assertGreater(len(destinations), 1)

    def test_confidence_never_claims_certainty_from_keywords(self):
        _, _, confidence = self.classify(
            "Multiply then divide; this means the learner should observe and note it.")
        self.assertLessEqual(confidence, 0.8)


class TestUnit(unittest.TestCase):
    def test_an_algorithm_component_is_never_ready(self):
        entry = router.unit("u1", "b", "Multiply by 60.", {"page_start": 1},
                            structured_conditions=1)
        algorithm = [c for c in entry["components"] if c["type"] == "algorithm"]
        self.assertTrue(algorithm)
        self.assertEqual(algorithm[0]["status"], "needs_specification")

    def test_everything_is_unpublished(self):
        entry = router.unit("u1", "b", "Multiply by 60.", {"page_start": 1})
        self.assertEqual(entry["validation_status"], "pending")

    def test_an_incomplete_record_is_flagged_for_review(self):
        entry = router.unit("u1", "b", "A square palm.", {"page_start": 1},
                            structured_conditions=1, has_result=False, incomplete=True)
        self.assertEqual(entry["validation_status"], "needs_review")

    def test_the_passage_is_kept_as_the_parent_record(self):
        entry = router.unit("u1", "b", "  Multiply by 60.  ", {"page_start": 7})
        self.assertEqual(entry["passage"], "Multiply by 60.")
        self.assertEqual(entry["source"]["page_start"], 7)

    def test_a_short_passage_is_not_marked_truncated(self):
        self.assertFalse(router.unit("u1", "b", "short", {})["passage_truncated"])

    def test_components_are_deduplicated_in_destination_order(self):
        entry = router.unit("u1", "b", "Multiply by 60; this means growth.", {})
        types = [component["type"] for component in entry["components"]]
        self.assertEqual(len(types), len(set(types)))


class TestClaimUnits(unittest.TestCase):
    RULE = {
        "definition": "Jupiter should be in a kendra from the Moon.",
        "conditions": [{"kind": "relative_relation", "relation": "kendra",
                        "quote": "If Jupiter is in a kendra from the Moon the combination "
                                 "goes under the name Gajakesari."}],
        "interpretation": {"result_text": "many relations and a lasting reputation"},
        "source": {"pdf_page": 23, "section_title": "Gajakesari Yoga"},
    }

    def test_the_quote_is_used_as_the_parent_passage(self):
        units, _ = router.units_from_claims("b", {"rules": [self.RULE]})
        self.assertIn("If Jupiter is in a kendra from the Moon", units[0]["passage"])

    def test_a_rule_with_a_condition_and_a_result_is_a_prediction_rule(self):
        units, _ = router.units_from_claims("b", {"rules": [self.RULE]})
        self.assertIn("prediction rule", units[0]["content_type"])

    def test_a_rule_without_a_result_is_flagged_and_archived(self):
        rule = dict(self.RULE)
        rule["interpretation"] = {"result_text": ""}
        units, _ = router.units_from_claims("b", {"rules": [rule]})
        self.assertEqual(units[0]["validation_status"], "needs_review")
        self.assertEqual(units[0]["destinations"], ["reference_only"])

    def test_a_rule_without_conditions_is_flagged(self):
        rule = dict(self.RULE)
        rule["conditions"] = []
        units, _ = router.units_from_claims("b", {"rules": [rule]})
        self.assertEqual(units[0]["validation_status"], "needs_review")


class TestSummarise(unittest.TestCase):
    def test_counts_units_hybrids_and_per_book(self):
        units = [router.unit("u1", "a", "Multiply by 60.", {}),
                 router.unit("u2", "a", "This means growth.", {}),
                 router.unit("u3", "b", "Observe and note.", {})]
        summary = router.summarise(units)
        self.assertEqual(summary["units"], 3)
        self.assertIn("a", summary["per_book"])
        self.assertEqual(summary["per_book"]["b"]["units"], 1)


@unittest.skipUnless((KNOWLEDGE / "three-hundred-important-combinations" / "rules.json").exists(),
                     "the corpora are not present")
class TestRealCorpora(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.units = []
        cls.skipped = []
        for book_dir in sorted(path for path in KNOWLEDGE.iterdir() if path.is_dir()):
            rules = book_dir / "rules.json"
            if rules.exists():
                book_units, book_skipped = router.units_from_claims(
                    book_dir.name, json.loads(rules.read_text(encoding="utf-8")))
                cls.units.extend(book_units)
                cls.skipped.extend(book_skipped)
            elif (book_dir / "en").is_dir():
                book_units, _ = router.units_from_translation(book_dir.name, book_dir)
                cls.units.extend(book_units)

    def test_every_unit_keeps_its_passage_and_page(self):
        for entry in self.units:
            self.assertTrue(entry["passage"])
            self.assertTrue(entry["unit_id"])
            self.assertIn("page_start", entry["source"])

    def test_no_unit_is_marked_published(self):
        statuses = {entry["validation_status"] for entry in self.units}
        self.assertTrue(statuses <= {"pending", "needs_review"})

    def test_a_record_with_no_passage_is_skipped_and_named(self):
        """Yoga 259 has no definition, no condition and no result: nothing to route."""
        self.assertEqual(len(self.skipped), 1)
        self.assertIn("259", self.skipped[0]["rule_id"])
        self.assertIn("no passage", self.skipped[0]["why"])

    def test_the_incomplete_yogas_are_the_ones_flagged_for_review(self):
        """The router finds the empty rules by classification, not by auditing.

        Nineteen rules carry a definition and no result; 259 is among them but has no
        passage at all, so it is skipped rather than flagged. Eighteen remain.
        """
        flagged = [entry for entry in self.units
                   if entry["book_id"] == "three-hundred-important-combinations"
                   and entry["validation_status"] == "needs_review"]
        self.assertEqual(len(flagged), 18)
        for entry in flagged:
            self.assertNotIn("Result:", entry["passage"])

    def test_no_passage_was_truncated(self):
        self.assertEqual([entry["unit_id"] for entry in self.units
                          if entry["passage_truncated"]], [])


if __name__ == "__main__":
    unittest.main()
