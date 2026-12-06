import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlmodel import select

from app import llm
from app.db import session
from app.models import Company, Draft, EmailCandidate, Fact, OutreachEvent, Person, Profile, Template, now
from app.prompts import FOLLOW_UP_RULES, GROUND_CHECK, PICK_HOOKS, WRITE_EMAIL
from app.schemas import EmailDraft, GroundReport, Hooks
from app.services import mailer, preflight
from app.services import matching as M
from app.services.context import (
    connection_lines,
    fact_texts,
    format_external_facts,
    format_user_facts,
    person_views,
    relevant_work,
    sender_line,
    user_facts,
    user_view,
)

MAX_REVISIONS = 2


class DraftState(TypedDict, total=False):
    draft_id: int
    person_id: int
    kind: str
    instruction: str
    ctx: dict
    hooks: dict
    draft: dict
    feedback: list[str]
    revision: int
    checks: dict
    result: dict
    best: dict | None


def _set_draft(draft_id: int, **fields) -> None:
    with session() as s:
        d = s.get(Draft, draft_id)
        for k, v in fields.items():
            setattr(d, k, v)
        d.updated_at = now()
        s.add(d)
        s.commit()


def gather_context(state: DraftState) -> DraftState:
    _set_draft(state["draft_id"], status="generating", error="")
    with session() as s:
        person = s.get(Person, state["person_id"])
        company = s.get(Company, person.company_id)
        pfacts = list(s.exec(select(Fact).where(Fact.subject_type == "person", Fact.subject_id == person.id)))
        cfacts = list(
            s.exec(select(Fact).where(Fact.subject_type == "company", Fact.subject_id == company.id))
        )
        ufacts = user_facts(s)
        view = next(v for v in person_views(s, with_vectors=False) if v.person_id == person.id)
        _, reasons = M.commonality(user_view(s), view)
        template = s.get(Template, state.get("kind", "outreach"))
        profile = s.get(Profile, 1) or Profile()
        previous = ""
        if state.get("kind") == "follow_up":
            sent = s.exec(
                select(Draft)
                .where(Draft.person_id == person.id, Draft.status == "sent")
                .order_by(Draft.id.desc())
            ).first()
            previous = sent.body if sent else ""
        connections = connection_lines(s, reasons, person)
        relevance = relevant_work(s, ufacts, company, person)
        me = sender_line(s, ufacts)
    known = {f"U{f.id}" for f in ufacts} | {f"F{f.id}" for f in pfacts + cfacts}
    links = [f.value for f in ufacts if f.kind == "link"]
    return {
        "revision": 0,
        "feedback": [],
        "best": None,
        "ctx": {
            "user_facts": format_user_facts(ufacts),
            "person_facts": format_external_facts(person, company, pfacts, cfacts),
            "connections": connections,
            "reasons": [r.as_dict() for r in reasons],
            "person_name": person.name,
            "person_role": person.role,
            "company_name": company.name,
            "template": f"MY TEMPLATE (follow its tone and structure):\n{template.body}\n\n"
            if template and template.body.strip()
            else "",
            "previous": previous,
            "known_ids": sorted(known),
            "links": links,
            "sender_first": (profile.name or "").split(" ")[0],
            "sender": me,
            "work_names": {
                f"U{f.id}": re.split(r"[\s–—:-]+", f.value.strip())[0].lower()
                for f in ufacts
                if f.kind == "project"
            },
            "relevance": relevance,
        },
    }


CITATION_TAG = re.compile(r"\s*\[(?:[UF]\d+[,;\s]*)+\]")


def _keep_known(ids: list[str], known: set[str]) -> list[str]:
    return [i.strip("[] ") for i in ids if i.strip("[] ") in known]


async def pick_hooks(state: DraftState) -> DraftState:
    ctx = state["ctx"]
    chain = PICK_HOOKS | llm.structured(Hooks, "gen", 0.2)
    hooks: Hooks = await chain.ainvoke(
        {
            k: ctx[k]
            for k in (
                "user_facts",
                "person_facts",
                "connections",
                "person_name",
                "person_role",
                "company_name",
            )
        }
        | {"relevance": ", ".join(ctx.get("relevance", [])) or "none"}
    )
    known = set(ctx["known_ids"])
    data = hooks.model_dump()
    for key in ("connection_fact_ids", "company_fact_ids", "my_fact_ids"):
        data[key] = _keep_known(data[key], known)
    data["connection_fact_ids"] = data["connection_fact_ids"][:2]
    data["company_fact_ids"] = data["company_fact_ids"][:2]
    data["my_fact_ids"] = data["my_fact_ids"][:2] or ctx.get("relevance", [])[:2]
    return {"hooks": data}


async def write(state: DraftState) -> DraftState:
    ctx, hooks = state["ctx"], state["hooks"]
    feedback = state.get("feedback") or []
    instruction = state.get("instruction", "")
    kind_rules = FOLLOW_UP_RULES if state.get("kind") == "follow_up" else ""
    if ctx.get("previous"):
        kind_rules += f"\nEarlier email:\n{ctx['previous']}"
    chain = WRITE_EMAIL | llm.structured(EmailDraft, "gen", 0.6)
    draft: EmailDraft = await chain.ainvoke(
        {
            "user_facts": ctx["user_facts"],
            "person_facts": ctx["person_facts"],
            "person_name": ctx["person_name"],
            "person_role": ctx["person_role"],
            "company_name": ctx["company_name"],
            "sender": ctx.get("sender") or ctx.get("sender_first", ""),
            "angle": hooks["angle"],
            "connection_ids": ", ".join(hooks["connection_fact_ids"]) or "none",
            "company_ids": ", ".join(hooks["company_fact_ids"]) or "none",
            "my_ids": ", ".join(hooks["my_fact_ids"]) or "none",
            "template": ctx["template"],
            "kind_rules": kind_rules,
            "feedback": ("FIX THESE PROBLEMS FROM THE LAST DRAFT:\n- " + "\n- ".join(feedback) + "\n\n")
            if feedback
            else "",
            "instruction": f"EXTRA INSTRUCTION FROM ME: {instruction}\n" if instruction else "",
        }
    )
    known = set(ctx["known_ids"])
    data = draft.model_dump()
    for sentence in data["sentences"]:
        sentence["text"] = CITATION_TAG.sub("", sentence["text"]).strip()
        sentence["fact_ids"] = _keep_known(sentence["fact_ids"], known)
    return {"draft": data, "revision": state.get("revision", 0) + 1}


def body_text(draft: dict) -> str:
    paragraphs: dict[int, list[str]] = {}
    for sentence in draft["sentences"]:
        paragraphs.setdefault(sentence["paragraph"], []).append(sentence["text"].strip())
    return "\n\n".join(" ".join(v) for _, v in sorted(paragraphs.items()))


def plan_gaps(draft: dict, hooks: dict, ctx: dict) -> list[str]:
    cited = {i for st in draft["sentences"] for i in st["fact_ids"]}
    lowered = body_text(draft).lower()
    gaps = []
    for fid in hooks.get("my_fact_ids", []):
        name = ctx.get("work_names", {}).get(fid)
        if fid not in cited or (name and name not in lowered):
            label = f"{fid} ({name})" if name else fid
            gaps.append(f"missing planned work {label}: name it, quote its best result, and cite {fid}")
    if hooks.get("company_fact_ids") and not cited & set(hooks["company_fact_ids"]):
        gaps.append(f"cite at least one company fact ({', '.join(hooks['company_fact_ids'])}) for why them")
    return gaps


def repair_citations(draft: dict, facts: dict[str, str]) -> dict:
    sentences = []
    for st in draft["sentences"]:
        cited = list(st["fact_ids"])
        missing = preflight.ungrounded_numbers(st["text"], [facts.get(i, "") for i in cited])
        words = {w for w in re.findall(r"[a-z0-9]{4,}", st["text"].lower())}
        for raw in missing:
            value = {v for _, v in preflight.number_values(raw)}
            holders = [
                fid
                for fid, text in facts.items()
                if fid not in cited and value & {v for _, v in preflight.number_values(text)}
            ]
            if holders:
                holders.sort(key=lambda f: -len(words & set(re.findall(r"[a-z0-9]{4,}", facts[f].lower()))))
                cited.append(holders[0])
                if not preflight.ungrounded_numbers(st["text"], [facts.get(i, "") for i in cited]):
                    break
        sentences.append({**st, "fact_ids": cited})
    return {**draft, "sentences": sentences}


async def check(state: DraftState) -> DraftState:
    draft, ctx = state["draft"], state["ctx"]
    with session() as s:
        draft = repair_citations(draft, fact_texts(s, ctx.get("known_ids", [])))
    text = body_text(draft)
    issues = preflight.lint(draft["subject"], f"{draft['greeting']}\n\n{text}", ctx["person_name"])
    issues += plan_gaps(draft, state.get("hooks") or {}, ctx)
    with session() as s:
        cited = fact_texts(s, sorted({i for st in draft["sentences"] for i in st["fact_ids"]}))
    unsupported: list[dict] = []
    for idx, sentence in enumerate(draft["sentences"]):
        bad = preflight.ungrounded_numbers(sentence["text"], [cited.get(i, "") for i in sentence["fact_ids"]])
        if bad:
            unsupported.append(
                {"index": idx, "reason": f"numbers not in cited facts: {', '.join(bad)}", "by": "rule"}
            )
    judge_status = "ok"
    try:
        listing = "\n".join(
            f"{i}: {st['text']} [{', '.join(st['fact_ids']) or 'no citation'}]"
            for i, st in enumerate(draft["sentences"])
        )
        facts = "\n".join(f"[{k}] {v}" for k, v in cited.items()) or "none"
        report: GroundReport = await (GROUND_CHECK | llm.structured(GroundReport, "judge", 0.0)).ainvoke(
            {"facts": facts, "sentences": listing}
        )
        seen = {u["index"] for u in unsupported}
        unsupported += [
            {"index": u.index, "reason": u.reason, "by": "judge"}
            for u in report.unsupported
            if 0 <= u.index < len(draft["sentences"]) and u.index not in seen
        ]
    except Exception as exc:
        judge_status = f"unavailable: {type(exc).__name__}"
    feedback = issues + [
        f"sentence {u['index']} ('{draft['sentences'][u['index']]['text'][:60]}…'): {u['reason']}"
        for u in unsupported
    ]
    checks = {
        "lint": issues,
        "unsupported": unsupported,
        "judge": judge_status,
        "revision": state.get("revision", 1),
    }
    out: DraftState = {"feedback": feedback, "checks": checks, "draft": draft}
    best = state.get("best")
    if not best or draft_score(checks) <= draft_score(best["checks"]):
        out["best"] = {"draft": draft, "checks": checks}
    return out


HARD_ISSUES = ("too short", "greets the wrong name", "unfilled placeholder", "mentions a sensitive")


def draft_score(checks: dict) -> tuple[int, int, int]:
    hard = sum(issue.startswith(HARD_ISSUES) for issue in checks["lint"])
    return hard, len(checks["unsupported"]), len(checks["lint"]) - hard


def route_after_check(state: DraftState) -> str:
    if state.get("feedback") and state.get("revision", 0) <= MAX_REVISIONS:
        return "write"
    return "finalize"


def label_link(url: str) -> str:
    u = url.lower()
    if "arxiv.org" in u:
        return "Paper"
    if "github.com" in u:
        parts = [p for p in re.sub(r"^https?://", "", url).split("/") if p]
        return parts[2] if len(parts) >= 3 else "GitHub"
    if "linkedin.com" in u:
        return "LinkedIn"
    return "Portfolio"


def signature(ctx: dict, cited: set[str] | None = None, max_links: int = 3) -> str:
    names = {n for i, n in ctx.get("work_names", {}).items() if i in (cited or set()) and len(n) > 2}
    links = [link for link in ctx["links"] if "linkedin.com" not in link.lower()]

    def rank(link: str) -> tuple:
        tail = link.lower().rstrip("/").rsplit("/", 1)[-1]
        return (tail not in names, label_link(link) not in ("GitHub", "Portfolio"), link)

    links.sort(key=rank)
    lines = [
        f"{label_link(link)}: {re.sub(r'^https?://(www\\.)?', '', link).rstrip('/')}"
        for link in links[:max_links]
    ]
    sign = f"Thanks,\n{ctx['sender_first']}" if ctx.get("sender_first") else "Thanks"
    return sign + ("\n\n" + "\n".join(lines) if lines else "")


def finalize(state: DraftState) -> DraftState:
    best = state.get("best") or {"draft": state["draft"], "checks": state.get("checks", {})}
    draft, ctx, checks = best["draft"], state["ctx"], best["checks"]
    cited = {i for st in draft["sentences"] for i in st["fact_ids"]}
    body = f"{draft['greeting']}\n\n{body_text(draft)}\n\n{signature(ctx, cited)}"
    hooks_used = len({i for st in draft["sentences"] for i in st["fact_ids"] if i.startswith("F")})
    with session() as s:
        best = s.exec(
            select(EmailCandidate).where(
                EmailCandidate.person_id == state["person_id"], EmailCandidate.is_best
            )
        ).first()  # noqa: E712
    grounded = not checks.get("unsupported")
    report = preflight.report(
        draft["subject"], body, hooks_used, grounded, best.confidence if best else None, ctx["person_name"]
    )
    report["unsupported"] = checks.get("unsupported", [])
    report["judge"] = checks.get("judge", "")
    report["revisions"] = state.get("revision", 1)
    _set_draft(
        state["draft_id"],
        subject=draft["subject"],
        body=body,
        sentences=draft["sentences"],
        hooks={**state["hooks"], "reasons": ctx["reasons"]},
        checks=report,
        proof_of_work=state["hooks"].get("proof_of_work", ""),
        status="review",
        revision=state.get("revision", 1),
    )
    return {"checks": report}


def review(state: DraftState) -> Command:
    decision = interrupt({"draft_id": state["draft_id"], "subject": state["draft"]["subject"]})
    action = (decision or {}).get("action", "discard")
    if action == "send":
        return Command(goto="send")
    if action == "regenerate":
        _set_draft(state["draft_id"], status="generating")
        return Command(
            goto="pick_hooks",
            update={
                "instruction": decision.get("instruction", ""),
                "revision": 0,
                "feedback": [],
                "best": None,
            },
        )
    _set_draft(state["draft_id"], status="discarded")
    return Command(goto=END)


async def send(state: DraftState) -> DraftState:
    with session() as s:
        d = s.get(Draft, state["draft_id"])
        person = s.get(Person, d.person_id)
        best = s.exec(
            select(EmailCandidate).where(EmailCandidate.person_id == person.id, EmailCandidate.is_best)
        ).first()  # noqa: E712
        intended = person.public_email or (best.address if best else "")
        company = s.get(Company, person.company_id)
        who = f"{person.name} ({company.name})" if company else person.name
        subject, body = d.subject, d.body
    try:
        result = await mailer.send(intended, subject, body, who=who)
    except Exception as exc:
        _set_draft(state["draft_id"], status="failed", error=f"send failed: {exc}")
        raise
    with session() as s:
        d = s.get(Draft, state["draft_id"])
        d.status, d.message_id, d.to_address, d.updated_at = "sent", result["message_id"], result["to"], now()
        person = s.get(Person, d.person_id)
        person.stage, person.stage_at = "sent", now()
        event_type = "follow_up_sent" if d.kind == "follow_up" else "sent"
        s.add_all(
            [d, person, OutreachEvent(person_id=person.id, draft_id=d.id, type=event_type, meta=result)]
        )
        s.commit()
    return {"result": result}


def build(checkpointer=None):
    g = StateGraph(DraftState)
    g.add_node("gather_context", gather_context)
    g.add_node("pick_hooks", pick_hooks)
    g.add_node("write", write)
    g.add_node("check", check)
    g.add_node("finalize", finalize)
    g.add_node("review", review, destinations=("send", "pick_hooks", END))
    g.add_node("send", send)
    g.add_edge(START, "gather_context")
    g.add_edge("gather_context", "pick_hooks")
    g.add_edge("pick_hooks", "write")
    g.add_edge("write", "check")
    g.add_conditional_edges("check", route_after_check, ["write", "finalize"])
    g.add_edge("finalize", "review")
    g.add_edge("send", END)
    return g.compile(checkpointer=checkpointer)


GRAPH_SHAPE = {
    "nodes": ["gather_context", "pick_hooks", "write", "check", "finalize", "review", "send"],
    "edges": [
        ["gather_context", "pick_hooks"],
        ["pick_hooks", "write"],
        ["write", "check"],
        ["check", "write"],
        ["check", "finalize"],
        ["finalize", "review"],
        ["review", "send"],
        ["review", "pick_hooks"],
    ],
}
