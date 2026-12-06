import pytest

from app.config import Settings
from app.services import email_finder as F
from app.services import email_verify as V
from app.services import mailer, preflight
from app.services import matching as M
from app.services import normalize as N


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Indian Institute of Technology Bombay", "iit bombay"),
        ("IIT-B", "iit bombay"),
        ("IITB", "iit bombay"),
        ("Indian Institute of Technology (IIT) Jodhpur", "iit jodhpur"),
        ("IIT Kharagpur", "iit kharagpur"),
        ("Indian Institute of Technology (Indian School of Mines), Dhanbad", "iit dhanbad"),
        ("Birla Institute of Technology and Science, Pilani - Goa Campus", "bits pilani"),
        ("BITS Pilani", "bits pilani"),
        ("National Institute of Technology, Trichy", "nit trichy"),
        ("IISc", "iisc bangalore"),
    ],
)
def test_institution_aliases(raw, expected):
    assert N.institution(raw) == expected


def test_company_and_city_normalisation():
    assert N.company("Flipkart Internet Pvt Ltd") == "flipkart"
    assert N.company("3i Consulting Pvt. Ltd.") == "3i consulting"
    assert N.company("Google DeepMind") == "google"
    assert N.city("Bangalore, Karnataka") == "bengaluru"
    assert N.state_of("Udaipur") == N.state_of("Jaipur") == "rajasthan"


def test_commonality_reasons_link_facts():
    user = M.UserView(educations=[(1, "iit jodhpur")], companies=[(2, "zomato")], hometown=(3, "Jaipur"))
    person = M.PersonView(
        person_id=9,
        company_id=1,
        educations=[(11, "iit jodhpur")],
        companies=[(12, "zomato")],
        hometown=(13, "Udaipur"),
    )
    score, reasons = M.commonality(user, person)
    kinds = {r.kind: (r.user_fact_id, r.fact_id) for r in reasons}
    assert kinds["same_institution"] == (1, 11)
    assert kinds["same_company"] == (2, 12)
    assert kinds["same_state"] == (3, 13)
    assert 0.8 < score < 1


def test_iit_network_is_weaker_than_same_campus():
    user = M.UserView(educations=[(1, "iit jodhpur")])
    same = M.PersonView(person_id=1, company_id=1, educations=[(2, "iit jodhpur")])
    network = M.PersonView(person_id=2, company_id=1, educations=[(3, "iit bombay")])
    none = M.PersonView(person_id=3, company_id=1, educations=[(4, "stanford university")])
    s_same, s_net, s_none = (M.commonality(user, p)[0] for p in (same, network, none))
    assert s_same > s_net > s_none == 0


def test_rank_orders_by_score_and_weights_matter():
    user = M.UserView(educations=[(1, "iit jodhpur")], sectors={"ai"})
    a = M.PersonView(person_id=1, company_id=1, educations=[(2, "iit jodhpur")], company_keywords={"crm"})
    b = M.PersonView(person_id=2, company_id=2, company_keywords={"llm", "agents", "voice"}, hiring_fact_id=5)
    assert M.rank(user, [b, a])[0].person_id == 1
    pref_heavy = {"commonality": 0.0, "semantic": 0.0, "preference": 1.0, "signal": 0.5}
    assert M.rank(user, [a, b], pref_heavy)[0].person_id == 2


@pytest.mark.parametrize(
    "name,first,last",
    [
        ("Dr. Sarat Addanki", "sarat", "addanki"),
        ("K. Prateek Sachan", "prateek", "sachan"),
        ("Swarnab Garang", "swarnab", "garang"),
        ("Madhav", "madhav", ""),
    ],
)
def test_split_indian_names(name, first, last):
    parts = F.split_name(name)
    assert (parts.first, parts.last) == (first, last)


def test_candidates_and_learned_pattern():
    cands = F.candidates("Prateek Sachan", "bolna.ai")
    assert cands[0].address == "prateek@bolna.ai"
    assert {c.address for c in cands} >= {"prateek.sachan@bolna.ai", "psachan@bolna.ai"}
    priors = F.learned_priors([("a.kumar@acme.in", F.split_name("Amit Kumar"))])
    assert max(priors, key=priors.get) == "f.last"
    assert F.mask("prateek@bolna.ai") == "p******@bolna.ai"


def test_verdict_ladder():
    report = V.DomainReport("acme.in", mx=["aspmx.l.google.com"], provider="google")
    assert V.verdict("bad@@x", report, 0.4, "not_probed", "pattern_prior").status == "invalid"
    assert (
        V.verdict("a@acme.in", V.DomainReport("acme.in"), 0.4, "not_probed", "pattern_prior").status
        == "invalid"
    )
    assert V.verdict("a@acme.in", report, 0.4, "not_probed", "published").status == "valid"
    assert V.verdict("a@acme.in", report, 0.4, "rejected", "pattern_prior").status == "invalid"
    report.catch_all = True
    assert V.verdict("a@acme.in", report, 0.4, "accepted", "pattern_prior").status == "risky"
    report.catch_all = False
    assert V.verdict("a@acme.in", report, 0.4, "accepted", "pattern_prior").status == "valid"
    assert V.provider_from_mx(["acme-in.mail.protection.outlook.com"]) == "microsoft"


def test_self_mode_can_never_reach_founder():
    s = Settings(send_mode="self", self_email="me@example.com", smtp_host="smtp.gmail.com")
    env = mailer.build_envelope("prateek@bolna.ai", "hi", "body", s)
    assert env.to == "me@example.com"
    assert env.subject.startswith("[TEST]")
    assert "Intended for: <prateek@bolna.ai>" in env.body
    named = mailer.build_envelope("", "hi", "body", s, who="Prateek (Bolna)")
    assert named.to == "me@example.com"
    assert "Intended for: Prateek (Bolna) (no address found yet)" in named.body
    with pytest.raises(mailer.SendBlocked):
        mailer.build_envelope("prateek@bolna.ai", "hi", "body", Settings(send_mode="self", self_email=""))


def test_sandbox_mode_refuses_remote_smtp():
    with pytest.raises(mailer.SendBlocked):
        mailer.resolve_recipient(
            "prateek@bolna.ai", Settings(send_mode="sandbox", smtp_host="smtp.gmail.com")
        )
    assert (
        mailer.resolve_recipient("x@y.in", Settings(send_mode="sandbox", smtp_host="localhost")) == "x@y.in"
    )


def test_lint_catches_clichés_placeholders_and_sensitive_words():
    body = "Hey Rahul,\n\nI hope this email finds you well. I am [Name] and I am passionate about AI. " * 2
    issues = preflight.lint("hello", body, "Prateek Sachan")
    assert any("cliché" in i for i in issues)
    assert "unfilled placeholder" in issues
    assert any("wrong name" in i for i in issues)
    assert "mentions a sensitive personal attribute" in preflight.lint(
        "s", "As a fellow Hindu " + "word " * 60
    )


def test_ungrounded_numbers():
    assert preflight.ungrounded_numbers(
        "I blocked 25 reward hacks over 3,400 runs", ["blocked 25 reward hacks"]
    ) == ["3,400"]
    assert preflight.ungrounded_numbers("Topped 2 comps", ["ranked 1st in 2 competitions"]) == []


def test_dns_timeout_is_unknown_not_invalid():
    report = V.DomainReport("acme.in", error="dns:LifetimeTimeout", provider="lookup_failed")
    assert V.verdict("a@acme.in", report, 0.4, "not_probed", "pattern_prior").status == "unknown"
    assert (
        V.verdict(
            "a@acme.in", V.DomainReport("acme.in", error="NXDOMAIN"), 0.4, "not_probed", "pattern_prior"
        ).status
        == "invalid"
    )


def test_canonical_link_dedupes_and_drops_mailto():
    from app.graphs.ingest_profile import canonical_link

    assert canonical_link("https://www.github.com/khanak0509/") == canonical_link("github.com/khanak0509")
    assert canonical_link("mailto:a@b.com") == ""


def test_study_year_from_graduation():
    from datetime import date

    from app.services.context import study_year

    assert study_year("B.Tech · 2028", date(2026, 12, 5)).startswith("currently 3rd year")
    assert study_year("B.Tech · 2028", date(2026, 3, 1)).startswith("currently 2nd year")
    assert study_year("B.Tech · 2020", date(2026, 3, 1)) == "graduated 2020"


def test_signature_prefers_cited_project_links():
    from app.graphs.draft_email import signature

    ctx = {
        "sender_first": "K",
        "links": ["https://arxiv.org/abs/1", "https://github.com/k/Remnant", "https://github.com/k/Sleuth"],
        "work_names": {"U4": "remnant", "U6": "sleuth"},
    }
    assert signature(ctx, {"U6"}, max_links=1).endswith("Sleuth: github.com/k/Sleuth")


def test_citation_tags_stripped_from_text():
    from app.graphs.draft_email import CITATION_TAG

    assert (
        CITATION_TAG.sub("", "I'm K at IIT Jodhpur [U1]. Built X [U5, F12].")
        == "I'm K at IIT Jodhpur. Built X."
    )


def test_join_unique_skips_repeated_parts():
    from app.graphs.ingest_profile import join_unique

    assert join_unique("B.Tech, Materials", "Materials", 2028) == "B.Tech, Materials · 2028"
    assert join_unique("Built X. Raised P@5 to 0.88.", "Raised P@5 to 0.88") == "Built X. Raised P@5 to 0.88."


def test_terms_stem_and_drop_stopwords():
    from app.services.context import terms

    assert terms("RL environments for the on-call agents") == {"rl", "environment", "call", "agent"}


def test_rounded_numbers_are_ungrounded():
    fact = [
        "across 3,424 evaluation episodes, 0 got credit; scaled Nandi to 10,000 users; 1.6 lakh+ participants"
    ]
    assert preflight.ungrounded_numbers("0 hacks in 3k episodes", fact) == ["3k"]
    assert preflight.ungrounded_numbers("3,424 episodes and 10K users", fact) == []
    assert preflight.ungrounded_numbers("1.6 lakh participants", fact) == []
    assert preflight.ungrounded_numbers("Precision@5 rose to 0.88", ["Precision@5 from 0.36 to 0.88"]) == []


def test_spam_check_ignores_real_metrics():
    body = "Hey A,\n\nI hit a 100% guardrail catch rate and trained on free Kaggle T4s.\n\nThanks"
    assert preflight.report("Hi", body, 1, True, None, "A")["spam_words"] == []
    assert preflight.report("Hi", "Act now, it's 100% free!", 1, True, None, "A")["spam_words"] == [
        "100% free",
        "act now",
    ]
