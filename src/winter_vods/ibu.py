"""IBU schedule, read from the official site biathlonworld.com.

The IBU results API (biathlonresults.com/modules/sportapi, wrapped by the `biathlon`
package) now answers 401 for events/competitions. The site's server-rendered pages
still work: /calendar lists the season and the current event's races, and
/startlist/<RaceId> renders any race. Race IDs are predictable, so we probe them.
Those pages also contain results; we keep only whitelisted metadata fields.
"""

import asyncio
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

BASE = "https://www.biathlonworld.com"
RACE_SUFFIXES = ["SMIN", "SWIN", "SMSI", "SWSI", "SMSP", "SWSP", "SMPU", "SWPU",
                 "SMMS", "SWMS", "SMRL", "SWRL", "MXRL", "MXSR"]
EVENT_SUFFIXES = [f"CP{n:02d}" for n in range(1, 13)] + ["CH__", "OG__"]
RACE_FIELDS = ["RaceId", "km", "catId", "DisciplineId", "StatusText", "StartTime",
               "Description", "Location", "LocalUTCOffset"]
EVENT_FIELDS = ["EventId", "SeasonId", "StartDate", "EndDate", "Description",
                "ShortDescription", "Organizer", "Nat"]


def ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def pick(d: dict | None, fields: list[str]) -> dict:
    return {k: (d or {}).get(k) for k in fields}


def previous_season(season: str) -> str:
    return f"{int(season[:2]) - 1:02d}{int(season[2:]) - 1:02d}"


class Schedule:
    def __init__(self, client: httpx.AsyncClient, cache_path: Path, seasons_back: int = 1):
        self.client = client
        self.cache_path = cache_path
        self.seasons_back = seasons_back
        self.cache: dict[str, dict | None] = (
            json.loads(cache_path.read_text()) if cache_path.exists() else {})
        self.sem = asyncio.Semaphore(6)

    async def _page(self, path: str) -> dict | None:
        async with self.sem:
            r = await self.client.get(BASE + path)
        if r.status_code in (404, 500):  # the site answers 500 for unknown race ids
            return None
        r.raise_for_status()
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', r.text, re.S)
        return json.loads(m.group(1))["props"]["pageProps"]

    async def _race(self, race_id: str, event_over: bool) -> dict | None:
        if race_id in self.cache:
            return self.cache[race_id]
        state = ((await self._page(f"/startlist/{race_id}")) or {}).get("startlistInitialState") or {}
        race = None
        if state.get("Competition"):
            race = {**pick(state["Competition"], RACE_FIELDS), "Event": pick(state.get("SportEvt"), EVENT_FIELDS)}
        # Cache misses of finished events and races that are long over; re-check the rest.
        if (race is None and event_over) or (race and ts(race["StartTime"]) < datetime.now(timezone.utc) - timedelta(hours=12)):
            self.cache[race_id] = race
        return race

    async def races(self) -> list[dict]:
        now = datetime.now(timezone.utc)
        cal = await self._page("/calendar")
        ev_state = cal["eventInitialState"]
        selected = ev_state["selectedEvent"]
        races = [{**pick(c, RACE_FIELDS), "Event": pick(selected, EVENT_FIELDS)}
                 for c in cal.get("competitionsInitialState") or []]

        to_probe = [(e["EventId"], ts(e["EndDate"]) + timedelta(days=1) < now)
                    for e in ev_state["events"]
                    if e.get("Level") == 1 and e["EventId"] != selected["EventId"] and ts(e["StartDate"]) <= now]
        season = selected["SeasonId"]
        for _ in range(self.seasons_back):
            season = previous_season(season)
            to_probe += [(f"BT{season}SWRL{s}", True) for s in EVENT_SUFFIXES]

        probed = await asyncio.gather(*(self._race(eid + s, over) for eid, over in to_probe for s in RACE_SUFFIXES))
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(self.cache, indent=1))
        return [r for r in races + probed if r and r.get("StartTime")]
