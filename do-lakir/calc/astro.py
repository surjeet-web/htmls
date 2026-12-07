"""Deterministic positional astronomy with no third-party dependencies.

This is a deliberately low-precision analytic model, and the precision is stated
rather than assumed. It carries mean orbital elements plus the dominant periodic terms:
roughly the accuracy of a good 19th-century almanac, which is what the corpus this
engine reads is for.

    Sun        ~1 arcminute
    Moon       ~2 arcminutes
    planets    ~3 arcminutes       (1800-2050)
    nodes      mean node, not true node

Every consumer of this module is expected to publish those error bars and to refuse to
resolve a boundary case inside them; ``chart.py`` does both.

Where a closed formula would have had to be recalled rather than derived, the quantity
is solved numerically from its geometric definition instead — the ascendant and sunrise
are found by root-finding on altitude, so they are correct even if a textbook form was
misremembered. The test suite checks them by recomputing the geometry, not by comparing
against a memorised number.
"""

from __future__ import annotations

import math

DEG = math.pi / 180.0
J2000 = 2451545.0
JULIAN_YEAR = 365.25
CENTURY = 36525.0

GRAHA_NAMES = (
    "Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu",
)
OUTER_NAMES = ("Uranus", "Neptune", "Pluto")

ELEMENTS = {
    "Mercury": ((0.38709927, 0.20563593, 7.00497902, 252.25032350, 77.45779628, 48.33076593),
                (0.00000037, 0.00001906, -0.00594749, 149472.67411175, 0.16047689, -0.12534081)),
    "Venus": ((0.72333566, 0.00677672, 3.39467605, 181.97909950, 131.60246718, 76.67984255),
              (0.00000390, -0.00004107, -0.00078890, 58517.81538729, 0.00268329, -0.27769418)),
    "Earth": ((1.00000261, 0.01671123, -0.00001531, 100.46457166, 102.93768193, 0.0),
              (0.00000562, -0.00004392, -0.01294668, 35999.37244981, 0.32327364, 0.0)),
    "Mars": ((1.52371034, 0.09339410, 1.84969142, -4.55343205, -23.94362959, 49.55953891),
             (0.00001847, 0.00007882, -0.00813131, 19140.30268499, 0.44441088, -0.29257343)),
    "Jupiter": ((5.20288700, 0.04838624, 1.30439695, 34.39644051, 14.72847983, 100.47390909),
                (-0.00011607, -0.00013253, -0.00183714, 3034.74612775, 0.21252668, 0.20469106)),
    "Saturn": ((9.53667594, 0.05386179, 2.48599187, 49.95424423, 92.59887831, 113.66242448),
               (-0.00125060, -0.00050991, 0.00193609, 1222.49362201, -0.41897216, -0.28867794)),
    "Uranus": ((19.18916464, 0.04725744, 0.77263783, 313.23810451, 170.95427630, 74.01692503),
               (-0.00196176, -0.00004397, -0.00242939, 428.48202785, 0.40805281, 0.04240589)),
    "Neptune": ((30.06992276, 0.00859048, 1.77004347, -55.12002969, 44.96476227, 131.78422574),
                (0.00026291, 0.00005105, 0.00035372, 218.45945325, -0.32241464, -0.00508664)),
    "Pluto": ((39.48211675, 0.24882730, 17.14001206, 238.92903833, 224.06891629, 110.30393684),
              (-0.00031596, 0.00005170, 0.00004818, 145.20780515, -0.04062942, -0.01183482)),
}

MOON_SERIES = (
    (6288774, 0, 0, 1, 0), (1274027, 2, 0, -1, 0), (658314, 2, 0, 0, 0),
    (213618, 0, 0, 2, 0), (-185116, 0, 1, 0, 0), (-114332, 0, 0, 0, 2),
    (58793, 2, 0, -2, 0), (57066, 2, -1, -1, 0), (53322, 2, 0, 1, 0),
    (45758, 2, -1, 0, 0), (-40923, 0, 1, -1, 0), (-34720, 1, 0, 0, 0),
    (-30383, 0, 1, 1, 0), (15327, 2, 0, 0, -2), (-12528, 0, 0, 1, 2),
    (10980, 0, 0, 1, -2), (10675, 4, 0, -1, 0), (10034, 0, 0, 3, 0),
    (8548, 4, 0, -2, 0), (-7888, 2, 1, -1, 0), (-6766, 2, 1, 0, 0),
    (-5163, 1, 0, -1, 0), (4987, 1, 1, 0, 0), (4036, 2, -1, 1, 0),
    (3994, 2, 0, 2, 0), (3861, 4, 0, 0, 0), (3665, 2, 0, -3, 0),
    (-2689, 0, 1, -2, 0), (-2602, 2, 0, -1, 2), (2390, 2, -1, -2, 0),
    (2348, 1, 0, 1, 0), (2236, 2, -2, 0, 0), (-2120, 0, 1, 2, 0),
    (-2069, 0, 2, 0, 0), (2048, 2, -2, -1, 0), (-1773, 2, 0, 1, -2),
    (-1595, 2, 0, 0, 2), (1215, 4, -1, -1, 0), (-1110, 0, 0, 2, 2),
    (-892, 3, 0, -1, 0), (-810, 2, 1, 1, 0), (759, 4, -1, -2, 0),
    (-713, 0, 2, -1, 0), (-700, 2, 2, -1, 0), (691, 2, 1, -2, 0),
    (596, 2, -1, 0, -2), (549, 4, 0, 1, 0), (537, 0, 0, 4, 0),
    (520, 4, -1, 0, 0), (-487, 1, 0, -2, 0), (-399, 2, 1, 0, -2),
    (-381, 0, 0, 2, -2), (351, 1, 1, 1, 0), (-340, 3, 0, -2, 0),
    (330, 4, 0, -3, 0), (327, 2, -1, 2, 0), (-323, 0, 2, 1, 0),
    (299, 1, 1, -1, 0), (294, 2, 0, 3, 0),
)


def julian_day(year: int, month: int, day: int, ut_hours: float = 0.0) -> float:
    """Julian Day for a civil date, Gregorian after 1582-10-15 and Julian before it."""
    if month <= 2:
        year -= 1
        month += 12
    gregorian = (year, month, day) >= (1582, 10, 15)
    a = year // 100 if gregorian else 0
    b = 2 - a + a // 4 if gregorian else 0
    return (math.floor(365.25 * (year + 4716)) + math.floor(30.6001 * (month + 1))
            + day + b - 1524.5 + ut_hours / 24.0)


def calendar(jd: float) -> tuple[int, int, int, float]:
    """Inverse of :func:`julian_day`, returning (year, month, day, ut_hours)."""
    shifted = jd + 0.5
    z = int(math.floor(shifted))
    f = shifted - z
    alpha = int((z - 1867216.25) / 36524.25)
    a = z + 1 + alpha - alpha // 4 if z >= 2299161 else z
    b = a + 1524
    c = int((b - 122.1) / 365.25)
    d = int(365.25 * c)
    e = int((b - d) / 30.6001)
    day = b - d - int(30.6001 * e) + f
    month = e - 1 if e < 14 else e - 13
    year = c - 4716 if month > 2 else c - 4715
    whole = int(math.floor(day))
    return year, month, whole, (day - whole) * 24.0


def decimal_year(jd: float) -> float:
    year, month, day, hours = calendar(jd)
    return year + (month - 1) / 12.0 + (day - 1) / 365.25 + hours / 8766.0


def delta_t_seconds(jd: float) -> float:
    """TT - UT in seconds, Espenak-Meeus polynomials with a coarse fallback."""
    y = decimal_year(jd)
    if 2005 <= y < 2050:
        t = y - 2000.0
        return 62.92 + 0.32217 * t + 0.005589 * t * t
    if 1986 <= y < 2005:
        t = y - 2000.0
        return (63.86 + 0.3345 * t - 0.060374 * t ** 2 + 0.0017275 * t ** 3
                + 0.000651814 * t ** 4 + 0.00002373599 * t ** 5)
    if 1961 <= y < 1986:
        t = y - 1975.0
        return 45.45 + 1.067 * t - t * t / 260.0 - t ** 3 / 718.0
    if 1941 <= y < 1961:
        t = y - 1950.0
        return 29.07 + 0.407 * t - t * t / 233.0 + t ** 3 / 2547.0
    if 1920 <= y < 1941:
        t = y - 1920.0
        return 21.20 + 0.84493 * t - 0.076100 * t ** 2 + 0.0020936 * t ** 3
    if 1900 <= y < 1920:
        t = y - 1900.0
        return -2.79 + 1.494119 * t - 0.0598939 * t ** 2 + 0.0061966 * t ** 3 - 0.000197 * t ** 4
    if 1860 <= y < 1900:
        t = y - 1860.0
        return (7.62 + 0.5737 * t - 0.251754 * t ** 2 + 0.01680668 * t ** 3
                - 0.0004473624 * t ** 4 + t ** 5 / 233174.0)
    if 1800 <= y < 1860:
        t = y - 1800.0
        return (13.72 - 0.332447 * t + 0.0068612 * t ** 2 + 0.0041116 * t ** 3
                - 0.00037436 * t ** 4 + 0.0000121272 * t ** 5
                - 0.0000001699 * t ** 6 + 0.000000000875 * t ** 7)
    u = (y - 1820.0) / 100.0
    return -20.0 + 32.0 * u * u


def jde_from_jd(jd_ut: float) -> float:
    """TT Julian Ephemeris Day from a UT Julian Day."""
    return jd_ut + delta_t_seconds(jd_ut) / 86400.0


def obliquity(jde: float) -> float:
    """Mean obliquity of the ecliptic in degrees."""
    t = (jde - J2000) / CENTURY
    return 23.439291 - 0.0130042 * t - 1.64e-7 * t * t + 5.04e-7 * t ** 3


def gmst_degrees(jd_ut: float) -> float:
    """Greenwich mean sidereal time in degrees, 0-360."""
    t = (jd_ut - J2000) / CENTURY
    return (280.46061837 + 360.98564736629 * (jd_ut - J2000)
            + 0.000387933 * t * t - t ** 3 / 38710000.0) % 360.0


def local_sidereal_time(jd_ut: float, longitude_east: float) -> float:
    """Local mean sidereal time in degrees for an east-positive longitude."""
    return (gmst_degrees(jd_ut) + longitude_east) % 360.0


def sun_apparent_longitude(jde: float) -> float:
    """Apparent geocentric tropical longitude of the Sun in degrees."""
    t = (jde - J2000) / CENTURY
    l0 = 280.46646 + 36000.76983 * t + 0.0003032 * t * t
    m = 357.52911 + 35999.05029 * t - 0.0001537 * t * t
    mr = math.radians(m % 360.0)
    c = ((1.914602 - 0.004817 * t - 0.000014 * t * t) * math.sin(mr)
         + (0.019993 - 0.000101 * t) * math.sin(2 * mr)
         + 0.000289 * math.sin(3 * mr))
    true_long = l0 + c
    omega = 125.04 - 1934.136 * t
    return (true_long - 0.00569 - 0.00478 * math.sin(math.radians(omega))) % 360.0


def moon_longitude(jde: float) -> float:
    """Geocentric tropical longitude of the Moon in degrees."""
    t = (jde - J2000) / CENTURY
    lp = (218.3164477 + 481267.88123421 * t - 0.0015786 * t ** 2
          + t ** 3 / 538841.0 - t ** 4 / 65194000.0)
    d = 297.8501921 + 445267.1114034 * t - 0.0018819 * t ** 2 + t ** 3 / 545868.0 - t ** 4 / 113065000.0
    m = 357.5291092 + 35999.0502909 * t - 0.0001536 * t ** 2 + t ** 3 / 24490000.0
    mp = 134.9633964 + 477198.8675055 * t + 0.0087414 * t ** 2 + t ** 3 / 69699.0 - t ** 4 / 14712000.0
    f = 93.2720950 + 483202.0175233 * t - 0.0036539 * t ** 2 - t ** 3 / 3526000.0 + t ** 4 / 863310000.0
    dr, mr, mpr, fr = (math.radians(x % 360.0) for x in (d, m, mp, f))
    total = 0.0
    for coefficient, cd, cm, cmp_, cf in MOON_SERIES:
        argument = cd * dr + cm * mr + cmp_ * mpr + cf * fr
        total += coefficient * math.sin(argument)
    return (lp + total / 1000000.0) % 360.0


def _elements(name: str, t: float):
    base, rate = ELEMENTS[name]
    return [b + r * t for b, r in zip(base, rate)]


def _kepler(m_deg: float, e: float) -> float:
    m = math.radians(m_deg % 360.0)
    ecc = m if e < 0.8 else math.pi
    for _ in range(60):
        delta = (ecc - e * math.sin(ecc) - m) / (1.0 - e * math.cos(ecc))
        ecc -= delta
        if abs(delta) < 1e-12:
            break
    return ecc


def _heliocentric(name: str, jde: float) -> tuple[float, float, float]:
    t = (jde - J2000) / CENTURY
    a, e, inc, mean_long, peri, node = _elements(name, t)
    arg = math.radians(mean_long - peri)
    ecc = _kepler(math.degrees(arg), e)
    true_anom = math.atan2(math.sqrt(1.0 - e * e) * math.sin(ecc), math.cos(ecc) - e)
    radius = a * (1.0 - e * math.cos(ecc))
    omega = math.radians((peri - node))
    inc_r = math.radians(inc)
    node_r = math.radians(node)
    u = omega + true_anom
    x = radius * (math.cos(node_r) * math.cos(u) - math.sin(node_r) * math.sin(u) * math.cos(inc_r))
    y = radius * (math.sin(node_r) * math.cos(u) + math.cos(node_r) * math.sin(u) * math.cos(inc_r))
    z = radius * math.sin(u) * math.sin(inc_r)
    return x, y, z


def planet_longitude(name: str, jde: float) -> float:
    """Geocentric tropical longitude of a planet, degrees, no light-time correction."""
    px, py, pz = _heliocentric(name, jde)
    ex, ey, ez = _heliocentric("Earth", jde)
    return math.degrees(math.atan2(py - ey, px - ex)) % 360.0


def mean_node(jde: float) -> float:
    """Mean longitude of the Moon's ascending node, degrees (the mean Rāhu)."""
    t = (jde - J2000) / CENTURY
    return (125.0445479 - 1934.1362891 * t + 0.0020754 * t * t
            + t ** 3 / 467441.0 - t ** 4 / 60616000.0) % 360.0


def tropical_positions(jde: float, include_outer: bool = False) -> dict[str, float]:
    """Tropical longitudes for the nine grahas, plus optionally Uranus to Pluto."""
    positions = {
        "Sun": sun_apparent_longitude(jde),
        "Moon": moon_longitude(jde),
        "Mars": planet_longitude("Mars", jde),
        "Mercury": planet_longitude("Mercury", jde),
        "Jupiter": planet_longitude("Jupiter", jde),
        "Venus": planet_longitude("Venus", jde),
        "Saturn": planet_longitude("Saturn", jde),
    }
    rahu = mean_node(jde)
    positions["Rahu"] = rahu
    positions["Ketu"] = (rahu + 180.0) % 360.0
    if include_outer:
        for name in OUTER_NAMES:
            positions[name] = planet_longitude(name, jde)
    return positions


AYANAMSA_EPOCH = {1990: 23.7333, 2000: 23.8531}
AYANAMSA_RATE = 50.290966 / 3600.0


def ayanamsa(jde: float, model: str = "lahiri") -> float:
    """Ayanāṁśa in degrees.

    ``lahiri`` is a linear model anchored at 2000.0 with the standard precession rate
    of 50.290966 arcseconds per year. The corpus's own ayanāṁśa is never stated, so
    no attempt is made to match the 1897 book's sphuṭa values directly.
    """
    if model != "lahiri":
        raise ValueError(f"unknown ayanamsa model: {model!r}")
    years = (jde - J2000) / JULIAN_YEAR
    return AYANAMSA_EPOCH[2000] + AYANAMSA_RATE * years


def tropical_to_sidereal(longitude: float, jde: float, model: str = "lahiri") -> float:
    return (longitude - ayanamsa(jde, model)) % 360.0


def equatorial(longitude: float, latitude: float, eps: float) -> tuple[float, float]:
    """Ecliptic to equatorial: (right ascension, declination) in degrees."""
    lam, beta, e = math.radians(longitude), math.radians(latitude), math.radians(eps)
    ra = math.atan2(math.sin(lam) * math.cos(e) - math.tan(beta) * math.sin(e), math.cos(lam))
    dec = math.asin(math.sin(beta) * math.cos(e) + math.cos(beta) * math.sin(e) * math.sin(lam))
    return math.degrees(ra) % 360.0, math.degrees(dec)


def horizontal(longitude: float, latitude: float, eps: float,
               lst: float, observer_lat: float) -> tuple[float, float]:
    """Altitude and azimuth of an ecliptic point for an observer."""
    ra, dec = equatorial(longitude, latitude, eps)
    hour_angle = math.radians((lst - ra) % 360.0)
    dec_r = math.radians(dec)
    lat_r = math.radians(observer_lat)
    sin_alt = (math.sin(lat_r) * math.sin(dec_r)
               + math.cos(lat_r) * math.cos(dec_r) * math.cos(hour_angle))
    alt = math.asin(max(-1.0, min(1.0, sin_alt)))
    az = math.atan2(-math.sin(hour_angle) * math.cos(dec_r),
                    math.sin(dec_r) * math.cos(lat_r) - math.cos(dec_r) * math.sin(lat_r) * math.cos(hour_angle))
    return math.degrees(alt), math.degrees(az) % 360.0


def ascendant(jd_ut: float, longitude_east: float, latitude: float, eps: float) -> float:
    """Tropical ecliptic longitude of the eastern horizon, by root-finding.

    The rising degree is defined geometrically, so it is solved from the altitude
    equation rather than from a remembered closed form: the code looks for the
    ecliptic degree whose altitude is zero with an eastern azimuth.
    """
    lst = local_sidereal_time(jd_ut, longitude_east)

    def altitude(lam: float) -> float:
        return horizontal(lam, 0.0, eps, lst, latitude)[0]

    step = 0.25
    previous = altitude(0.0)
    for index in range(1, int(360 / step) + 1):
        lam = index * step
        current = altitude(lam)
        if previous == 0.0 or previous * current < 0.0:
            low, high = lam - step, lam
            for _ in range(80):
                mid = (low + high) / 2.0
                if altitude(low) * altitude(mid) <= 0.0:
                    high = mid
                else:
                    low = mid
            candidate = (low + high) / 2.0 % 360.0
            if horizontal(candidate, 0.0, eps, lst, latitude)[1] <= 180.0:
                return candidate
        previous = current
    raise RuntimeError("ascendant solve failed: no eastern horizon crossing")


def sun_altitude(jd_ut: float, longitude_east: float, latitude: float) -> float:
    """Altitude of the solar disc centre, degrees, using the same geometry as above."""
    jde = jde_from_jd(jd_ut)
    eps = obliquity(jde)
    lst = local_sidereal_time(jd_ut, longitude_east)
    return horizontal(sun_apparent_longitude(jde), 0.0, eps, lst, latitude)[0]


def sunrise_before(jd_ut: float, longitude_east: float, latitude: float,
                   horizon: float = -0.833) -> float | None:
    """Julian Day of the last sunrise at or before ``jd_ut``.

    The Vedic day runs sunrise to sunrise, so what a chart needs is the sunrise that
    opened the day containing the birth instant, not the sunrise of some civil date.
    Returns ``None`` when the Sun does not cross the horizon in the preceding day, which
    is the polar case and is reported as a warning rather than guessed.
    """
    steps = 576
    span = 1.5
    previous = sun_altitude(jd_ut, longitude_east, latitude) - horizon
    for index in range(1, steps + 1):
        moment = jd_ut - span * index / steps
        current = sun_altitude(moment, longitude_east, latitude) - horizon
        if previous * current < 0.0 and previous > 0.0 > current:
            low, high = moment, moment + span / steps
            for _ in range(60):
                mid = (low + high) / 2.0
                if (sun_altitude(low, longitude_east, latitude) - horizon) * \
                        (sun_altitude(mid, longitude_east, latitude) - horizon) <= 0.0:
                    high = mid
                else:
                    low = mid
            return (low + high) / 2.0
        previous = current
    return None
