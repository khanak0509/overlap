import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.config import REPO_ROOT  # noqa: E402
from app.main import app  # noqa: E402
from app.services.email_finder import mask  # noqa: E402

OUT = REPO_ROOT / "apps" / "web" / "public" / "demo" / "snapshot.json"
EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+\.[\w.\-]+")
SAFE = {"me@overlap.local"}


def scrub(text: str) -> str:
    text = EMAIL.sub(lambda m: m.group(0) if m.group(0) in SAFE else mask(m.group(0)), text)
    return re.sub(r"\+?91[-\s]?\d{10}", "+91 ••••• •••••", text)


def hide_profile(data: dict, kinds: list[str]) -> list[str]:
    profile = data["/profile"]
    values = [f["value"] for k in kinds for f in profile["facts"].pop(k, [])]
    for k in kinds:
        if k in profile["profile"].get("answers", {}):
            profile["profile"]["answers"][k] = ""
    return sorted({v for v in values if v.strip()}, key=len, reverse=True)


def main(hide: list[str]) -> None:
    data: dict[str, object] = {}
    with TestClient(app) as client:

        def grab(path: str, key: str | None = None):
            r = client.get(f"/api{path}")
            r.raise_for_status()
            data[key or path.split("?")[0]] = r.json()
            return r.json()

        for path in [
            "/health",
            "/profile",
            "/people",
            "/companies",
            "/graph/shape",
            "/outreach/board",
            "/outreach/analytics",
            "/outreach/due",
            "/outreach/events?limit=200",
            "/templates",
            "/lab/data",
            "/lab/emails",
            "/outreach/clock",
            "/ranking/weights",
            "/runs?limit=200",
        ]:
            grab(path)
        drafts = grab("/drafts")
        for d in drafts:
            grab(f"/drafts/{d['id']}")
        for p in data["/people"]["people"]:  # type: ignore[index]
            grab(f"/people/{p['id']}")
        for run in data["/runs"]:  # type: ignore[union-attr]
            grab(f"/runs/{run['id']}")
    profile = data["/profile"]
    profile["profile"].pop("raw_text", None)  # type: ignore[index]
    hidden = hide_profile(data, hide)
    text = scrub(json.dumps(data, default=str))
    for value in hidden:
        text = re.sub(re.escape(value), "hidden in demo", text, flags=re.I)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB, {len(data)} endpoints)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--hide", default="", help="comma-separated profile fields to leave out, e.g. hometown,school"
    )
    main([k for k in ap.parse_args().hide.split(",") if k])
