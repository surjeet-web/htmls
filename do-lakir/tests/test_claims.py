"""Tests for the prose claim extractor.

Run from the do-lakir directory:

    python3 -m unittest discover -s tests -v

The grammar cases are the defects this extractor actually had, kept as regressions: a
pronoun inside a relative clause read as the main verb, a bullet label left on the
condition, and a citation pinned to a section's first page because the sentence crossed a
page break.

Every sentence in this file is invented. The corpus these rules were written for is in
copyright, so its own sentences are cited in the corpus and nowhere else.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import claim_extract as ce

CORPUS = Path(__file__).resolve().parent.parent / "knowledge" / "face-and-palm-2021"

IF_FORM = ("If the ridge is unbroken and free of crossing marks, it means that the owner "
           "will enjoy steady health in later years.")


class TestSplitCondition(unittest.TestCase):
    def test_if_form(self):
        condition, interpretation = ce.split_condition(IF_FORM)
        self.assertEqual(condition, "the ridge is unbroken and free of crossing marks")
        self.assertEqual(interpretation, "the owner will enjoy steady health in later years.")

    def test_bare_verb_has_no_pronoun_to_cut_on(self):
        condition, interpretation = ce.split_condition(
            "A second finger that reaches past the base of the third nail represents "
            "steady confidence.")
        self.assertEqual(
            condition, "A second finger that reaches past the base of the third nail")
        self.assertEqual(interpretation, "steady confidence.")

    def test_relative_clause_subject_is_refused(self):
        self.assertEqual(
            ce.split_condition(
                "The ridge is often wrongly treated as the mark that reveals the length of "
                "a person's life."),
            (None, None))

    def test_subordinate_clause_pronoun_is_refused(self):
        self.assertEqual(
            ce.split_condition(
                "Most readers avoid that chapter because they are worried they will come "
                "back with alarming news."),
            (None, None))

    def test_relative_verb_is_refused(self):
        self.assertEqual(
            ce.split_condition(
                "Because the upper part of the face is the first zone, which represents "
                "childhood, you can judge a person's early years."),
            (None, None))

    def test_bullet_label_is_stripped(self):
        condition, _ = ce.split_condition(
            "- **Home and Family:** If the left eyebrow is thick, it means the owner is "
            "devoted to their family.")
        self.assertEqual(condition, "the left eyebrow is thick")

    def test_lead_in_before_if_is_dropped(self):
        condition, interpretation = ce.split_condition(
            "- Lastly, if the chin is wide, it means that the owner prefers quiet evenings "
            "at home.")
        self.assertEqual(condition, "the chin is wide")
        self.assertEqual(interpretation, "the owner prefers quiet evenings at home.")

    def test_comparison_head_is_refused(self):
        self.assertEqual(
            ce.split_condition("But unlike long fingers, they have short thumbs."),
            (None, None))

    def test_dangling_interpretation_is_refused(self):
        self.assertEqual(
            ce.split_condition(
                "If the ridge is broken, it means that the owner will find it hard to."),
            (None, None))

    def test_cannot_split_without_an_interpretive_verb(self):
        self.assertEqual(
            ce.split_condition(
                "These are shallow grooves that run from the base of the nail to the "
                "tip."),
            (None, None))


class TestCleanFragment(unittest.TestCase):
    def test_bullet_and_bold_label(self):
        self.assertEqual(ce.clean_fragment("- **Index Finger:** the thumb"), "the thumb")

    def test_trailing_pivot(self):
        self.assertEqual(ce.clean_fragment("a square palm indicates"), "a square palm")

    def test_trailing_conjunction(self):
        self.assertEqual(ce.clean_fragment("healthy relationships and"),
                         "healthy relationships")

    def test_leading_if(self):
        self.assertEqual(ce.clean_fragment("if the nail is long"), "the nail is long")


class TestFeatureCondition(unittest.TestCase):
    def test_accepts_a_named_feature(self):
        self.assertTrue(ce.is_feature_condition("a broad and high forehead", ""))

    def test_accepts_an_if_clause(self):
        self.assertTrue(ce.is_feature_condition("if the chin is round", ""))

    def test_rejects_a_pronoun(self):
        self.assertFalse(ce.is_feature_condition("they are also highly irritable", ""))

    def test_rejects_a_single_word(self):
        self.assertFalse(ce.is_feature_condition("What", ""))

    def test_rejects_a_connective(self):
        self.assertFalse(ce.is_feature_condition("Lastly", ""))


class TestAnchorScope(unittest.TestCase):
    def test_age_range(self):
        self.assertEqual(ce.anchor_scope("31 to 40 Years"), "age range")

    def test_gender(self):
        self.assertEqual(ce.anchor_scope("In Men"), "gender")

    def test_discourse(self):
        self.assertEqual(ce.anchor_scope("Advantages of Face Reading"), "discourse")

    def test_feature(self):
        self.assertEqual(ce.anchor_scope("Mount of Venus"), "feature")


class TestLocate(unittest.TestCase):
    SENTENCE = IF_FORM

    def setUp(self):
        self.section = {"start_page": 1, "end_page": 3}

    def test_single_page(self):
        flat = {1: "Some text. " + self.SENTENCE + " More text."}
        self.assertEqual(ce.locate(self.SENTENCE, self.section, flat),
                         (1, 60, "single page"))

    def test_page_break(self):
        cut = self.SENTENCE.rindex(" ", 0, 45)
        flat = {1: "Some text. " + self.SENTENCE[:cut],
                2: self.SENTENCE[cut + 1:] + " More text."}
        self.assertEqual(ce.locate(self.SENTENCE, self.section, flat),
                         (1, 60, "page break"))

    def test_outside_the_section(self):
        self.assertEqual(ce.locate(self.SENTENCE, self.section, {9: self.SENTENCE}),
                         (9, 60, "outside the section"))

    def test_not_found(self):
        self.assertEqual(ce.locate(self.SENTENCE, self.section, {}),
                         (None, 0, "not found"))

    def test_short_sentence_is_refused(self):
        self.assertEqual(ce.locate("Too short.", self.section, {1: "Too short."}),
                         (None, 0, "not found"))


class TestBuild(unittest.TestCase):
    def test_a_page_becomes_a_section_a_chunk_and_a_claim(self):
        transcript = Path(__file__).resolve().parent / "_tmp_transcript.md"
        transcript.write_text(
            "--- Page 1 ---\n\n# Ridges\n\nIf the heart line is deep, it means the "
            "owner is cheerful and open with strangers.\n", encoding="utf-8")
        try:
            profile = {"book_id": "t", "short_title": "T", "title": "T", "tradition": "t"}
            result = ce.build(transcript, profile)
        finally:
            transcript.unlink()
        self.assertEqual(result["pages"], 1)
        self.assertEqual(len(result["chunks"]), 1)
        self.assertEqual(len(result["rules"]), 1)
        rule = result["rules"][0]
        self.assertTrue(rule["conditions"][0]["verified"])
        self.assertEqual(rule["conditions"][0]["quote_scope"], "single page")
        self.assertEqual(rule["conditions"][0]["feature_scope"], "feature")
        self.assertEqual(rule["source"]["pdf_page"], 1)


@unittest.skipUnless(CORPUS.exists(), "the face-and-palm corpus is not present")
class TestCorpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = json.loads((CORPUS / "rules.json").read_text(encoding="utf-8"))["rules"]
        cls.stats = json.loads((CORPUS / "stats.json").read_text(encoding="utf-8"))

    def test_every_rule_cites_a_verified_quote(self):
        self.assertEqual([r["rule_id"] for r in self.rules
                          if not r["conditions"][0]["verified"]], [])

    def test_every_rule_says_where_its_quote_was_found(self):
        scopes = {"single page", "page break", "outside the section", "not found"}
        self.assertTrue({r["conditions"][0]["quote_scope"] for r in self.rules} <= scopes)

    def test_stats_match_the_rules(self):
        self.assertEqual(self.stats["rules"], len(self.rules))
        self.assertEqual(self.stats["rules_quote_verified"],
                         sum(1 for r in self.rules if r["conditions"][0]["verified"]))

    def test_no_rule_keeps_a_bullet_label(self):
        for rule in self.rules:
            detail = rule["conditions"][0]["detail"]
            self.assertNotIn("**", detail)
            self.assertFalse(detail.startswith(("What it", "Location:")), detail)

    def test_every_rule_points_at_a_page_in_the_book(self):
        for rule in self.rules:
            self.assertGreaterEqual(rule["source"]["pdf_page"], 1)
            self.assertLessEqual(rule["source"]["pdf_page"], self.stats["pages"])

    def test_anchor_scope_accounts_for_every_claim(self):
        counted = sum(self.stats["claims_by_anchor_scope"].values())
        self.assertEqual(counted, len(self.rules))


if __name__ == "__main__":
    unittest.main()
