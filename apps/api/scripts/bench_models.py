import argparse
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402
from app.prompts import EXTRACT_PROFILE  # noqa: E402
from app.schemas import ProfileExtraction  # noqa: E402

SAMPLE = """Priya Sharma | priya@example.com
Education: National Institute of Technology, Trichy. B.Tech Computer Science, 2025.
Experience: Razorpay, SDE Intern (May-Jul 2024): cut payout reconciliation time 40% with a Kafka consumer.
Projects: DocQA - RAG over PDFs with hybrid search and reranking; MRR@10 from 0.41 to 0.67.
Skills: Python, Go, PostgreSQL, Kafka, LangChain. Interests: chess, trekking."""


def raw_generate(model: str, prompt: str) -> dict:
    s = get_settings()
    body = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "think": False,
        "options": {"num_ctx": s.num_ctx},
    }
    r = httpx.post(f"{s.ollama_base_url}/api/generate", json=body, timeout=300)
    r.raise_for_status()
    return r.json()


def main(models: list[str], runs: int) -> None:
    from app.llm import _ollama_chat

    report = {}
    for model in models:
        raw_generate(model, "Say ok.")
        gen = raw_generate(model, "Write a 120-word cold email from a student to a startup founder.")
        tok_s = gen["eval_count"] / (gen["eval_duration"] / 1e9)
        prompt_tok_s = gen["prompt_eval_count"] / max(gen["prompt_eval_duration"] / 1e9, 1e-6)
        chain = EXTRACT_PROFILE | _ollama_chat(model, 0.0).with_structured_output(
            ProfileExtraction, method="json_schema"
        )
        valid, times = 0, []
        for _ in range(runs):
            t0 = time.time()
            try:
                out = chain.invoke({"text": SAMPLE})
                valid += int(bool(out.name) and any("Trichy" in e.institution for e in out.education))
            except Exception:
                pass
            times.append(time.time() - t0)
        ps = subprocess.run(["ollama", "ps"], capture_output=True, text=True).stdout.strip().splitlines()
        report[model] = {
            "gen_tokens_per_s": round(tok_s, 1),
            "prompt_tokens_per_s": round(prompt_tok_s, 1),
            "extraction_valid_pct": round(100 * valid / runs, 1),
            "extraction_median_s": round(statistics.median(times), 2),
            "ollama_ps": ps[1] if len(ps) > 1 else "",
        }
        print(model, report[model], flush=True)
    out = get_settings().private_dir / "bench.json"
    out.write_text(json.dumps(report, indent=2))
    print(f"saved {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=[get_settings().gen_model])
    ap.add_argument("--runs", type=int, default=10)
    args = ap.parse_args()
    main(args.models, args.runs)
