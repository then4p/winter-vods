# Winter VODs

Spoiler-free biathlon re-lives. Lists past IBU World Cup / World Championship / Olympic
races and links each to its full-length re-live on ARD or ZDF. It never shows results,
broadcaster thumbnails or (unless you toggle it) broadcaster titles.

```sh
uv run winter-vods              # local server on http://127.0.0.1:8000
uv run winter-vods build site   # static site: site/index.html + site/races.json
uv run pytest
```

Env vars: `PORT`, `HOST`, `WINTER_VODS_SEASONS_BACK` (default 2), `WINTER_VODS_CACHE`
(default `data/ibu-cache.json`).

## Hosting (GitHub Pages)

`.github/workflows/pages.yml` rebuilds the static site every 30 minutes, commits the IBU cache
(`data/ibu-cache.json`, so each run needs only a few requests) and deploys it to Pages.
Enable it under *Settings → Pages → Source: GitHub Actions*. If a build fails (e.g. a source is
down), the previous deployment stays online.

GitHub disables scheduled workflows in public repos after 60 days without commits. The cache
commits keep it alive during the season; after the summer break, re-enable the workflow under
*Actions* if needed.

## Sources

- **Schedule**: biathlonworld.com (official IBU site). `/calendar` lists the current season,
  `/startlist/<RaceId>` gives any race's metadata. The IBU results API that the `biathlon`
  package wraps now returns 401. Only whitelisted metadata is stored; results are discarded.
- **VODs**: ARD Mediathek search API, plus MediathekViewWeb (ZDF, and fallback for ARD).
  Only videos of 20 min or longer are considered.

## Matching (`src/winter_vods/match.py`)

A VOD matches a race if it is not junior/para/summer/highlights/AD/sign-language content, was
published between 12 h before and 7 days after the start (ARD stamps livestream pages early),
and its German title names the same discipline and gender. A date in the title ("vom 22. März")
must equal race day. Venue mention, re-live wording and time proximity raise the score.
Each VOD goes to at most one race, and each race gets at most one VOD per channel.
