import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

import httpx
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402

OUT = get_settings().seed_dir / "github.json"


async def org_summary(client: httpx.AsyncClient, org: str) -> dict | None:
    for kind in ("orgs", "users"):
        r = await client.get(
            f"https://api.github.com/{kind}/{org}/repos", params={"per_page": 100, "sort": "pushed"}
        )
        if r.status_code == 200:
            repos = [x for x in r.json() if not x.get("fork") and not x.get("archived")]
            if not repos:
                return None
            top = max(repos, key=lambda x: x["stargazers_count"])
            langs = Counter(x["language"] for x in repos if x.get("language"))
            return {
                "org": org,
                "url": f"https://github.com/{org}",
                "public_repos": len(repos),
                "stars": sum(x["stargazers_count"] for x in repos),
                "top_repo": {
                    "name": top["name"],
                    "stars": top["stargazers_count"],
                    "url": top["html_url"],
                    "description": (top.get("description") or "")[:160],
                },
                "languages": [lang for lang, _ in langs.most_common(4)],
                "last_push": max(x["pushed_at"] for x in repos),
            }
        if r.status_code == 403:
            raise RuntimeError("GitHub rate limit hit (60/hour unauthenticated); rerun later")
    return None


async def main() -> None:
    orgs: set[str] = set()
    for path in sorted(get_settings().seed_dir.glob("batch_*.yaml")):
        for c in yaml.safe_load(path.read_text()) or []:
            if c.get("github_org"):
                orgs.add(c["github_org"].strip().strip("/").split("/")[-1])
    cache = json.loads(OUT.read_text()) if OUT.exists() else {}
    todo = sorted(o for o in orgs if o not in cache)
    headers = {"Accept": "application/vnd.github+json", "User-Agent": get_settings().crawler_user_agent}
    async with httpx.AsyncClient(timeout=60, headers=headers) as client:
        for org in todo:
            try:
                cache[org] = await org_summary(client, org)
            except RuntimeError as exc:
                print(exc)
                break
            except httpx.HTTPError as exc:
                print(org, "skipped:", type(exc).__name__)
                continue
            print(org, "->", (cache[org] or {}).get("stars"))
            OUT.write_text(json.dumps(cache, indent=1, sort_keys=True))
            await asyncio.sleep(0.5)
    OUT.write_text(json.dumps(cache, indent=1, sort_keys=True))
    print(f"{sum(1 for v in cache.values() if v)} orgs with public repos, saved to {OUT}")


if __name__ == "__main__":
    asyncio.run(main())
