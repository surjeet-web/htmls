"""Tests for the translation audit and the all-books runner.

Run from the do-lakir directory:

    python3 -m unittest discover -s tests -v

The heading cases are the ones that actually occur in the 1897 book, because each of them
decides whether a page counts as covered: a bare page, a page whose heading also names a
row range, a heading naming two pages, and a prose heading that names no page at all.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import audit_all, translation_audit as audit

HEADINGS = """## PDF p.9 (printed 5)

body nine

## Pages 5–8 — the invocatory hymn

summary

## PDF p.136 (printed 132) — keta rows 143–169

body

## PDF p.174 (printed 170) and p.175 (printed 171) — table B

body

## A correction to `en/17` — page 172, the missing clauses

prose
"""


class TestNamedPages(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        Path(self.folder.name, "01.md").write_text(HEADINGS, encoding="utf-8")
        self.named = audit.pages_named_by_headings(Path(self.folder.name))

    def tearDown(self):
        self.folder.cleanup()

    def test_a_plain_page_heading_names_its_page(self):
        self.assertIn(9, self.named)

    def test_an_explicit_page_range_is_expanded(self):
        self.assertTrue({5, 6, 7, 8} <= self.named)

    def test_a_row_range_is_not_read_as_a_page_range(self):
        """`keta rows 143-169` names rows on page 136, not pages 143 to 169."""
        self.assertIn(136, self.named)
        self.assertNotIn(143, self.named)
        self.assertNotIn(169, self.named)

    def test_a_heading_naming_two_pages_names_both(self):
        self.assertIn(174, self.named)
        self.assertIn(175, self.named)

    def test_a_prose_heading_names_no_page(self):
        self.assertNotIn(172, self.named)


class TestNumbers(unittest.TestCase):
    def findings(self, source, translation):
        return audit.number_findings(source, translation)

    def test_thousands_separators_are_not_a_difference(self):
        result = self.findings({1: "| 1844919 |"}, {1: "| 1,844,919 |"})
        self.assertEqual(result["pages_with_an_absent_number"], 0)

    def test_a_tamil_digit_is_the_same_number(self):
        result = self.findings({1: "\u0beb planets"}, {1: "5 planets"})
        self.assertEqual(result["pages_with_an_absent_number"], 0)

    def test_an_absent_number_is_reported(self):
        result = self.findings({1: "the value is 4242"}, {1: "the value is unknown"})
        self.assertEqual(result["pages_with_an_absent_number"], 1)

    def test_the_result_is_marked_untrusted_with_a_reason(self):
        result = self.findings({1: "1"}, {1: "1"})
        self.assertFalse(result["trusted"])
        self.assertIn("restructured", result["why_untrusted"])

    def test_only_aligned_pages_are_compared(self):
        result = self.findings({1: "1", 2: "2"}, {1: "1"})
        self.assertEqual(result["pages_aligned"], 1)


class TestAudit(unittest.TestCase):
    def make_book(self, pages, english):
        folder = tempfile.TemporaryDirectory()
        root = Path(folder.name)
        (root / "ta").mkdir()
        (root / "en").mkdir()
        transcript = "\n".join(f"--- Page {n} ---\n\n{text}" for n, text in pages.items())
        (root / "ta" / "ocr_transcript.md").write_text(transcript, encoding="utf-8")
        (root / "en" / "01.md").write_text(english, encoding="utf-8")
        return folder, root

    def test_a_book_without_a_transcript_pair_is_not_applicable(self):
        with tempfile.TemporaryDirectory() as folder:
            result = audit.audit(Path(folder))
        self.assertFalse(result["applicable"])
        self.assertIn("no ta/", result["why"])

    def test_an_unnamed_page_with_prose_is_reported(self):
        folder, root = self.make_book(
            {1: "[LOGO]", 2: "x" * 200},
            "## PDF p.1 (printed 1)\n\nbody\n")
        try:
            result = audit.audit(root)
        finally:
            folder.cleanup()
        self.assertEqual(result["pages_never_named"], [2])
        self.assertEqual([item["page"] for item in result["unnamed_pages_with_prose"]], [2])

    def test_an_unnamed_page_without_prose_is_not_reported_as_prose(self):
        folder, root = self.make_book({1: "[LOGO]"}, "## PDF p.9\n\nbody\n")
        try:
            result = audit.audit(root)
        finally:
            folder.cleanup()
        self.assertEqual(result["pages_never_named"], [1])
        self.assertEqual(result["unnamed_pages_with_prose"], [])

    def test_the_last_page_carried_is_recorded(self):
        folder, root = self.make_book({1: "a", 2: "b"}, "## PDF p.2\n\nbody\n")
        try:
            result = audit.audit(root)
        finally:
            folder.cleanup()
        self.assertTrue(result["last_page_carried"])


class TestClassify(unittest.TestCase):
    def test_a_claims_book(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "rules.json").write_text("{}", encoding="utf-8")
            self.assertEqual(audit_all.classify(Path(folder)), "claims")

    def test_a_translation_book(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "ta").mkdir()
            Path(folder, "en").mkdir()
            Path(folder, "ta", "ocr_transcript.md").write_text("x", encoding="utf-8")
            self.assertEqual(audit_all.classify(Path(folder)), "translation")

    def test_an_unclassifiable_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(audit_all.classify(Path(folder)), "unknown")


if __name__ == "__main__":
    unittest.main()
