import argparse
import asyncio
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from sqlmodel import delete, select  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import init_db, session  # noqa: E402
from app.graphs import draft_email  # noqa: E402
from app.models import Draft, OutreachEvent, Person  # noqa: E402
from app.runtime import create_draft  # noqa: E402
from app.services import preflight  # noqa: E402
from app.services.context import ranked  # noqa: E402


async def run_one(graph, person_id: int) -> dict:
    d = create_draft(person_id)
    config = {"configurable": {"thread_id": f"eval-{d.id}"}, "recursion_limit": 40}
    checks: list[dict] = []
    t0 = time.time()
    error = ""
    try:
        async for chunk in graph.astream(
            {"draft_id": d.id, "person_id": person_id, "kind": "outreach"}, config, stream_mode="updates"
        ):
            if "check" in chunk:
                checks.append(chunk["check"]["checks"])
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"[:200]
    elapsed = time.time() - t0
    with session() as s:
        row = s.get(Draft, d.id)
        best = min(reversed(checks), key=draft_email.draft_score) if checks else None
        result = {
            "person_id": person_id,
            "draft_id": d.id,
            "ok": row.status == "review",
            "error": error or row.error,
            "seconds": round(elapsed, 1),
            "revisions": row.revision,
            "first_unsupported": len(checks[0]["unsupported"]) if checks else None,
            "first_lint": len(checks[0]["lint"]) if checks else None,
            "final_unsupported": len(best["unsupported"]) if best else None,
            "final_lint": len(best["lint"]) if best else None,
            "words": len(preflight.words(row.body)) if row.body else 0,
            "banned": sum(p in row.body.lower() for p in preflight.BANNED_PHRASES),
            "cited_hooks": row.checks.get("personal_hooks", 0) if row.checks else 0,
            "verdict": row.checks.get("verdict") if row.checks else None,
            "subject": row.subject,
            "body": row.body,
        }
    return result


def summarize(results: list[dict]) -> dict:
    ok = [r for r in results if r["ok"]]
    pct = lambda n, d: round(100 * n / d, 1) if d else 0.0  # noqa: E731
    return {
        "model": get_settings().gen_model,
        "n": len(results),
        "completed_pct": pct(len(ok), len(results)),
        "first_pass_with_unsupported_pct": pct(
            sum(1 for r in ok if (r["first_unsupported"] or 0) > 0), len(ok)
        ),
        "final_with_unsupported_pct": pct(sum(1 for r in ok if (r["final_unsupported"] or 0) > 0), len(ok)),
        "first_pass_lint_issues_pct": pct(sum(1 for r in ok if (r["first_lint"] or 0) > 0), len(ok)),
        "final_lint_issues_pct": pct(sum(1 for r in ok if (r["final_lint"] or 0) > 0), len(ok)),
        "ready_verdict_pct": pct(sum(1 for r in ok if r["verdict"] == "ready"), len(ok)),
        "avg_revisions": round(statistics.mean(r["revisions"] for r in ok), 2) if ok else None,
        "median_words": statistics.median(r["words"] for r in ok) if ok else None,
        "banned_phrase_hits": sum(r["banned"] for r in ok),
        "median_seconds": statistics.median(r["seconds"] for r in ok) if ok else None,
        "p90_seconds": sorted(r["seconds"] for r in ok)[int(0.9 * (len(ok) - 1))] if ok else None,
    }


async def main(n: int, keep: bool) -> None:
    init_db()
    graph = draft_email.build(InMemorySaver())
    with session() as s:
        people = [x.person_id for x in ranked(s)][:n]
    results = []
    for i, pid in enumerate(people, 1):
        r = await run_one(graph, pid)
        results.append(r)
        print(
            f"[{i}/{len(people)}] person={pid} ok={r['ok']} {r['seconds']}s rev={r['revisions']} "
            f"unsupported {r['first_unsupported']}->{r['final_unsupported']} words={r['words']} {r['error'][:80]}",
            flush=True,
        )
    summary = summarize(results)
    out = get_settings().private_dir / "eval.json"
    out.write_text(json.dumps({"summary": summary, "results": results}, indent=2, default=str))
    print(json.dumps(summary, indent=2))
    if not keep:
        with session() as s:
            ids = [r["draft_id"] for r in results]
            s.exec(delete(OutreachEvent).where(OutreachEvent.draft_id.in_(ids)))
            s.exec(delete(Draft).where(Draft.id.in_(ids)))
            for p in s.exec(select(Person).where(Person.id.in_(people))):
                if p.stage == "drafted":
                    p.stage = "new"
                    s.add(p)
            s.commit()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=20)
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    asyncio.run(main(args.n, args.keep))
