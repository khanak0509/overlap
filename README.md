# Overlap

**Cold email, but warm.** Overlap is a local-first outreach tool for students and early-career engineers who want to work at Indian startups. You add your background, it ranks real founders by what you genuinely share with them (college, ex-company, hometown, the work you want to do), writes a short email where **every line is true and cited**, lets you review and send it, and tracks replies and follow-ups.

Everything runs on your Mac with open models through Ollama. No API keys, no paid services, and your CV never leaves the machine.

**Live read-only demo:** https://overlap-demo-xi.vercel.app (a snapshot of a real local run; sending and drafting are disabled there).

> Built for the Proofr founding full-stack internship assignment, with mpped.com as the reference product. Mapped targets investment banking; Overlap targets Indian startups, with its own sourced database.

## What makes it different

- **Receipts.** In the review screen, every personalised sentence is underlined. Hover it to see the exact fact it came from and its source URL. A truth-check step (deterministic number check + an LLM judge) sends ungrounded drafts back for revision before you ever see them.
- **Live agent canvas.** Each draft is a LangGraph run. You can watch it move node by node (gather context → pick hooks → write → truth check → revise → your review → send), inspect any node's output, and see every past run.
- **Proof-of-work hook.** For each startup the agent suggests one small, concrete thing you could build for them, offered as an optional P.S. Offering value beats asking for a favour.
- **Explainable ranking.** Score = shared background + work fit (embeddings) + your preferences + hiring/open-source signal. Hover any score for the breakdown; tune the weights live.
- **Honest email finding.** Pattern generation tuned for Indian names, evidence from published addresses, DNS MX + provider detection, optional SMTP probe with catch-all detection, and a confidence score with a reason. Never guesses silently.
- **Safe by construction.** Overlap cannot email a founder. `sandbox` mode delivers to a local Mailpit; `self` mode rewrites every recipient to your own test inbox. A unit test enforces it.

## Stack

| Layer | Choice |
|---|---|
| Orchestration | LangGraph (`StateGraph`, `interrupt()` for human review, SQLite checkpointer) |
| Model calls | LangChain LCEL runnables + `langchain-ollama` (`ChatOllama` with JSON-schema structured output, `OllamaEmbeddings`) |
| Models | `qwen3:8b` (writing, extraction, judging; thinking off) and `nomic-embed-text` (embeddings) |
| API | FastAPI, SQLModel on SQLite (WAL), SSE for live runs |
| Web | Next.js (App Router), TypeScript, Tailwind v4, TanStack Query, cmdk, Motion, React Flow, Recharts |
| Mail | SMTP (Mailpit sandbox or Gmail in self mode), IMAP reply detection |

## Quick start

Requirements: macOS/Linux, [Ollama](https://ollama.com), Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 20+ with pnpm. About 6 GB of disk space for models. Docker is optional (for Mailpit).

```bash
make setup      # copies .env.example to .env, installs Python and web deps
make models     # ollama pull qwen3:8b && ollama pull nomic-embed-text
make seed       # builds the SQLite database from data/seed/*.yaml (74 startups, 147 founders)
make mailpit    # optional: local inbox at http://localhost:8025 for sandbox sends
make dev        # API on :8000, web on :3000
```

Open http://localhost:3000, go to **Your background**, upload a CV, answer five questions, then open **People**.

### Sending test emails to yourself (optional)

In `.env`, set `SEND_MODE=self`, `SELF_EMAIL` (the inbox that receives every test), and the Gmail SMTP/IMAP settings with an [app password](https://myaccount.google.com/apppasswords). Replies to those test emails are detected over IMAP and move the person to *Replied* on the pipeline board.

## Commands

| Command | What it does |
|---|---|
| `make test` | backend tests (normalisation, ranking, email finder, send guard, both graphs with fake models) + web type-check |
| `make lint` | ruff + TypeScript |
| `make eval` | runs the draft graph on the top 20 ranked founders and reports groundedness, revisions, length and latency |
| `make seed-check` | rebuilds the database and checks every source URL still resolves |
| `make snapshot` / `make demo` | exports a masked, read-only snapshot and builds the static demo |

## Repository layout

```
apps/api/app/graphs      ingest_profile.py, draft_email.py (LangGraph)
apps/api/app/services    matching, normalize, email_finder, email_verify, email_pipeline, mailer, inbox, preflight, tracking
apps/api/app/routers     REST + SSE endpoints
apps/api/data/seed       sourced startup/founder YAML + GitHub stats (public data)
apps/api/scripts         build_db, enrich_github, eval_drafts, export_snapshot
apps/web/src             Next.js app (people, drafts, board, runs, lab, onboarding)
```

## Data and ethics

The startup database was researched from public sources only: company websites, YC company pages, reputable press and founders' own sites, plus the GitHub public API. LinkedIn was not scraped. Every fact stores its source URL. Generated email candidates and your CV live in `apps/api/data/private/`, which is git-ignored; the hosted demo masks every address. Matching never uses religion, caste, gender, age or family.
