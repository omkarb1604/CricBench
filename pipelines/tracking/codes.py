"""Original local codebook for trajectory data. Direction and length labels remain hypotheses."""
import math
import re


ZONE_NAMES = {
    1: "Backward square leg",
    2: "Fine leg",
    3: "Third man",
    4: "Point",
    5: "Cover",
    6: "Mid-off",
    7: "Mid-on",
    8: "Mid-wicket",
}

DISTANCE_NAMES = {
    1: "On pitch",
    2: "Near pitch",
    3: "Near 30-yard circle",
    4: "In the deep",
    5: "Boundary",
}

# ---------------------------------------------------------------------------
# ZAD parsing
# ---------------------------------------------------------------------------


def _parse_zad(zad_str):
    if zad_str is None or str(zad_str).strip() == "":
        return None, None, None, None, None
    try:
        parts = [x.strip() for x in str(zad_str).split(",")]
        if len(parts) == 3:
            z, ang, d = int(parts[0]), int(parts[1]), int(parts[2])
            return z, ZONE_NAMES.get(z, f"Unknown Zone {z}"), ang, d, DISTANCE_NAMES.get(d, f"Unknown Distance {d}")
    except (TypeError, ValueError):
        pass
    return None, None, None, None, None


# ---------------------------------------------------------------------------
# Ball_Line_Length parsing
# ---------------------------------------------------------------------------


def _classify_stump_line(p1, style):
    if p1 is None:
        return None
    p1 = int(p1)
    if style == "R":
        if p1 <= 12:  return "Wide outside off"
        if p1 <= 15:  return "Outside off"
        if p1 <= 17:  return "Off stump"
        if p1 <= 21:  return "Middle"
        if p1 <= 23:  return "Leg stump"
        return "Down leg"
    else:  # Left-handed
        if p1 <= 15:  return "Down leg"
        if p1 <= 19:  return "Leg stump"
        if p1 <= 21:  return "Middle"
        if p1 <= 24:  return "Off stump"
        if p1 <= 26:  return "Outside off"
        return "Wide outside off"


def _classify_stump_height(p2):
    if p2 is None:
        return None
    p2 = int(p2)
    if p2 <= 4:   return "Below stumps"
    if p2 <= 7:   return "Stump height"
    if p2 <= 11:  return "Waist height"
    if p2 <= 15:  return "Chest height"
    return "Head & above"


def _classify_pitch_line(p6, style):
    if p6 is None:
        return None
    p6 = int(p6)
    if style == "R":
        if p6 <= 11:  return "Wide outside off"
        if p6 <= 13:  return "Outside off"
        if p6 <= 14:  return "Off stump"
        if p6 <= 17:  return "Middle"
        if p6 <= 19:  return "Leg stump"
        return "Down leg"
    else:
        if p6 <= 15:  return "Down leg"
        if p6 <= 18:  return "Leg stump"
        if p6 <= 20:  return "Middle"
        if p6 <= 22:  return "Off stump"
        if p6 <= 24:  return "Outside off"
        return "Wide outside off"


def _classify_pitch_length(p5):
    if p5 is None:
        return None
    p5 = int(p5)
    if p5 <= 28:  return "Yorker"
    if p5 <= 36:  return "Full"
    if p5 <= 43:  return "Good length"
    if p5 <= 50:  return "Short"
    return "Bouncer"


def coordinates(raw):
    """Only complete 4- and 6-token layouts have an established local interpretation."""
    if not raw or not raw.strip():
        return "missing", (None,) * 6
    parts = [x.strip() for x in raw.split(",")]
    if len(parts) in (4, 6) and all(re.fullmatch(r"-?\d+", x) for x in parts):
        return f"codes_{len(parts)}", tuple(map(int, parts)) + (None,) * (6-len(parts))
    if not parts[0] and len(parts) in (3, 5):
        return "leading_blank", (None,) * 6
    return "unsupported", (None,) * 6


def speed(raw):
    text = (raw or "").strip().lower()
    if not text:
        return None, "missing"
    if text.endswith("mph"):
        return None, "mph_unverified"
    try:
        value = float(text.removesuffix("kph").strip())
    except ValueError:
        return None, "invalid"
    return (value, "kph") if value > 0 and math.isfinite(value) else (None, "invalid")


def derive(row):
    layout, (p1,p2,p3,p4,p5,p6) = coordinates(row.get("Ball_Line_Length"))
    hand = row.get("Batsman_Style")
    detail = set((row.get("Detail") or "").lower().split("+"))
    wide = "wd" in detail
    noball = bool({"nb","noball"} & detail)
    return (*speed(row.get("Ball_Speed")), wide, noball, not wide, not (wide or noball),
            layout, p1,p2,p3,p4,p5,p6, p1-p6 if p6 is not None else None,
            _classify_stump_line(p1, hand) if hand in ("R","L") else None,
            _classify_stump_height(p2),
            _classify_pitch_line(p6, hand) if hand in ("R","L") else None,
            _classify_pitch_length(p5), *_parse_zad(row.get("ZAD")))
