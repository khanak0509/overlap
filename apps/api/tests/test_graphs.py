from langchain_core.runnables import RunnableLambda
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from sqlmodel import select

from app import llm
from app.db import session
from app.graphs import draft_email, ingest_profile
from app.models import Draft, OutreachEvent, Person, UserFact
from app.runtime import create_draft
from app.schemas import Education, EmailDraft, Experience, GroundReport, Hooks, ProfileExtraction, Unsupported


def fake(value):
    return RunnableLambda(lambda _: value)


async def test_ingest_extracts_normalises_and_keeps_manual_facts(fresh_db):
    with session() as s:
        s.add(UserFact(kind="project", value="OnCallGym", source="manual"))
        s.commit()
    llm.override(
        "gen:ProfileExtraction",
        fake(
            ProfileExtraction(
                name="Khanak Khandelwal",
                headline="LLM engineer",
                education=[
                    Education(institution="Indian Institute of Technology (IIT) Jodhpur", degree="B.Tech")
                ],
                experience=[Experience(company="3i Consulting Pvt. Ltd.", title="AI intern")],
                skills=["LangGraph", "LangGraph", "FastAPI"],
            )
        ),
    )
    out = await ingest_profile.graph.ainvoke({"text": "x" * 300, "answers": {"hometown": "Jaipur"}})
    assert out["fact_count"] == 5
    with session() as s:
        facts = {(f.kind, f.normalized or f.value) for f in s.exec(select(UserFact))}
    assert ("education", "iit jodhpur") in facts
    assert ("experience", "3i consulting") in facts
    assert ("hometown", "jaipur") in facts
    assert ("project", "OnCallGym") in facts


async def test_draft_graph_revises_ungrounded_then_interrupts_and_sends(seeded, monkeypatch):
    with session() as s:
        ids = {f.kind: f.id for f in s.exec(select(UserFact))}
    llm.override(
        "gen:Hooks",
        fake(
            Hooks(
                connection_fact_ids=["U1", "F999"],
                company_fact_ids=["F4"],
                my_fact_ids=[f"U{ids['project']}"],
                angle="They hire ML engineers",
                proof_of_work="an eval harness for voice agents",
            )
        ),
    )
    drafts = iter(
        [
            EmailDraft(
                subject="Intern for Bolna evals",
                greeting="Hey Prateek,",
                sentences=[
                    {
                        "paragraph": 1,
                        "text": "I'm Khanak, 3rd year at IIT Jodhpur, same as you.",
                        "fact_ids": ["U1", "F1"],
                    },
                    {
                        "paragraph": 2,
                        "text": "I built OnCallGym and blocked 99 reward hacks.",
                        "fact_ids": [f"U{ids['project']}"],
                    },
                    {"paragraph": 3, "text": "Would love to intern, even part-time remote.", "fact_ids": []},
                ],
            ),
            EmailDraft(
                subject="Intern for Bolna evals",
                greeting="Hey Prateek,",
                sentences=[
                    {
                        "paragraph": 1,
                        "text": "I'm Khanak, 3rd year at IIT Jodhpur, same college as you. Saw Bolna is "
                        "hiring ML engineers and voice agents are exactly what I like breaking.",
                        "fact_ids": ["U1", "F1", "F4"],
                    },
                    {
                        "paragraph": 2,
                        "text": "Most recently I built OnCallGym, an RL gym where I blocked 25 reward hacks "
                        "so a model only gets credit for real fixes.",
                        "fact_ids": [f"U{ids['project']}"],
                    },
                    {
                        "paragraph": 3,
                        "text": "If there's room for an intern, even part-time remote to start, I'd really "
                        "like to work on this with you guys.",
                        "fact_ids": [],
                    },
                ],
            ),
        ]
    )
    llm.override("gen:EmailDraft", RunnableLambda(lambda _: next(drafts)))
    judge = iter([GroundReport(unsupported=[Unsupported(index=1, reason="99 not in facts")]), GroundReport()])
    llm.override("judge:GroundReport", RunnableLambda(lambda _: next(judge)))
    sent = {}

    async def fake_send(intended, subject, body, settings=None, who=""):
        sent.update(intended=intended, subject=subject, body=body)
        return {"message_id": "<x@overlap.local>", "to": "sink", "intended": intended, "mode": "sandbox"}

    monkeypatch.setattr(draft_email.mailer, "send", fake_send)
    graph = draft_email.build(InMemorySaver())
    d = create_draft(seeded["person_id"])
    config = {"configurable": {"thread_id": d.thread_id}}
    await graph.ainvoke({"draft_id": d.id, "person_id": seeded["person_id"], "kind": "outreach"}, config)

    with session() as s:
        draft = s.get(Draft, d.id)
    assert draft.status == "review"
    assert draft.revision == 2
    assert "25 reward hacks" in draft.body and "99" not in draft.body
    assert "OnCallGym: github.com/khanak0509/OnCallGym" in draft.body
    assert all("F999" not in st["fact_ids"] for st in draft.sentences)
    assert draft.checks["grounded"] is True
    assert draft.proof_of_work.startswith("an eval harness")
    assert any(r["kind"] == "same_institution" for r in draft.hooks["reasons"])

    state = await graph.aget_state(config)
    assert state.next == ("review",)
    await graph.ainvoke(Command(resume={"action": "send"}), config)
    with session() as s:
        draft = s.get(Draft, d.id)
        person = s.get(Person, seeded["person_id"])
        events = [e.type for e in s.exec(select(OutreachEvent))]
    assert draft.status == "sent" and person.stage == "sent"
    assert events == ["drafted", "sent"]
    assert sent["intended"].endswith("@bolna.ai") or sent["intended"] == ""


async def test_spawn_from_worker_thread():
    import asyncio

    from app.runtime import Runtime

    rt = Runtime()
    rt.loop = asyncio.get_running_loop()
    done = asyncio.Event()

    async def job():
        done.set()

    await asyncio.to_thread(rt.spawn, job())
    await asyncio.wait_for(done.wait(), 2)


async def test_check_keeps_better_earlier_version(seeded):
    worse = {
        "subject": "Hi",
        "greeting": "Hey,",
        "sentences": [
            {"paragraph": 1, "text": "I scaled it to 99 users.", "fact_ids": []},
            {"paragraph": 1, "text": "I won 7 prizes.", "fact_ids": []},
        ],
    }
    earlier = {"draft": {"subject": "Hi"}, "checks": {"unsupported": [{"index": 0}], "lint": []}}
    llm.override("judge:GroundReport", fake(GroundReport()))
    out = await draft_email.check(
        {"draft": worse, "ctx": {"person_name": "A"}, "best": earlier, "revision": 2}
    )
    assert len(out["checks"]["unsupported"]) == 2
    assert "best" not in out


def test_empty_draft_never_beats_a_real_one():
    empty = {"lint": ["too short (0 words)"], "unsupported": []}
    real = {"lint": [], "unsupported": [{"index": 1}]}
    assert draft_email.draft_score(real) < draft_email.draft_score(empty)


def test_plan_gaps_flags_unnamed_uncited_project():
    draft = {"sentences": [{"paragraph": 1, "text": "Built an RL environment.", "fact_ids": []}]}
    hooks = {"my_fact_ids": ["U21"], "company_fact_ids": ["F4"]}
    gaps = draft_email.plan_gaps(draft, hooks, {"work_names": {"U21": "oncallgym"}})
    assert len(gaps) == 2 and "oncallgym" in gaps[0]


def test_repair_citations_attaches_fact_holding_the_numbers():
    facts = {
        "U5": "(about me) project: Desk — Boosted throughput 4.3x and cut errors from 43% to 0% at 200 users.",
        "U3": "(about me) experience: 3i — Scaled Nandi to 10,000 users with Redis.",
        "F9": "(about them) company: CodeAnt AI reviews code.",
    }
    draft = {
        "sentences": [
            {
                "paragraph": 2,
                "text": "Built Desk with 4.3x throughput and 0% errors at 200 users.",
                "fact_ids": [],
            },
            {"paragraph": 2, "text": "I scaled Nandi to 50,000 users.", "fact_ids": []},
        ]
    }
    out = draft_email.repair_citations(draft, facts)
    assert out["sentences"][0]["fact_ids"] == ["U5"]
    assert out["sentences"][1]["fact_ids"] == []
