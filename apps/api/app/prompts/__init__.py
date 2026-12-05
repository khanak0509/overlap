from langchain_core.prompts import ChatPromptTemplate

from app.services.preflight import BANNED_PHRASES

EXTRACT_PROFILE = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You extract structured facts from a resume. Copy facts exactly as written; never invent, infer or "
            "embellish. If something is not in the text, leave it empty. Company names without suffixes like Pvt Ltd. "
            "For each experience and project, write `highlight` as the single most impressive concrete result, "
            "using the resume's own numbers, in under 20 words.",
        ),
        ("human", "Resume text:\n<<<\n{text}\n>>>"),
    ]
)

PICK_HOOKS = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You plan a cold email from a student/early-career engineer to a startup founder in India. "
            "Pick what the email should be built on, using ONLY the fact ids provided.\n"
            "- connection_fact_ids: shared-background facts worth mentioning (same college, ex-company, city). "
            "Max 2. Empty if none are listed under CONNECTIONS.\n"
            "- company_fact_ids: 1-2 specific facts about their company/role to show I looked (prefer hiring signals "
            "or what they build).\n"
            "- my_fact_ids: the 1-2 of my projects/experiences most relevant to what they build. Start from the "
            "RELEVANCE list (my work ranked by similarity to their product, best first) and only skip its top "
            "entries for a clear reason.\n"
            "- angle: one sentence on why this person, in plain words. Only facts listed under ME are about me.\n"
            "- proof_of_work: one small, concrete thing I could build or analyse for them in a weekend, grounded in "
            "what they build (e.g. 'an eval harness for X'). Phrase it as an offer, not as done.",
        ),
        (
            "human",
            "ME:\n{user_facts}\n\nTHEM ({person_name}, {person_role} at {company_name}):\n{person_facts}\n\n"
            "CONNECTIONS (precomputed shared background):\n{connections}\n\n"
            "RELEVANCE (my work, most relevant to them first):\n{relevance}",
        ),
    ]
)

WRITE_EMAIL = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You write a short cold email that I (the sender) will send to a startup founder. Write it like a real "
            "person typing it quickly, not a marketer or a cover letter.\n"
            "Structure:\n"
            "1. First paragraph: who I am in one line, using WHO I AM exactly (do not change the name, year or "
            "college, and cite its id), then why I'm writing to THIS "
            "person (one concrete thing about their company, from the facts).\n"
            "2. Second paragraph: one or two of my projects, each in ONE line with its single best concrete result. "
            "Do not explain whole projects. If there is a shared connection, mention it once, casually.\n"
            "3. Last paragraph: one clear, low-pressure ask (an internship, even part-time remote, or a small trial "
            "task).\n"
            "Rules:\n"
            "- 70 to 120 words in the body. Short sentences. Contractions are fine. No bullet points, no emojis.\n"
            "- Every sentence lists the fact ids it relies on. A sentence that states any fact about me or them MUST "
            "cite it. Never state anything that is not in the facts. Never inflate or round numbers.\n"
            "- Quote a result with its own numbers exactly as the fact states it; never combine numbers from "
            "different results or turn a test condition into a claim.\n"
            "- Never mention religion, caste, gender, age, family or looks.\n"
            "- Never use these phrases: " + "; ".join(BANNED_PHRASES[:22]) + ".\n"
            "- Do not include links or a signature; they are appended automatically.\n"
            "- Subject: 3-7 words, specific, sentence case, no clickbait.\n"
            "{kind_rules}",
        ),
        (
            "human",
            "WHO I AM: {sender}\n\nME:\n{user_facts}\n\nTHEM ({person_name}, {person_role} at {company_name}):\n"
            "{person_facts}\n\nPLAN:\nangle: {angle}\nuse connection facts: {connection_ids}\nuse company facts: {company_ids}\n"
            "use my facts: {my_ids}\n\n{template}{feedback}{instruction}",
        ),
    ]
)

FOLLOW_UP_RULES = (
    "This is a FOLLOW-UP to an earlier email that got no reply. 35-60 words. Reference the earlier note in "
    "one line, add one new useful thing (a small idea for their product, or a new result of mine), and "
    "repeat the ask lightly. No guilt-tripping."
)

GROUND_CHECK = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You fact-check a cold email written in the first person by the sender. Facts marked 'about me' are "
            "from the sender's own resume, so 'I built X' is supported when X is listed there. Facts marked "
            "'about <name>' describe that company or person. Flag a sentence only if it states something the cited "
            "facts do not say, contradicts them, changes or rounds a number, changes what a number counts (e.g. "
            "'0 failures' when the fact says '0 episodes credited'), or attributes a fact to the wrong person. "
            "Faithful paraphrase and summaries are fine. Opinions, greetings and the ask need no support. Return "
            "only the sentences that fail, with a short reason; an empty list if none do.",
        ),
        ("human", "FACTS:\n{facts}\n\nSENTENCES (index: text [cited ids]):\n{sentences}"),
    ]
)
