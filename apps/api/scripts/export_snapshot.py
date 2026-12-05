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


def main() -> None:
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
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(scrub(json.dumps(data, default=str)))
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB, {len(data)} endpoints)")


if __name__ == "__main__":
    main()
