"""Sexagesimal helpers for the angle and time units this corpus actually uses.

The 1897 manual in ``knowledge/jyotisha-ganita-1897`` does all of its arithmetic in
pākai / kalai / vikalai (angle) and nāḻikai / vināṭi / taṟparai (time), with

    30 pākai  = 1 rāśi        60 kalai   = 1 pākai      60 vikalai = 1 kalai
    60 vināṭi = 1 nāḻikai     60 taṟparai= 1 vināṭi

and the working identity that the sun moves 1 kalai per nāḻikai, so a nāḻikai
converts to a kalai without any factor. These functions exist so the calculator can
print positions the way the source texts print them, and so the book's own worked
examples can be reproduced exactly in the test suite.
"""

from __future__ import annotations

import math

RASHI_DEG = 30.0
NAKSHATRA_DEG = 360.0 / 27.0
PADA_DEG = NAKSHATRA_DEG / 4.0


def dms_to_deg(deg: float, minute: float = 0.0, second: float = 0.0) -> float:
    """Convert a rāśi-based triple (pākai, kalai, vikalai) to decimal degrees."""
    return deg + minute / 60.0 + second / 3600.0


def deg_to_dms(value: float) -> tuple[int, int, float]:
    """Split decimal degrees into (whole, minutes, seconds) with no rounding applied."""
    sign = -1 if value < 0 else 1
    value = abs(value)
    whole = int(value)
    rest = (value - whole) * 60.0
    minute = int(rest)
    second = (rest - minute) * 60.0
    return sign * whole, minute, second


def format_dms(value: float) -> str:
    """Render decimal degrees as ``10° 21′ 46″``, truncating like the source does."""
    whole, minute, second = deg_to_dms(value)
    return f"{whole}° {minute:02d}′ {second:05.2f}″"


def format_rashi(value: float) -> str:
    """Render an absolute longitude as the corpus writes it: rāśi plus pākai."""
    value = normalise(value)
    rashi = int(value // RASHI_DEG) + 1
    return f"{rashi} rāśi {format_dms(value - (rashi - 1) * RASHI_DEG)}"


def format_nalikai(value: float) -> str:
    """Render a time span given in nāḻikai as ``12 nā 21 vi``."""
    whole = int(value)
    vinati = (value - whole) * 60.0
    return f"{whole} nā {vinati:04.2f} vi"


def normalise(value: float, period: float = 360.0) -> float:
    """Reduce an angle into ``[0, period)``."""
    return value % period


def separation(a: float, b: float, period: float = 360.0) -> float:
    """Shortest angular distance between two angles, always non-negative."""
    delta = abs((a - b) % period)
    return min(delta, period - delta)


def cast_out(value: float, modulus: float = RASHI_DEG * 12) -> tuple[int, float]:
    """Divide by a modulus, returning (quotient, remainder) as the tables do."""
    quotient = int(value // modulus)
    return quotient, value - quotient * modulus


def rashi_index(longitude: float) -> int:
    """Zero-based rāśi index for an absolute sidereal longitude."""
    return int(normalise(longitude) // RASHI_DEG)


def nakshatra_index(longitude: float) -> int:
    """Zero-based nakshatra index for an absolute sidereal longitude."""
    return int(normalise(longitude) // NAKSHATRA_DEG) % 27


def pada(longitude: float) -> int:
    """One-based quarter (pada) of the nakshatra containing the longitude."""
    offset = normalise(longitude) % NAKSHATRA_DEG
    return int(offset // PADA_DEG) + 1


def deg_to_radians(value: float) -> float:
    return math.radians(value)


def to_float(value, default=0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default
