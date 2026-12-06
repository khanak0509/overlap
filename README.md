<div align="center">

# Overlap

**Cold email, but warm.**

Find Indian startup founders you genuinely overlap with, and write them a short email where every line is true.

[![Live demo](https://img.shields.io/badge/live_demo-overlap--demo-5b6cff?style=for-the-badge)](https://overlap-demo-xi.vercel.app)
&nbsp;
![Runs locally](https://img.shields.io/badge/runs-100%25_local-1f9d55?style=for-the-badge)
&nbsp;
![Cost](https://img.shields.io/badge/cost_to_run-%E2%82%B90-1c1d1f?style=for-the-badge)

![LangGraph](https://img.shields.io/badge/LangGraph-1c3c3c?logo=langchain&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-qwen3:8b-000?logo=ollama&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-000?logo=nextdotjs&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)

<img src="docs/img/receipts.gif" alt="Hovering an underlined sentence shows the fact it came from" width="860">

<sub>Every underlined line has a receipt: hover it to see the exact fact and source it came from.</sub>

</div>

---

**Contents:** [What it does](#what-it-does) · [Tour](#a-quick-tour) · [How a draft is made](#how-a-draft-is-made) · [Numbers](#numbers) · [Quick start](#quick-start) · [Under the hood](#under-the-hood) · [Data and ethics](#data-and-ethics)

## What it does

Overlap is a local-first outreach tool for students and early-career engineers who want to work at Indian startups.

| | Step | What happens |
|:-:|---|---|
| 1 | **Add your background** | Upload a CV. A local model pulls out facts you can open, fix, or add to. |
| 2 | **Find people** | 147 founders at 74 startups, ranked by what you really share: college, ex-company, hometown, the work you want to do. |
| 3 | **Draft** | A LangGraph agent writes a short email, cites every claim, and rewrites anything it can't back up. |
| 4 | **Review and send** | You see the receipts, edit, and send. It is built so it can never email a founder by accident. |
| 5 | **Track** | Pipeline board, follow-ups, reply detection over IMAP, analytics. |

Everything runs on your Mac with open models through Ollama. No API keys, no paid services, and your CV never leaves the machine.

> [!TIP]
> No setup needed to look around: the **[live demo](https://overlap-demo-xi.vercel.app)** is a read-only snapshot of a real local run. Drafting and sending are turned off there.

> Built for the Proofr founding full-stack internship assignment, with mpped.com as the reference product. Mapped targets investment banking; Overlap targets Indian startups, with its own sourced database.

## A quick tour

<img src="docs/img/agent.gif" alt="The draft agent running live on a canvas" width="100%">

<sub>The draft agent running live (sped up 5×): gather context → pick hooks → write → truth check → rewrite → wait for review.</sub>

Click a section to open it.

<details open>
<summary><b>People:</b> founders ranked by real overlap, with the reason shown</summary>
<br>
<img src="docs/img/people.jpg" alt="People table" width="100%">

The *Connection* column says why someone ranks high. The score is a simple weighted sum you can inspect on hover and tune live: shared background + work fit (embeddings) + your preferences + hiring and open-source signal.
</details>

<details>
<summary><b>Review and send:</b> receipts, checks, and a proof-of-work idea</summary>
<br>
<img src="docs/img/draft.jpg" alt="Draft review screen" width="100%">

Green underlines are facts about them; grey ones are facts about you. The panel on the right shows the checks: length, cited hooks, truth check, spam words. Below it is one small thing you could build for this startup, which you can add as a P.S. only if you mean it.
</details>

<details>
<summary><b>Agent runs:</b> every draft is a recorded LangGraph run</summary>
<br>
<img src="docs/img/runs.jpg" alt="Agent runs page" width="100%">

Click any node to see exactly what the model produced at that step. Failed runs, revisions and timings are all kept.
</details>

<details>
<summary><b>Your background:</b> what the model read from your CV</summary>
<br>
<img src="docs/img/onboarding.jpg" alt="Background page" width="100%">

Each fact opens up to show the detail behind it. Anything missing can be added by hand.
</details>

<details>
<summary><b>Pipeline and analytics</b></summary>
<br>
<img src="docs/img/board.jpg" alt="Pipeline board" width="100%">
<img src="docs/img/analytics.jpg" alt="Analytics" width="100%">

Replies to test emails are picked up over IMAP and move the card to *Replied* on their own.
</details>

<details>
<summary><b>Email finder:</b> confidence scores, not guesses</summary>
<br>
<img src="docs/img/emails.jpg" alt="Email finder" width="100%">

Patterns tuned for Indian names, evidence from published addresses, DNS MX and provider detection, an optional SMTP probe with catch-all detection, and a confidence score with a reason.
</details>

## How a draft is made

```mermaid
flowchart LR
    A([Gather context]) --> B([Pick hooks])
    B --> C([Write])
    C --> D{Truth check}
    D -- "claim not backed<br/>(max 2 rewrites)" --> C
    D -- ok --> E([Finalize])
    E --> F[/Your review/]
    F -- send --> G([Send<br/>guarded])
    F -- rewrite with a note --> C

    style D fill:#eef0ff,stroke:#5b6cff
    style F fill:#fff7e6,stroke:#f5a623
    style G fill:#e9f8ef,stroke:#1f9d55
```

<details>
<summary><b>What the truth check does</b></summary>

1. **Lint:** length, clichés ("I hope this email finds you well"), placeholders, wrong name in the greeting, sensitive attributes.
2. **Citation plan:** every personal sentence must cite a fact (`[U#]` about you, `[F#]` about them).
3. **Citation repair:** if a sentence uses a number without citing its source, the fact that contains that number is attached automatically.
4. **Number check:** every number must match a cited fact by value (`3k` must really be 3,000 somewhere).
5. **LLM judge:** flags claims the cited facts don't support.
6. **Keep the best version:** a rewrite can be worse than the first draft, so the graph scores every version and keeps the best one.

Anything still unsupported is marked *Needs a look* with the exact sentence and reason. It is never hidden.
</details>

<details>
<summary><b>Why it can't email a real founder</b></summary>

`SEND_MODE=sandbox` delivers to a local Mailpit. `SEND_MODE=self` rewrites every recipient to your own test inbox and puts *Intended for: Name (Company)* at the top. There is no mode that sends to the founder, and a unit test enforces that.
</details>

## Numbers

Measured with `make eval` on 20 real drafts (top 20 ranked founders, MacBook Air M4, `qwen3:8b`):

| Metric | Result |
|---|---|
| First drafts with an unsupported claim | **60%** |
| …after the truth check and rewrites | **15%** (flagged, never hidden) |
| Drafts marked *Ready* | **80%** |
| Median length | **111 words** |
| Median time per draft | **102 s** (p90 131 s) |
| Database | **74** startups · **147** founders · **1,076** facts · **323** sources |
| Startups on Google Workspace (from MX) | **92%** |
| Cost to run | **₹0** |

## Quick start

Requirements: macOS or Linux, [Ollama](https://ollama.com), Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 20+ with pnpm, and about 6 GB of disk for models. Docker is optional (for Mailpit).

```bash
make setup      # copies .env.example to .env, installs Python and web deps
make models     # ollama pull qwen3:8b && ollama pull nomic-embed-text
make seed       # builds the SQLite database from data/seed/*.yaml
make mailpit    # optional: local inbox at http://localhost:8025 for sandbox sends
make dev        # API on :8000, web on :3000
```

Open http://localhost:3000, go to **Your background**, upload a CV, answer five questions, then open **People**.

<details>
<summary><b>Sending test emails to yourself (optional)</b></summary>

In `.env`, set `SEND_MODE=self`, `SELF_EMAIL` (the inbox that receives every test), and the Gmail SMTP/IMAP settings with an [app password](https://myaccount.google.com/apppasswords). Replies to those test emails are detected over IMAP and move the person to *Replied* on the pipeline board.
</details>

<details>
<summary><b>All commands</b></summary>

| Command | What it does |
|---|---|
| `make test` | backend tests (normalisation, ranking, email finder, send guard, both graphs with fake models) + web type-check |
| `make lint` | ruff + TypeScript |
| `make eval` | runs the draft graph on the top 20 ranked founders and reports groundedness, revisions, length and latency |
| `make seed-check` | rebuilds the database and checks every source URL still resolves |
| `make snapshot` / `make demo` | exports a masked, read-only snapshot and builds the static demo |
</details>

## Under the hood

| Layer | Choice |
|---|---|
| Orchestration | LangGraph (`StateGraph`, `interrupt()` for human review, SQLite checkpointer) |
| Model calls | LangChain LCEL runnables + `langchain-ollama` (`ChatOllama` with JSON-schema structured output, `OllamaEmbeddings`) |
| Models | `qwen3:8b` (writing, extraction, judging; thinking off) and `nomic-embed-text` (embeddings) |
| API | FastAPI, SQLModel on SQLite (WAL), SSE for live runs |
| Web | Next.js (App Router), TypeScript, Tailwind v4, TanStack Query, cmdk, Motion, React Flow, Recharts |
| Mail | SMTP (Mailpit sandbox or Gmail in self mode), IMAP reply detection |

<details>
<summary><b>Repository layout</b></summary>

```
apps/api/app/graphs      ingest_profile.py, draft_email.py (LangGraph)
apps/api/app/services    matching, normalize, email_finder, email_verify, email_pipeline, mailer, inbox, preflight, tracking
apps/api/app/routers     REST + SSE endpoints
apps/api/data/seed       sourced startup/founder YAML + GitHub stats (public data)
apps/api/scripts         build_db, enrich_github, eval_drafts, export_snapshot
apps/web/src             Next.js app (people, drafts, board, runs, lab, onboarding)
docs/img                 screenshots and GIFs used in this README
```
</details>

## Data and ethics

- **Public sources only:** company websites, YC company pages, reputable press, founders' own sites, and the GitHub public API. **LinkedIn was not scraped.**
- **Every fact stores its source URL.** Unknown fields stay empty instead of being guessed.
- **Private by default:** your CV and generated email candidates live in `apps/api/data/private/`, which is git-ignored. The hosted demo masks every address.
- **No sensitive attributes:** matching and drafting never use religion, caste, gender, age or family, and the lint enforces it.
