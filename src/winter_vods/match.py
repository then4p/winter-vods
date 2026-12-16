"""Match broadcaster VODs to IBU races.

A VOD matches a race when it:
  * is not a junior/para/summer/highlights/accessibility duplicate,
  * was published between 12 h before (ARD stamps livestream pages early) and
    7 days after the race start,
  * names the same discipline and gender (German keywords),
  * and, if its title carries a date ("vom 22. März"), that date is race day.
Venue mention, re-live wording and closeness in time add to the score; each VOD
is assigned to at most one race, and each race gets at most one VOD per channel.
"""

import re
import unicodedata
from collections import defaultdict
from datetime import timedelta

from .ibu import ts
from .vods import Vod

THRESHOLD = 8
EXCLUDE = re.compile(r"junior|jugend|\bpara\b|paralympic|sommer|loop[\s-]?one|city[\s-]?biathlon|"
                     r"zusammenfassung|audiodeskription|gebärdensprache|ibu[\s-]?cup|"
                     r"biathlon nation|ohne gewehr|team challenge|trailer|"
                     # other sports from the Sportschau Wintersport show
                     r"langlauf|skisprung|skispringen|skiflug|kombin|bob\b|zweierbob|viererbob|monobob|rodel|"
                     r"skeleton|slalom|abfahrt|super-?g\b|alpin|eisschnell|eiskunst|snowboard|ski-?cross|"
                     r"freestyle|curling|eishockey", re.I)
# ZDF files full re-lives under the show "Wintersport - Highlight-Videos", so only the title counts here
HIGHLIGHT = re.compile(r"highlight", re.I)
RELIVE = re.compile(r"re-?live|komplett|gesamte|ganze|voller länge", re.I)
MONTHS = {"januar": 1, "jänner": 1, "februar": 2, "märz": 3, "maerz": 3, "april": 4,
          "oktober": 10, "november": 11, "dezember": 12}
DATE_WORD = re.compile(r"(\d{1,2})\.\s*(" + "|".join(MONTHS) + ")", re.I)
DATE_NUM = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.")


def discipline(text: str) -> str | None:
    t = text.lower()
    if re.search(r"single[\s-]*mixed", t):
        return "MXSR"
    if "mixed" in t and "staffel" in t:
        return "MXRL"
    for word, code in (("staffel", "RL"), ("massenstart", "MS"), ("verfolgung", "PU"), ("sprint", "SP")):
        if word in t:
            return code
    if re.search(r"verkürzte?s?\s+einzel|kurze?s?\s+einzel", t):
        return "SI"
    return "IN" if "einzel" in t else None


def gender(text: str) -> str | None:
    t = text.lower()
    m = bool(re.search(r"männer|herren|biathleten\b", t))
    w = bool(re.search(r"frauen|damen|biathletinnen", t))
    return "X" if m and w else "SM" if m else "SW" if w else None


def race_code(race: dict) -> str:
    d = race["DisciplineId"]
    return "MX" + ("SR" if d == "SR" else "RL") if race["catId"] == "MX" else d


def fold(s: str) -> str:
    """Lowercase ASCII, both with German (ö->oe) and plain (ö->o) folding."""
    s = s.lower()
    de = s.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return " ".join(unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode() for x in (de, s))


def venue_tokens(race: dict) -> set[str]:
    ev = race.get("Event") or {}
    name = f"{ev.get('ShortDescription') or ''} {ev.get('Organizer') or ''}"
    return set(re.findall(r"[a-z]{4,}", fold(name))) - {"biathlon", "arena", "stadium", "grand"}


def title_dates(text: str) -> set[tuple[int, int]]:
    return ({(int(d), MONTHS[m.lower()]) for d, m in DATE_WORD.findall(text)}
            | {(int(d), int(m)) for d, m in DATE_NUM.findall(text)})


def score(race: dict, vod: Vod, all_venues: set[str]) -> float | None:
    head = f"{vod.title} {vod.topic}"
    if EXCLUDE.search(head) or HIGHLIGHT.search(vod.title):
        return None
    start = ts(race["StartTime"])
    hours = (vod.aired - start).total_seconds() / 3600
    if not -12 <= hours <= 24 * 7:
        return None
    code = race_code(race)
    disc = discipline(head) or discipline(vod.description)
    if disc != code and {disc, code} != {"IN", "SI"}:
        return None
    if race["catId"] != "MX" and (gender(head) or gender(vod.description)) != race["catId"]:
        return None
    local = start + timedelta(hours=race.get("LocalUTCOffset") or 0)
    s = 10 - abs(hours) / 24 + (0.5 if disc == code else 0)
    if dates := title_dates(head):
        if (local.day, local.month) not in dates:
            return None
        s += 4
    text, own = fold(f"{head} {vod.description}"), venue_tokens(race)
    if any(t in text for t in own):
        s += 3
    elif any(t in text for t in all_venues - own):
        s -= 4
    if RELIVE.search(f"{head} {vod.description}"):
        s += 2
    return s


def match(races: list[dict], vods: list[Vod]) -> dict[str, list[Vod]]:
    all_venues = set().union(*map(venue_tokens, races)) if races else set()
    pairs = sorted(((s, r["RaceId"], i) for r in races for i, v in enumerate(vods)
                    if (s := score(r, v, all_venues)) is not None and s >= THRESHOLD), reverse=True)
    out: dict[str, list[Vod]] = defaultdict(list)
    used: set[int] = set()
    for _, rid, i in pairs:
        if i not in used and all(v.channel != vods[i].channel for v in out[rid]):
            used.add(i)
            out[rid].append(vods[i])
    return out
