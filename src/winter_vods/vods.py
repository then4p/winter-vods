"""VOD sources: ARD Mediathek's search API, and MediathekViewWeb (covers ZDF too)."""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx

MIN_DURATION = 20 * 60  # full re-lives only (mass starts run ~30-40 min)


@dataclass
class Vod:
    channel: str  # "ARD" | "ZDF"
    title: str
    topic: str
    description: str
    aired: datetime
    duration: int  # seconds
    url: str


async def ard(client: httpx.AsyncClient, query: str = "biathlon") -> list[Vod]:
    out, page = [], 0
    while page < 5:
        r = await client.get("https://api.ardmediathek.de/page-gateway/widgets/ard/search/vod",
                             params={"searchString": query, "pageSize": 200, "pageNumber": page})
        r.raise_for_status()
        data = r.json()
        out += [Vod("ARD", t.get("longTitle", "").strip(), (t.get("show") or {}).get("title", ""), "",
                    datetime.fromisoformat(t["broadcastedOn"].replace("Z", "+00:00")), t["duration"],
                    f"https://www.ardmediathek.de/video/{t['id']}")
                for t in data.get("teasers", [])
                if t.get("duration", 0) >= MIN_DURATION and t.get("broadcastedOn")]
        page += 1
        if page * 200 >= data.get("pagination", {}).get("totalElements", 0):
            break
    return out


async def mediathekviewweb(client: httpx.AsyncClient, query: str = "biathlon") -> list[Vod]:
    r = await client.post("https://mediathekviewweb.de/api/query", headers={"Content-Type": "text/plain"}, json={
        "queries": [{"fields": ["title", "topic"], "query": query}],
        "sortBy": "timestamp", "sortOrder": "desc", "size": 500, "duration_min": MIN_DURATION})
    r.raise_for_status()
    return [Vod(x["channel"], x["title"].strip(), x["topic"], x.get("description") or "",
                datetime.fromtimestamp(x["timestamp"], timezone.utc), int(x["duration"] or 0),
                x.get("url_website") or x["url_video"])
            for x in r.json()["result"]["results"] if x["channel"] in ("ARD", "ZDF")]


async def fetch_all(client: httpx.AsyncClient) -> tuple[list[Vod], list[str]]:
    """Query all sources. ARD's own API wins over MediathekViewWeb's copy of the same video."""
    results = await asyncio.gather(ard(client), mediathekviewweb(client), return_exceptions=True)
    vods, errors, seen = [], [], set()
    for name, res in zip(("ARD Mediathek", "MediathekViewWeb"), results):
        if isinstance(res, Exception):
            errors.append(f"{name} unavailable: {res!r}")
            continue
        for v in res:
            key = (v.channel, "".join(filter(str.isalnum, v.title.lower())), round(v.duration / 120))
            if key not in seen:
                seen.add(key)
                vods.append(v)
    return vods, errors
