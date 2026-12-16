from datetime import datetime

from winter_vods.match import discipline, gender, match
from winter_vods.vods import Vod


def race(rid, start, desc, venue, offset=1):
    return {"RaceId": rid, "catId": rid[-4:-2], "DisciplineId": rid[-2:], "StartTime": start,
            "Description": desc, "LocalUTCOffset": offset, "Event": {"ShortDescription": venue}}


def vod(title, aired, minutes=90, channel="ARD", description="", topic=""):
    return Vod(channel, title, topic, description, datetime.fromisoformat(aired), minutes * 60, "u")


KON_SMIN = race("BT2627SWRLCP01SMIN", "2026-11-26T15:15:00Z", "Men 20 km Individual", "Kontiolahti", 2)
KON_SWIN = race("BT2627SWRLCP01SWIN", "2026-11-27T15:15:00Z", "Women 15 km Individual", "Kontiolahti", 2)
OSL_SWMS = race("BT2526SWRLCP09SWMS", "2026-03-22T12:30:00Z", "Women 12.5 km Mass Start", "Oslo Holmenkollen")
OSL_SMMS = race("BT2526SWRLCP09SMMS", "2026-03-22T15:00:00Z", "Men 15 km Mass Start", "Oslo Holmenkollen")
OST_MXSR = race("BT2526SWRLCP01MXSR", "2025-11-30T09:00:00Z", "Single Mixed Relay", "Oestersund")
OST_MXRL = race("BT2526SWRLCP01MXRL", "2025-11-30T10:00:00Z", "Mixed Relay", "Oestersund")


def ids(result):
    return {rid: [v.title for v in vs] for rid, vs in result.items() if vs}


def test_keywords():
    assert discipline("Biathlon in Östersund - Single-Mixed-Staffel im Re-Live") == "MXSR"
    assert discipline("Biathlon in Östersund - Mixed Staffel im Re-Live") == "MXRL"
    assert discipline("Biathlon: Männer-Staffel vom 7. März") == "RL"
    assert gender("Biathlon: Massenstart Frauen vom 22. März") == "SW"
    assert gender("Sprint-Verfolgung (Frauen, Männer)") == "X"


def test_ard_relive_without_venue_matches_by_date():
    v = vod("Biathlon-Einzel der Männer im Re-Live", "2026-11-26T17:14:00+00:00", 100)
    assert ids(match([KON_SMIN, KON_SWIN], [v])) == {KON_SMIN["RaceId"]: [v.title]}


def test_zdf_gender_and_date():
    w = vod("Biathlon: Massenstart Frauen vom 22. März - Wintersport 2025/26 (S01/E555)",
            "2026-03-22T14:07:00+00:00", 60, "ZDF", "Der Massenstart der Frauen am Holmenkollen bei Oslo im relive.")
    wrong_day = vod("Biathlon: Massenstart Frauen vom 21. März", "2026-03-22T14:07:00+00:00", 60, "ZDF")
    assert ids(match([OSL_SWMS, OSL_SMMS], [w, wrong_day])) == {OSL_SWMS["RaceId"]: [w.title]}


def test_relay_types_and_exclusions():
    sr = vod("Biathlon in Östersund - Single-Mixed-Staffel im Re-Live", "2025-11-30T10:05:00+00:00", 40)
    rl = vod("Biathlon in Östersund - Mixed Staffel im Re-Live", "2025-11-30T10:41:00+00:00", 79)
    junk = [
        vod("Biathlon Junioren-WM in Östersund - Mixed-Staffel im Re-Live", "2025-11-30T12:00:00+00:00"),
        vod("Biathlon: Single-Mixed vom 30. November | Highlights", "2025-11-30T12:00:00+00:00", 49, "ZDF"),
        vod("Biathlon: Mixed-Staffel vom 30. November (Audiodeskription)", "2025-11-30T12:00:00+00:00", 80, "ZDF"),
    ]
    assert ids(match([OST_MXSR, OST_MXRL], [sr, rl, *junk])) == {
        OST_MXSR["RaceId"]: [sr.title], OST_MXRL["RaceId"]: [rl.title]}


HOC_SWSP = race("BT2627SWRLCP02SWSP", "2026-12-04T10:25:00Z", "Women 7.5 km Sprint", "Hochfilzen")


def test_zdf_relive_under_highlight_topic_matches():
    # ZDF files full re-lives under the show "Wintersport - Highlight-Videos"
    topic = "Wintersport - Highlight-Videos"
    relive = vod("Biathlon: 7,5km-Sprint der Frauen vom 4. Dezember - Wintersport 2026/27 (S02/E70)",
                 "2026-12-04T09:39:00+00:00", 84, "ZDF", topic=topic)
    clip = vod("Biathlon: Sprint der Frauen vom 4. Dezember | Highlights", "2026-12-04T12:00:00+00:00",
               25, "ZDF", topic=topic)
    assert ids(match([HOC_SWSP], [clip, relive])) == {HOC_SWSP["RaceId"]: [relive.title]}


def test_vod_published_before_race_is_ignored():
    v = vod("Biathlon-Einzel der Frauen im Re-Live", "2026-11-20T17:00:00+00:00")
    assert ids(match([KON_SWIN], [v])) == {}


def test_ard_page_stamped_hours_before_start():
    men = race("BT2526SWRLCP01SMRL", "2025-11-29T15:55:00Z", "Men 4x7.5 km Relay", "Oestersund")
    women = race("BT2526SWRLCP01SWRL", "2025-11-29T12:15:00Z", "Women 4x6 km Relay", "Oestersund")
    m = vod("Biathlon in Östersund - die Staffel der Männer im Re-Live", "2025-11-29T11:24:00+00:00", 87)
    w = vod("Biathlon in Östersund - die Staffel der Frauen im Re-Live", "2025-11-29T11:24:00+00:00", 76)
    assert ids(match([men, women], [m, w])) == {men["RaceId"]: [m.title], women["RaceId"]: [w.title]}


def test_sportschau_titles_without_biathlon():
    sr_race = race("BT2627SWRLCP01MXSR", "2026-11-28T12:10:00Z", "Single Mixed Relay", "Kontiolahti", 2)
    rl_race = race("BT2627SWRLCP01MXRL", "2026-11-28T14:15:00Z", "Mixed Relay", "Kontiolahti", 2)
    sr = vod("Single-Mixed-Staffel - das Re-Live", "2026-11-28T12:10:00+00:00", 47)
    rl = vod("Die Mixed-Staffel in Kontiolahti im Re-Live", "2026-11-28T14:34:00+00:00", 70)
    other = [vod("Der Langlauf der Nordischen Kombinierer in Ruka - das Re-Live", "2026-11-28T13:30:00+00:00", 38),
             vod("Mixed-Staffel im Langlauf - das Re-Live", "2026-11-28T13:00:00+00:00", 60),
             vod("Skispringen der Männer in Ruka - 2. Durchgang im Re-Live", "2026-11-28T16:39:00+00:00", 37)]
    assert ids(match([sr_race, rl_race], [sr, rl, *other])) == {
        sr_race["RaceId"]: [sr.title], rl_race["RaceId"]: [rl.title]}
