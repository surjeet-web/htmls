"""Tests for the deterministic calculation layer.

Run from the do-lakir directory:

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from calc import astro, chart, selfcheck, units


BIRTH = {
    "date": "1990-05-14",
    "time": "14:30",
    "tz": "Asia/Kolkata",
    "latitude": 13.0827,
    "longitude": 80.2707,
}


class TestUnits(unittest.TestCase):
    def test_dms_round_trip(self):
        value = units.dms_to_deg(10, 21, 46)
        self.assertAlmostEqual(value, 10.3627777, places=5)
        whole, minute, second = units.deg_to_dms(value)
        self.assertEqual((whole, minute), (10, 21))
        self.assertAlmostEqual(second, 46.0, places=4)

    def test_format_rashi(self):
        self.assertEqual(units.format_rashi(0.0).split()[0], "1")
        self.assertIn("0° 00′", units.format_rashi(0.0))

    def test_nakshatra_and_pada_boundaries(self):
        self.assertEqual(units.nakshatra_index(0.0), 0)
        self.assertEqual(units.nakshatra_index(units.NAKSHATRA_DEG - 1e-9), 0)
        self.assertEqual(units.nakshatra_index(units.NAKSHATRA_DEG), 1)
        self.assertEqual(units.pada(0.0), 1)
        self.assertEqual(units.pada(units.PADA_DEG), 2)
        self.assertEqual(units.pada(units.NAKSHATRA_DEG - 1e-9), 4)

    def test_separation_wraps(self):
        self.assertAlmostEqual(units.separation(359.0, 1.0), 2.0)


class TestAstro(unittest.TestCase):
    def test_julian_day_epoch(self):
        self.assertAlmostEqual(astro.julian_day(2000, 1, 1, 12.0), 2451545.0, places=9)
        self.assertEqual(astro.calendar(2451545.0)[:3], (2000, 1, 1))

    def test_gregorian_switch(self):
        gregorian = astro.julian_day(1582, 10, 15, 0.0)
        julian = astro.julian_day(1582, 10, 4, 0.0)
        self.assertAlmostEqual(gregorian, 2299160.5, places=6)
        self.assertAlmostEqual(gregorian - julian, 1.0, places=6)

    def test_orbital_periods_match_reality(self):
        for name, expected in selfcheck.KNOWN_PERIODS_YEARS.items():
            rate = astro.ELEMENTS[name][1][3]
            period = 360.0 / (rate / astro.CENTURY) / 365.25
            self.assertLess(abs(period - expected) / expected, 0.01, f"{name} period")

    def test_sun_daily_motion_inside_the_book_range(self):
        low, high = 999.0, 0.0
        for day in range(0, 366):
            jd = astro.julian_day(2024, 1, 1, 0.0) + day
            first = astro.sun_apparent_longitude(astro.jde_from_jd(jd))
            second = astro.sun_apparent_longitude(astro.jde_from_jd(jd + 1))
            motion = ((second - first) % 360.0) * 60.0
            low, high = min(low, motion), max(high, motion)
        book_low, book_high = selfcheck.BOOK_SUN_MOTION_ARCMIN
        self.assertGreaterEqual(low, book_low - 0.5)
        self.assertLessEqual(high, book_high + 0.5)

    def test_moon_motion_is_physical(self):
        motions = []
        for day in range(0, 30):
            jd = astro.julian_day(2024, 3, 1, 0.0) + day
            first = astro.moon_longitude(astro.jde_from_jd(jd))
            second = astro.moon_longitude(astro.jde_from_jd(jd + 1))
            motions.append((second - first) % 360.0)
        self.assertGreater(min(motions), 11.0)
        self.assertLess(max(motions), 16.0)
        self.assertAlmostEqual(sum(motions) / len(motions), 13.18, delta=0.35)

    def test_ascendant_is_on_the_eastern_horizon(self):
        for hour in (0, 6, 12, 18):
            jd = astro.julian_day(1990, 5, 14, float(hour))
            jde = astro.jde_from_jd(jd)
            eps = astro.obliquity(jde)
            ascendant = astro.ascendant(jd, 80.2707, 13.0827, eps)
            lst = astro.local_sidereal_time(jd, 80.2707)
            altitude, azimuth = astro.horizontal(ascendant, 0.0, eps, lst, 13.0827)
            self.assertAlmostEqual(altitude, 0.0, places=5)
            self.assertLess(azimuth, 180.0)

    def test_ascendant_advances_through_the_zodiac(self):
        values = []
        for hour in range(0, 24, 2):
            jd = astro.julian_day(1990, 5, 14, float(hour))
            eps = astro.obliquity(astro.jde_from_jd(jd))
            values.append(astro.ascendant(jd, 80.2707, 13.0827, eps))
        advance = sum((values[i + 1] - values[i]) % 360.0 for i in range(len(values) - 1))
        last = (values[0] - values[-1]) % 360.0
        self.assertAlmostEqual(advance + last, 360.0, delta=1.0)

    def test_sunrise_is_a_horizon_crossing(self):
        jd = astro.julian_day(1990, 5, 14, 9.0)
        sunrise = astro.sunrise_before(jd, 80.2707, 13.0827)
        self.assertIsNotNone(sunrise)
        self.assertLess(sunrise, jd)
        self.assertAlmostEqual(astro.sun_altitude(sunrise, 80.2707, 13.0827), -0.833, places=3)

    def test_sunrise_returns_none_in_polar_night(self):
        jd = astro.julian_day(2024, 12, 21, 12.0)
        self.assertIsNone(astro.sunrise_before(jd, 15.0, 78.2))


class TestChart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.built = chart.build_chart(BIRTH)

    def test_lagna_is_in_the_first_house(self):
        self.assertEqual(self.built["houses"][0]["rashi"], self.built["lagna"]["rashi"])
        self.assertEqual(self.built["houses"][0]["house"], 1)

    def test_houses_are_whole_sign_and_contiguous(self):
        start = chart.RASHIS.index(self.built["lagna"]["rashi"])
        for offset, house in enumerate(self.built["houses"]):
            self.assertEqual(house["rashi"], chart.RASHIS[(start + offset) % 12])
            self.assertEqual(house["house"], offset + 1)

    def test_every_planet_lands_in_exactly_one_house(self):
        for name, position in self.built["positions"].items():
            self.assertTrue(1 <= position["house"] <= 12, name)
            self.assertEqual(
                position["house"],
                (chart.RASHIS.index(position["rashi"]) - chart.RASHIS.index(self.built["lagna"]["rashi"])) % 12 + 1,
                name,
            )

    def test_occupants_agree_with_positions(self):
        for house in self.built["houses"]:
            expected = sorted(name for name, p in self.built["positions"].items()
                              if p["rashi"] == house["rashi"])
            self.assertEqual(sorted(house["occupants"]), expected)

    def test_nodes_are_opposite(self):
        rahu = self.built["positions"]["Rahu"]["sidereal_deg"]
        ketu = self.built["positions"]["Ketu"]["sidereal_deg"]
        self.assertAlmostEqual((rahu + 180.0) % 360.0, ketu, places=6)

    def test_dasha_totals_one_hundred_and_twenty_years(self):
        dasha = self.built["dasha"]
        self.assertEqual(sum(p["years"] for p in dasha["mahadasha"]), 120)

    def test_dasha_boundaries_are_contiguous(self):
        periods = self.built["dasha"]["mahadasha"]
        for first, second in zip(periods, periods[1:]):
            self.assertAlmostEqual(first["end_jd"], second["start_jd"], delta=1e-5)

    def test_antardashas_fill_their_mahadasha(self):
        for period in self.built["dasha"]["mahadasha"]:
            span = period["end_jd"] - period["start_jd"]
            parts = sum(a["end_jd"] - a["start_jd"] for a in period["antardasha"])
            self.assertAlmostEqual(span, parts, delta=1e-5)
            self.assertAlmostEqual(period["antardasha"][0]["start_jd"], period["start_jd"], delta=1e-5)

    def test_dasha_balance_is_within_the_lords_term(self):
        for period in self.built["dasha"]["mahadasha"]:
            length = period["end_jd"] - period["start_jd"]
            self.assertLessEqual(length, 20 * chart.DASHA_YEAR_DAYS + 1e-6)

    def test_chart_is_deterministic(self):
        again = chart.build_chart(BIRTH)
        self.assertEqual(json.dumps(self.built, sort_keys=True),
                         json.dumps(again, sort_keys=True))

    def test_timezone_and_explicit_offset_agree(self):
        with_tz = chart.build_chart(BIRTH)
        explicit = chart.build_chart({**BIRTH, "tz": None, "utc_offset": "+05:30"})
        self.assertAlmostEqual(with_tz["birth"]["julian_day_ut"],
                               explicit["birth"]["julian_day_ut"], places=9)
        self.assertEqual(with_tz["lagna"]["rashi"], explicit["lagna"]["rashi"])

    def test_birth_without_zone_is_refused(self):
        with self.assertRaises(ValueError):
            chart.build_chart({**BIRTH, "tz": None})

    def test_dignity_of_nodes_is_not_invented(self):
        self.assertEqual(self.built["positions"]["Rahu"]["dignity"], "not_stated")
        self.assertEqual(self.built["positions"]["Ketu"]["dignity"], "not_stated")

    def test_accuracy_statement_and_sigmas_are_published(self):
        accuracy = self.built["accuracy"]
        self.assertIn("arcminute", accuracy["statement"])
        self.assertAlmostEqual(accuracy["sigma_deg"]["Sun"], 0.017)

    def test_transits_carry_both_reference_frames(self):
        built = chart.build_chart(BIRTH, as_of="2026-02-19T00:00:00Z")
        transit = built["transits"]["positions"]["Sun"]
        self.assertTrue(1 <= transit["house_from_lagna"] <= 12)
        self.assertTrue(1 <= transit["house_from_moon"] <= 12)
        self.assertIn("mahadasha", built["transits"]["current_periods"])

    def test_outer_planets_are_flagged_out_of_corpus(self):
        built = chart.build_chart(BIRTH, include_outer=True)
        self.assertFalse(built["outer_planets"]["Uranus"]["in_corpus"])


class TestBookArithmetic(unittest.TestCase):
    """The chains this project verified against the 1897 Tamil manual."""

    def test_chain_page_176(self):
        ok, detail = selfcheck.check_book_chain_176()
        self.assertTrue(ok, detail)

    def test_chain_page_189(self):
        ok, detail = selfcheck.check_book_chain_189()
        self.assertTrue(ok, detail)

    def test_chain_page_190(self):
        ok, detail = selfcheck.check_book_chain_190()
        self.assertTrue(ok, detail)

    def test_cast_out(self):
        ok, detail = selfcheck.check_book_cast_out()
        self.assertTrue(ok, detail)

    def test_selfcheck_suite_passes(self):
        passed, total = selfcheck.run(verbose=False)
        self.assertEqual(passed, total)


class TestNavamsa(unittest.TestCase):
    def test_classical_anchors(self):
        self.assertEqual(chart.navamsa("Aries", 0.1)["rashi"], "Aries")
        self.assertEqual(chart.navamsa("Aries", 29.5)["rashi"], "Sagittarius")
        self.assertEqual(chart.navamsa("Taurus", 0.1)["rashi"], "Capricorn")
        self.assertEqual(chart.navamsa("Cancer", 0.1)["rashi"], "Cancer")
        self.assertEqual(chart.navamsa("Gemini", 0.1)["rashi"], "Libra")
        self.assertEqual(chart.navamsa("Virgo", 0.1)["rashi"], "Capricorn")

    def test_nine_equal_parts_span_the_sign(self):
        for rashi in chart.RASHIS:
            ninths = {chart.navamsa(rashi, step * chart.NAVAMSA_SPAN + 0.01)["ninth"]
                      for step in range(9)}
            self.assertEqual(ninths, set(range(1, 10)))
            self.assertEqual(chart.navamsa(rashi, 29.99)["ninth"], 9)

    def test_the_mapping_is_a_partition(self):
        counts = {sign: 0 for sign in chart.RASHIS}
        for rashi in chart.RASHIS:
            for step in range(9):
                counts[chart.navamsa(rashi, step * chart.NAVAMSA_SPAN + 0.01)["rashi"]] += 1
        self.assertEqual(sum(counts.values()), 108)
        self.assertEqual(set(counts.values()), {9})

    def test_the_navamsa_of_a_navamsa_sign_has_its_own_lord(self):
        result = chart.navamsa("Scorpio", 13.0)
        self.assertEqual(result["lord"], chart.RASHI_LORD[result["rashi"]])


class TestNavamsaFrame(unittest.TestCase):
    def setUp(self):
        self.built = chart.build_chart(BIRTH)

    def test_every_point_carries_a_navamsa(self):
        for name, position in self.built["positions"].items():
            self.assertIn("navamsa", position)
            self.assertIn("rashi", position["navamsa"])
        self.assertIn("navamsa", self.built["lagna"])

    def test_the_navamsa_frame_is_a_whole_sign_chart(self):
        frame = chart.facts(self.built, "navamsa")
        self.assertEqual(frame["frame"], "navamsa")
        lagna_index = chart.RASHIS.index(frame["lagna_rashi"])
        for house in range(1, 13):
            self.assertEqual(frame["lord_of_house"][str(house)],
                             chart.RASHI_LORD[chart.RASHIS[(lagna_index + house - 1) % 12]])

    def test_the_navamsa_frame_places_every_planet_in_a_house(self):
        frame = chart.facts(self.built, "navamsa")
        houses = set(frame["house_of"].values())
        self.assertTrue(houses <= set(range(1, 13)))
        for name, house in frame["house_of"].items():
            self.assertIn(name, frame["occupants"][str(house)])

    def test_the_rasi_frame_is_untouched(self):
        rasi = chart.facts(self.built)
        self.assertEqual(rasi["frame"], "rasi")
        self.assertEqual(rasi["lagna_rashi"], self.built["lagna"]["rashi"])


class TestDignityAndFriendship(unittest.TestCase):
    def test_dignity_from_a_sign_alone(self):
        self.assertEqual(chart.dignity_in_sign("Venus", "Pisces"), "exalted")
        self.assertEqual(chart.dignity_in_sign("Venus", "Virgo"), "debilitated")
        self.assertEqual(chart.dignity_in_sign("Venus", "Taurus"), "own-sign")
        self.assertEqual(chart.dignity_in_sign("Venus", "Gemini"), "neutral")
        self.assertEqual(chart.dignity_in_sign("Rahu", "Aries"), "not_stated")

    def test_dignity_agrees_with_the_longitude_form(self):
        built = chart.build_chart(BIRTH)
        for name, position in built["positions"].items():
            self.assertEqual(position["dignity"],
                             chart.dignity_in_sign(name, position["rashi"]))

    def test_friendship_is_asymmetric_as_the_scheme_says(self):
        self.assertEqual(chart.relationship("Moon", "Gemini"), "friend")
        self.assertEqual(chart.relationship("Mercury", "Cancer"), "enemy")

    def test_own_sign_beats_friendship(self):
        self.assertEqual(chart.relationship("Mars", "Aries"), "own")

    def test_nodes_have_no_friendship_stated(self):
        self.assertEqual(chart.relationship("Rahu", "Aries"), "not_stated")

    def test_the_navamsa_frame_grades_dignity_in_d9(self):
        built = chart.build_chart(BIRTH)
        rasi = chart.facts(built)
        navamsa = chart.facts(built, "navamsa")
        differs = [name for name in rasi["dignity"]
                   if rasi["dignity"][name] != navamsa["dignity"][name]]
        self.assertTrue(differs, "D9 dignity should not equal rasi dignity for every graha")
        for name in navamsa["dignity"]:
            self.assertEqual(navamsa["dignity"][name],
                             chart.dignity_in_sign(name, built["positions"][name]["navamsa"]["rashi"]))

    def test_the_strength_deferral_is_recorded_in_the_conventions(self):
        built = chart.build_chart(BIRTH)
        conventions = built["conventions"]
        self.assertIn("strength", conventions)
        self.assertIn("p.18", conventions["strength"])
        self.assertIn("natural_friendship", conventions)


if __name__ == "__main__":
    unittest.main()
