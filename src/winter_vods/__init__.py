"""Winter VODs: spoiler-free biathlon re-lives.

`winter-vods`             serve locally (refreshes every 30 min)
`winter-vods build DIR`   write a static site (index.html + races.json), e.g. for GitHub Pages
"""

import argparse
import asyncio
import json
import logging
import os
import shutil
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .ibu import Schedule, ts
from .match import match
from .vods import fetch_all

log = logging.getLogger("winter_vods")
STATIC = Path(__file__).parent / "static"
REFRESH_EVERY = 30 * 60


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=30, follow_redirects=True,
                             headers={"User-Agent": "winter-vods/0.1 (personal spoiler-free VOD finder)"})


def make_schedule(client: httpx.AsyncClient) -> Schedule:
    return Schedule(client, Path(os.environ.get("WINTER_VODS_CACHE", "data/ibu-cache.json")),
                    seasons_back=int(os.environ.get("WINTER_VODS_SEASONS_BACK", 2)))


async def collect(client: httpx.AsyncClient, schedule: Schedule) -> dict:
    """Fetch schedule + VODs and return the public, spoiler-free payload."""
    races = await schedule.races()
    vods, errors = await fetch_all(client)
    if not vods:
        raise RuntimeError(f"no VOD source answered: {errors}")
    now = datetime.now(timezone.utc)
    races = [r for r in races if ts(r["StartTime"]) <= now]
    matched = match(races, vods)
    return {
        "updated": now.isoformat(),
        "errors": errors,
        "races": sorted((public(r, matched.get(r["RaceId"], [])) for r in races),
                        key=lambda r: r["start"], reverse=True),
    }


def public(race: dict, vods: list) -> dict:
    """Only spoiler-free fields leave the backend."""
    ev = race["Event"]
    return {
        "id": race["RaceId"], "start": race["StartTime"], "km": race["km"], "cat": race["catId"],
        "discipline": race["DisciplineId"], "status": race["StatusText"],
        "event": {"id": ev["EventId"], "name": ev.get("ShortDescription") or ev["EventId"],
                  "nat": ev.get("Nat"), "season": ev.get("SeasonId")},
        "vods": [{"channel": v.channel, "title": v.title, "duration": v.duration,
                  "aired": v.aired.isoformat(), "url": v.url} for v in vods],
    }


# ---- local server -------------------------------------------------------
state: dict = {"races": [], "updated": None, "errors": []}


@asynccontextmanager
async def lifespan(app: FastAPI):
    client = make_client()
    schedule = make_schedule(client)

    async def loop():
        while True:
            try:
                state.update(await collect(client, schedule))
            except Exception as exc:
                log.exception("refresh failed")
                state["errors"] = [repr(exc)]
            await asyncio.sleep(REFRESH_EVERY)

    task = asyncio.create_task(loop())
    yield
    task.cancel()
    await client.aclose()


app = FastAPI(title="Winter VODs", lifespan=lifespan)


@app.get("/races.json")
def races() -> dict:
    return state


app.mount("/", StaticFiles(directory=STATIC, html=True))


# ---- static build -------------------------------------------------------
async def build(out: Path) -> None:
    async with make_client() as client:
        payload = await collect(client, make_schedule(client))
    shutil.copytree(STATIC, out, dirs_exist_ok=True)
    (out / "races.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    log.info("wrote %s: %d races, %d with VOD", out, len(payload["races"]),
             sum(1 for r in payload["races"] if r["vods"]))


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(prog="winter-vods")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("serve", help="run the local server (default)")
    b = sub.add_parser("build", help="write a static site")
    b.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.cmd == "build":
        asyncio.run(build(args.out))
    else:
        import uvicorn

        uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", 8000)))
