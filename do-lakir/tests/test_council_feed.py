"""Tests for the bridge between a knowledge corpus and the council's request.

Run from the do-lakir directory:

    python3 -m unittest discover -s tests -v

The two corpora in this repository do not store a claim the same way, and the feed's whole
job is to map both without guessing. Each test below is a shape that actually occurs.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import council_feed as feed

PROSE_RULE = {
    "rule_id": "prose-0001",
    "name": "Mount of Venus: when it is under-developed",
    "conditions": [{
        "kind": "feature_state",
        "feature": "Mount of Venus",
        "detail": "the mount is under-developed",
        "quote": "If the mount is under-developed, it means the person is cold-hearted.",
    }],
    "interpretation": {"result_text": "the person is cold-hearted"},
    "source": {"pdf_page": 207},
}

LABELLED_RULE = {
    "rule_id": "labelled-y001",
    "yoga_no": 1,
    "name": "Example Yoga",
    "subjects": ["Example Yoga"],
    "conditions": [{
        "kind": "relative_relation",
        "relation": "kendra",
        "reference": "Moon",
        "evidence": "If Jupiter is in a kendra from the Moon the combination is formed.",
    }],
    "interpretation": {"result_text": "the person is generous"},
    "source": {"pdf_page": 23},
}


class TestShapeDetection(unittest.TestCase):
    def test_prose_shape(self):
        self.assertEqual(feed.detect_shape(PROSE_RULE), feed.DETAIL_SHAPE)

    def test_labelled_shape(self):
        self.assertEqual(feed.detect_shape(LABELLED_RULE), feed.EVIDENCE_SHAPE)

    def test_unknown_shape_is_refused_not_defaulted(self):
        self.assertIsNone(feed.detect_shape({"conditions": [{"kind": "statement"}]}))

    def test_no_conditions_is_refused(self):
        self.assertIsNone(feed.detect_shape({"rule_id": "x", "conditions": []}))


class TestMapping(unittest.TestCase):
    def test_prose_condition_and_quote_come_from_separate_fields(self):
        claims, _ = feed.claims_from_corpus({"rules": [PROSE_RULE]})
        self.assertEqual(claims[0]["condition"], "the mount is under-developed")
        self.assertEqual(claims[0]["quote"],
                         "If the mount is under-developed, it means the person is cold-hearted.")
        self.assertNotEqual(claims[0]["condition"], claims[0]["quote"])

    def test_labelled_condition_and_quote_come_from_one_field(self):
        claims, summary = feed.claims_from_corpus({"rules": [LABELLED_RULE]})
        self.assertEqual(claims[0]["condition"], claims[0]["quote"])
        self.assertEqual(summary["claims_where_condition_is_the_quote"], 1)

    def test_feature_comes_from_the_condition_then_the_name(self):
        claims, _ = feed.claims_from_corpus({"rules": [PROSE_RULE]})
        self.assertEqual(claims[0]["feature"], "Mount of Venus")

    def test_labelled_feature_comes_from_subjects(self):
        claims, _ = feed.claims_from_corpus({"rules": [LABELLED_RULE]})
        self.assertEqual(claims[0]["feature"], "Example Yoga")

    def test_page_and_result_are_carried(self):
        claims, _ = feed.claims_from_corpus({"rules": [PROSE_RULE]})
        self.assertEqual(claims[0]["page"], 207)
        self.assertEqual(claims[0]["result"], "the person is cold-hearted")


class TestMultipleConditions(unittest.TestCase):
    def test_each_condition_becomes_its_own_claim(self):
        rule = dict(LABELLED_RULE)
        rule["conditions"] = [LABELLED_RULE["conditions"][0],
                              {"kind": "dignity", "state": "own-sign",
                               "evidence": "Jupiter should occupy his own house."}]
        claims, _ = feed.claims_from_corpus({"rules": [rule]})
        self.assertEqual([claim["rule_id"] for claim in claims],
                         ["labelled-y001#1", "labelled-y001#2"])

    def test_a_single_condition_keeps_the_bare_rule_id(self):
        claims, _ = feed.claims_from_corpus({"rules": [LABELLED_RULE]})
        self.assertEqual(claims[0]["rule_id"], "labelled-y001")


class TestRefusals(unittest.TestCase):
    def test_a_rule_with_no_result_is_skipped_with_a_reason(self):
        rule = dict(PROSE_RULE)
        rule["interpretation"] = {"result_text": ""}
        claims, summary = feed.claims_from_corpus({"rules": [rule]})
        self.assertEqual(claims, [])
        self.assertEqual(summary["rules_skipped"], 1)
        self.assertIn("no result", summary["skipped"][0]["why"])

    def test_a_rule_with_no_quote_is_skipped(self):
        rule = dict(PROSE_RULE)
        rule["conditions"] = [{"kind": "feature_state", "feature": "Nose",
                               "detail": "the nose is long", "quote": ""}]
        claims, summary = feed.claims_from_corpus({"rules": [rule]})
        self.assertEqual(claims, [])
        self.assertIn("no readable text", summary["skipped"][0]["why"])

    def test_an_unrecognised_rule_is_skipped_not_guessed(self):
        claims, summary = feed.claims_from_corpus(
            {"rules": [{"rule_id": "x", "conditions": [{"kind": "statement"}]}]})
        self.assertEqual(claims, [])
        self.assertIn("no recognised condition", summary["skipped"][0]["why"])

    def test_an_empty_corpus_emits_nothing(self):
        claims, summary = feed.claims_from_corpus({"rules": []})
        self.assertEqual(claims, [])
        self.assertEqual(summary["rules_in_corpus"], 0)

    def test_the_skip_list_is_capped_but_the_count_is_not(self):
        rules = []
        for index in range(30):
            rule = dict(PROSE_RULE)
            rule["rule_id"] = f"prose-{index:04d}"
            rule["interpretation"] = {"result_text": ""}
            rules.append(rule)
        _, summary = feed.claims_from_corpus({"rules": rules})
        self.assertEqual(summary["rules_skipped"], 30)
        self.assertEqual(len(summary["skipped"]), 20)


class TestRealCorpora(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parent.parent / "knowledge"

    def load(self, book: str) -> dict:
        import json
        return json.loads((self.root / book / "rules.json").read_text(encoding="utf-8"))

    @unittest.skipUnless((Path(__file__).resolve().parent.parent / "knowledge" /
                          "three-hundred-important-combinations" / "rules.json").exists(),
                         "the 1947 corpus is not present")
    def test_the_1947_book_maps_every_rule_it_can_and_reports_the_rest(self):
        claims, summary = feed.claims_from_corpus(
            self.load("three-hundred-important-combinations"))
        self.assertEqual(summary["rules_in_corpus"], 300)
        self.assertEqual(summary["shapes_seen"], {feed.EVIDENCE_SHAPE: 299})
        self.assertEqual(summary["claims_emitted"], len(claims))
        self.assertGreater(summary["rules_skipped"], 0)
        for claim in claims:
            self.assertTrue(claim["rule_id"])
            self.assertTrue(claim["quote"])

    @unittest.skipUnless((Path(__file__).resolve().parent.parent / "knowledge" /
                          "face-and-palm-2021" / "rules.json").exists(),
                         "the 2021 corpus is not present")
    def test_the_prose_book_maps_every_rule(self):
        claims, summary = feed.claims_from_corpus(self.load("face-and-palm-2021"))
        self.assertEqual(summary["rules_skipped"], 0)
        self.assertEqual(summary["claims_emitted"], 236)
        self.assertEqual(summary["claims_where_condition_is_the_quote"], 0)


if __name__ == "__main__":
    unittest.main()
