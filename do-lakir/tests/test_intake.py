"""Tests for book intake and routing.

Run from the do-lakir directory:

    python3 -m unittest discover -s tests -v

The PDF fixtures here are byte patterns, not complete PDF files: the probe reads object
markers with regular expressions rather than parsing the format, so a marker pattern is
exactly the input it acts on. When the three books this repository was built from are
still on disk, `TestRealBooks` re-probes them and asserts the verdicts that were
established by hand.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import intake

SCANNED = (b"%PDF-1.4\n/Type /Page\n/Type /Page\n/Count 2\n"
           b"/Subtype /Image\n/Subtype /Image\n")
TEXT = b"%PDF-1.4\n/Type /Page\n/Type /Font\n/ToUnicode\n/Subtype /Image\n"
MISCOUNTED = b"%PDF-1.4\n/Type /Page\n/Type /Page\n/Count 5\n"

REAL_BOOKS = {
    "/mnt/vibefs/uploads/85a4585a-267c-4e4d-8eaf-4dc0ec4af812": "scanned",
    "/mnt/vibefs/uploads/8f2d18f1-8e00-4d8f-9345-d7602fb0eb28": "text-layer",
    "/mnt/vibefs/uploads/938f8cd1-b469-4463-87b8-cbcc0b601bba": "text-layer-with-a-page-image",
}


def probe_bytes(payload: bytes) -> dict:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "book.pdf"
        path.write_bytes(payload)
        return intake.probe_pdf(path)


def stats_for(text: str) -> dict:
    return intake.transcript_stats(text)


class TestProbe(unittest.TestCase):
    def test_a_book_of_images_with_no_fonts_is_scanned(self):
        probe = probe_bytes(SCANNED)
        self.assertEqual(probe["verdict"], "scanned")
        self.assertEqual(probe["font_objects"], 0)
        self.assertEqual(probe["page_objects"], 2)

    def test_a_font_with_a_unicode_map_is_a_text_layer(self):
        probe = probe_bytes(TEXT)
        self.assertEqual(probe["verdict"], "text-layer")
        self.assertEqual(probe["to_unicode_maps"], 1)

    def test_encryption_is_reported(self):
        self.assertTrue(probe_bytes(TEXT + b"/Encrypt 9 0 R\n")["encrypted"])

    def test_a_page_count_that_disagrees_with_the_page_objects_is_reported(self):
        probe = probe_bytes(MISCOUNTED)
        self.assertEqual(probe["pages_declared"], 5)
        self.assertEqual(probe["page_objects"], 2)
        self.assertFalse(probe["page_count_agrees"])

    def test_agreeing_page_count_is_reported_as_agreeing(self):
        self.assertTrue(probe_bytes(SCANNED)["page_count_agrees"])

    def test_no_declared_count_is_not_an_error(self):
        self.assertIsNone(probe_bytes(b"/Type /Page\n")["pages_declared"])


class TestTranscriptStats(unittest.TestCase):
    def test_counts_pages_words_and_latin_share(self):
        text = "--- Page 1 ---\nThe palm shows four lines.\n--- Page 2 ---\nMore text.\n"
        stats = stats_for(text)
        self.assertEqual(stats["pages"], 2)
        self.assertEqual(stats["latin_letter_ratio"], 1.0)
        self.assertGreater(stats["words"], 8)

    def test_recognises_record_labels(self):
        text = "\n".join(f"Definition: rule {n}" for n in range(20))
        self.assertGreater(stats_for(text)["labels_per_1k_words"], 5)

    def test_recognises_interpretive_verbs(self):
        text = " ".join(f"the line {n} indicates luck" for n in range(20))
        self.assertGreater(stats_for(text)["interpretive_verbs_per_1k_words"], 5)

    def test_non_latin_script(self):
        stats = stats_for("--- Page 1 ---\n" + "\u0b95\u0ba3\u0b95\u0bcd\u0b95\u0bc1 " * 40)
        self.assertLess(stats["latin_letter_ratio"], intake.LATIN_THRESHOLD)


class TestRoute(unittest.TestCase):
    def route(self, probe=None, stats=None, extractor=False):
        return intake.classify_route(probe, stats, extractor)

    def test_a_scan_with_no_transcript_asks_for_ocr(self):
        result = self.route(probe=probe_bytes(SCANNED))
        self.assertEqual(result["route"], "awaiting-text")
        self.assertIn("OCR", result["reason"])
        self.assertFalse(result["runnable_here"])

    def test_a_text_layer_with_no_transcript_reports_the_missing_extractor(self):
        result = self.route(probe=probe_bytes(TEXT), extractor=False)
        self.assertEqual(result["route"], "awaiting-text")
        self.assertIn("no PDF text extractor", result["reason"])

    def test_a_text_layer_with_an_extractor_does_not_blame_the_extractor(self):
        result = self.route(probe=probe_bytes(TEXT), extractor=True)
        self.assertNotIn("extractor is installed", result["reason"])

    def test_non_latin_goes_to_translation_first(self):
        stats = dict.fromkeys(
            ("latin_letter_ratio", "labels_per_1k_words",
             "interpretive_verbs_per_1k_words"), 0.0)
        stats["latin_letter_ratio"] = 0.02
        result = self.route(stats=stats)
        self.assertEqual(result["route"], "translation")
        self.assertEqual(result["runner"], "pipeline/translate.py")

    def test_label_density_chooses_labelled_records(self):
        stats = {"latin_letter_ratio": 1.0, "labels_per_1k_words": 2.4,
                 "interpretive_verbs_per_1k_words": 0.9}
        result = self.route(stats=stats)
        self.assertEqual(result["route"], "labelled-records")
        self.assertFalse(result["runnable_here"])
        self.assertIn("300-yoga", result["caveat"])

    def test_verb_density_chooses_prose_claims(self):
        stats = {"latin_letter_ratio": 1.0, "labels_per_1k_words": 0.1,
                 "interpretive_verbs_per_1k_words": 9.9}
        result = self.route(stats=stats)
        self.assertEqual(result["route"], "prose-claims")
        self.assertTrue(result["runnable_here"])
        self.assertEqual(result["runner"], "pipeline/claim_extract.py")

    def test_labels_win_over_verbs_when_both_are_high(self):
        stats = {"latin_letter_ratio": 1.0, "labels_per_1k_words": 5.0,
                 "interpretive_verbs_per_1k_words": 9.0}
        self.assertEqual(self.route(stats=stats)["route"], "labelled-records")

    def test_neither_signal_gives_chunks_only(self):
        stats = {"latin_letter_ratio": 1.0, "labels_per_1k_words": 0.0,
                 "interpretive_verbs_per_1k_words": 0.5}
        result = self.route(stats=stats)
        self.assertEqual(result["route"], "chunks-only")
        self.assertIsNone(result["runner"])

    def test_every_route_is_in_the_closed_vocabulary(self):
        stats = {"latin_letter_ratio": 1.0, "labels_per_1k_words": 0.0,
                 "interpretive_verbs_per_1k_words": 0.0}
        for probe, data, extractor in ((probe_bytes(SCANNED), None, False),
                                       (probe_bytes(TEXT), None, True),
                                       (None, stats, False)):
            self.assertIn(self.route(probe, data, extractor)["route"], intake.ROUTES)


class TestReport(unittest.TestCase):
    def test_a_silent_page_count_disagreement_is_printed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "book.pdf"
            path.write_bytes(MISCOUNTED)
            rendered = intake.render_report(intake.build_report(path, None))
        self.assertIn("disagrees with itself", rendered)

    def test_no_disagreement_no_warning(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "book.pdf"
            path.write_bytes(SCANNED)
            rendered = intake.render_report(intake.build_report(path, None))
        self.assertNotIn("disagrees with itself", rendered)

    def test_without_a_transcript_it_says_to_make_one(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "book.pdf"
            path.write_bytes(TEXT)
            rendered = intake.render_report(intake.build_report(path, None))
        self.assertIn("--transcript", rendered)
        self.assertIn("--- Page N ---", rendered)


@unittest.skipUnless(any(Path(folder).exists() for folder in REAL_BOOKS),
                     "the source books are not on disk")
class TestRealBooks(unittest.TestCase):
    def test_the_known_books_probe_as_expected(self):
        seen = 0
        for folder, expected in REAL_BOOKS.items():
            pdfs = sorted(Path(folder).glob("*.pdf")) if Path(folder).exists() else []
            for pdf in pdfs:
                seen += 1
                self.assertEqual(intake.probe_pdf(pdf)["verdict"], expected, pdf.name)
        if seen == 0:
            self.skipTest("no PDFs found in the known folders")


if __name__ == "__main__":
    unittest.main()
