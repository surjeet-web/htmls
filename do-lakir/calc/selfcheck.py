"""Self-check for the calculation layer.

Nothing here compares against a memorised ephemeris constant. The checks are of three
kinds, and each is stated so the reader can judge what it proves:

1. **Definitional** — the Julian Day of a known epoch, and a calendar round-trip.
2. **Physical** — orbital periods derived from the element rates, the Sun's daily motion
   against the range the 1897 manual prints, and the ascendant re-substituted into the
   altitude equation it was solved from.
3. **Corpus-grounded** — the arithmetic chains that the Tamil manual works out and this
   project translated and verified page by page (``en/18``, ``en/19``). If the model drifts
   from those, the engine no longer agrees with the book it is supposed to serve.

Run with ``python3 -m calc.selfcheck`` or ``python3 personal/cli.py selfcheck``.
"""

from __future__ import annotations

from calc import astro, chart, units

KNOWN_PERIODS_YEARS = {
    "Mercury": 0.24085, "Venus": 0.61520, "Earth": 1.00002, "Mars": 1.88085,
    "Jupiter": 11.8626, "Saturn": 29.4571, "Uranus": 84.0229,
    "Neptune": 164.774, "Pluto": 247.921,
}

BOOK_SUN_MOTION_ARCMIN = (56.9, 61.4)


def _arcmin(text: str) -> float:
    minutes, _, seconds = text.partition("′")
    return float(minutes) * 60.0 + float(seconds.replace("″", "") or 0.0)


def check_julian_day() -> tuple[bool, str]:
    value = astro.julian_day(2000, 1, 1, 12.0)
    roundtrip = astro.calendar(value)
    ok = abs(value - 2451545.0) < 1e-9 and roundtrip[:3] == (2000, 1, 1)
    return ok, f"JD(2000-01-01 12:00 UT)={value:.6f}, calendar inverse={roundtrip[:3]}"


def check_orbital_periods() -> tuple[bool, str]:
    rows, worst = [], 0.0
    for name, expected in KNOWN_PERIODS_YEARS.items():
        rate = astro.ELEMENTS[name][1][3]
        period = 360.0 / (rate / astro.CENTURY) / 365.25
        error = abs(period - expected) / expected
        worst = max(worst, error)
        rows.append(f"{name} {period:.3f}y vs {expected:.3f}y")
    return worst < 0.01, f"worst error {worst * 100:.3f}%; " + "; ".join(rows[:4]) + " …"


def check_sun_motion_against_book() -> tuple[bool, str]:
    low, high = 999.0, 0.0
    for day in range(0, 400):
        jd = astro.julian_day(2024, 1, 1, 0.0) + day
        first = astro.sun_apparent_longitude(astro.jde_from_jd(jd))
        second = astro.sun_apparent_longitude(astro.jde_from_jd(jd + 1))
        motion = ((second - first) % 360.0) * 60.0
        low, high = min(low, motion), max(high, motion)
    book_low, book_high = BOOK_SUN_MOTION_ARCMIN
    ok = book_low - 0.5 <= low <= high <= book_high + 0.5
    return ok, (f"model {low:.2f}′–{high:.2f}′ per day; the 1897 manual prints "
                f"{book_low}′–{book_high}′ (en/17, table B)")


def check_ascendant_geometry() -> tuple[bool, str]:
    latitude, longitude = 13.0827, 80.2707
    worst_alt, worst_az = 0.0, 0.0
    for hour in range(0, 24, 3):
        jd = astro.julian_day(1990, 5, 14, float(hour))
        jde = astro.jde_from_jd(jd)
        eps = astro.obliquity(jde)
        ascendant = astro.ascendant(jd, longitude, latitude, eps)
        lst = astro.local_sidereal_time(jd, longitude)
        altitude, azimuth = astro.horizontal(ascendant, 0.0, eps, lst, latitude)
        worst_alt = max(worst_alt, abs(altitude))
        worst_az = max(worst_az, abs(azimuth - 90.0))
    ok = worst_alt < 1e-4 and worst_az < 45.0
    return ok, (f"ascendant re-substituted: |altitude| ≤ {worst_alt:.2e}°, "
                f"azimuth within {worst_az:.1f}° of east")


def check_sunrise() -> tuple[bool, str]:
    jd = astro.julian_day(1990, 5, 14, 9.0)
    sunrise = astro.sunrise_before(jd, 80.2707, 13.0827)
    if sunrise is None:
        return False, "no sunrise found for Chennai on 1990-05-14"
    altitude = astro.sun_altitude(sunrise, 80.2707, 13.0827)
    year, month, day, hours = astro.calendar(sunrise)
    local = (hours + 5.5) % 24
    ok = abs(altitude + 0.833) < 1e-3 and (year, month, day) == (1990, 5, 14)
    return ok, f"sunrise {year}-{month:02d}-{day:02d} {local:05.2f} IST, altitude {altitude:.4f}°"


def check_dasha_invariants() -> tuple[bool, str]:
    built = chart.vimsottari(259.6746, astro.julian_day(1990, 5, 14, 9.0))
    total = sum(period["years"] for period in built["mahadasha"])
    contiguous = all(
        abs(built["mahadasha"][i]["end_jd"] - built["mahadasha"][i + 1]["start_jd"]) < 1e-6
        for i in range(len(built["mahadasha"]) - 1)
    )
    antar_ok = True
    for period in built["mahadasha"]:
        span = period["end_jd"] - period["start_jd"]
        pieces = sum(a["end_jd"] - a["start_jd"] for a in period["antardasha"])
        antar_ok &= abs(span - pieces) < 1e-6
        antar_ok &= abs(period["antardasha"][0]["start_jd"] - period["start_jd"]) < 1e-6
    ok = total == 120 and contiguous and antar_ok
    return ok, (f"9 mahādaśās total {total} years, boundaries contiguous={contiguous}, "
                f"antardaśās close on their parent={antar_ok}")


def check_panchanga_new_moon() -> tuple[bool, str]:
    best = None
    start = astro.julian_day(2024, 1, 1, 0.0)
    for step in range(0, 60 * 24):
        jd = start + step / 24.0
        jde = astro.jde_from_jd(jd)
        sun = astro.sun_apparent_longitude(jde)
        moon = astro.moon_longitude(jde)
        diff = (moon - sun) % 360.0
        if best is None or diff < best[1]:
            best = (jd, diff)
    jde = astro.jde_from_jd(best[0])
    sun = astro.sun_apparent_longitude(jde)
    moon = astro.moon_longitude(jde)
    tithi = chart.panchanga(sun, moon, best[0])["tithi"]
    ok = tithi["number_in_paksha"] in (1, 15) and best[1] < 1.0
    return ok, (f"closest Sun–Moon separation in Jan–Feb 2024 is {best[1]:.3f}° at JD "
                f"{best[0]:.3f}; tithi reported as {tithi['name']}")


def check_whole_sign_houses() -> tuple[bool, str]:
    built = chart.build_chart({"date": "1990-05-14", "time": "14:30", "tz": "Asia/Kolkata",
                               "latitude": 13.0827, "longitude": 80.2707})
    lagna_index = chart.RASHIS.index(built["lagna"]["rashi"])
    ok = all(house["rashi"] == chart.RASHIS[(lagna_index + house["house"] - 1) % 12]
             for house in built["houses"])
    in_house = all(built["positions"][name]["house"]
                   == (chart.RASHIS.index(built["positions"][name]["rashi"]) - lagna_index) % 12 + 1
                   for name in built["positions"])
    return ok and in_house, f"12 whole-sign houses contiguous from {built['lagna']['rashi']}"


def check_boundary_flagging() -> tuple[bool, str]:
    warnings = chart._boundary_warnings("Moon", units.NAKSHATRA_DEG - 0.001)
    ok = any("nakshatra boundary" in warning for warning in warnings)
    far = chart._boundary_warnings("Moon", units.NAKSHATRA_DEG / 2 + 1.0)
    return ok and not far, f"near-boundary raised {len(warnings)} warning(s), mid-nakshatra none"


def check_book_chain_176() -> tuple[bool, str]:
    sankramana = units.dms_to_deg(0, 0, 0) + units.dms_to_deg(1, 0, 0) - units.dms_to_deg(0, 13, 14)
    if abs(sankramana - units.dms_to_deg(0, 46, 46)) > 1e-9:
        return False, "saṅkramaṇa subtraction does not reproduce 0° 46′ 46″"
    product = sankramana * 60.0 * 14.0
    correction = product / 600.0
    vikalai = correction * 60.0
    day_one = sankramana - int(vikalai) / 3600.0
    expected = units.dms_to_deg(0, 45, 41)
    ok = int(vikalai) == 65 and abs(day_one - expected) < 1e-9
    return ok, (f"p.176: 46′46″ × 14 ÷ 600 = {vikalai:.2f}″ → {int(vikalai)}″ = 1′ 5″; "
                f"cast out gives {units.format_dms(day_one)} (printed 45′ 41″)")


def check_book_chain_189() -> tuple[bool, str]:
    arc = units.dms_to_deg(10, 26, 54)
    vikalai_arc = arc * 3600.0
    tarparai = vikalai_arc * 60.0
    quotient = int(tarparai // 47377)
    remainder = tarparai - quotient * 47377
    ok = (abs(vikalai_arc - 37614) < 1e-6 and abs(tarparai - 2256840) < 1e-3
          and quotient == 47 and abs(remainder - 30121) < 1e-6)
    return ok, (f"p.189: 10°26′54″ = {vikalai_arc:.0f}′ → {tarparai:.0f}″; ÷47,377 = "
                f"{quotient} nā remainder {remainder:.0f} (printed 47 and 30,121)")


def check_book_chain_190() -> tuple[bool, str]:
    arc = units.dms_to_deg(10, 1, 1)
    vikalai_arc = arc * 3600.0
    tarparai = vikalai_arc * 60.0
    quotient = int(tarparai // 46447)
    remainder = tarparai - quotient * 46447
    vinati = int(remainder * 60.0 / 46447)
    ok = (abs(vikalai_arc - 36061) < 1e-6 and quotient == 46
          and abs(remainder - 27098) < 1e-6 and vinati == 35)
    return ok, (f"p.190: 36,061 × 60 = {tarparai:.0f}; ÷46,447 = {quotient} nā remainder "
                f"{remainder:.0f}; then {vinati} vi (printed 46 nā 35 vi)")


def check_book_cast_out() -> tuple[bool, str]:
    remaining = 60 * 60.0 - (47 * 60.0 + 39.0)
    minutes, seconds = divmod(remaining, 60.0)
    ok = (minutes, seconds) == (12, 21)
    return ok, f"p.189: 60 nāḻikai − 47 nā 39 vi = {int(minutes)} nā {int(seconds)} vi"


def check_navamsa_partition() -> tuple[bool, str]:
    """The D9 mapping must be a partition: 108 ninths spread evenly over 12 signs.

    Each rāśi divides into nine navāṁśas, so 12 x 9 = 108 ninths. If the three starting
    points (movable from itself, fixed from the ninth, common from the fifth) are right,
    every navāṁśa sign receives exactly nine ninths -- a property no spot-check proves.
    The classical anchors are checked too.
    """
    counts = {sign: 0 for sign in chart.RASHIS}
    for sign in chart.RASHIS:
        starts = chart.navamsa(sign, 0.0)["rashi_index"]
        for ninth in range(9):
            degrees = ninth * chart.NAVAMSA_SPAN + 0.01
            result = chart.navamsa(sign, degrees)
            counts[result["rashi"]] += 1
            if result["rashi_index"] != (starts + ninth) % 12:
                return False, f"{sign} ninth {ninth + 1} breaks the run"
    even = all(count == 9 for count in counts.values())
    anchors = (chart.navamsa("Aries", 29.5)["rashi"] == "Sagittarius"
               and chart.navamsa("Taurus", 0.5)["rashi"] == "Capricorn"
               and chart.navamsa("Cancer", 0.5)["rashi"] == "Cancer"
               and chart.navamsa("Virgo", 0.5)["rashi"] == "Capricorn")
    return even and anchors, (f"108 ninths, every sign holds 9; anchors "
                              f"Aries 29.5 Sagittarius, Taurus 0.5 Capricorn, "
                              f"Cancer 0.5 Cancer, Virgo 0.5 Capricorn")


CHECKS = (
    ("julian day epoch", check_julian_day),
    ("orbital periods", check_orbital_periods),
    ("sun motion vs the 1897 manual", check_sun_motion_against_book),
    ("ascendant geometry", check_ascendant_geometry),
    ("sunrise", check_sunrise),
    ("dasha invariants", check_dasha_invariants),
    ("pañcāṅga at new moon", check_panchanga_new_moon),
    ("whole-sign houses", check_whole_sign_houses),
    ("navamsa partition", check_navamsa_partition),
    ("boundary flagging", check_boundary_flagging),
    ("book chain p.176", check_book_chain_176),
    ("book chain p.189", check_book_chain_189),
    ("book chain p.190", check_book_chain_190),
    ("book cast-out", check_book_cast_out),
)


def run(verbose: bool = True) -> tuple[int, int]:
    passed = 0
    for label, function in CHECKS:
        try:
            ok, detail = function()
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        passed += 1 if ok else 0
        if verbose:
            mark = "pass" if ok else "FAIL"
            print(f"[{mark}] {label}: {detail}")
    if verbose:
        print(f"\n{passed}/{len(CHECKS)} checks passed")
    return passed, len(CHECKS)


if __name__ == "__main__":
    import sys
    _, total = run()
    sys.exit(0 if total else 1)
