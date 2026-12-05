import os
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="overlap-test-"))
os.environ["DATA_DIR"] = str(_tmp)
os.environ["SEND_MODE"] = "sandbox"
os.environ["SMTP_HOST"] = "localhost"

import pytest  # noqa: E402
from sqlmodel import SQLModel, create_engine  # noqa: E402

from app import db, llm  # noqa: E402
from app.models import Company, Fact, Person, Profile, UserFact  # noqa: E402


@pytest.fixture
def fresh_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False})
    db.use_engine(engine)
    SQLModel.metadata.create_all(engine)
    llm.override("embed", lambda text: [1.0, float(len(text) % 7), 0.5])
    yield engine
    llm.clear_overrides()


@pytest.fixture
def seeded(fresh_db):
    with db.session() as s:
        s.add(Profile(id=1, name="Khanak Khandelwal", headline="Applied LLM engineer"))
        u_edu = UserFact(kind="education", value="IIT Jodhpur", normalized="iit jodhpur")
        u_exp = UserFact(kind="experience", value="AfterQuery", detail="ML expert", normalized="afterquery")
        u_proj = UserFact(kind="project", value="OnCallGym", detail="RL gym; blocked 25 reward hacks")
        u_home = UserFact(kind="hometown", value="Jaipur", normalized="jaipur")
        u_link = UserFact(kind="link", value="https://github.com/khanak0509/OnCallGym")
        s.add_all([u_edu, u_exp, u_proj, u_home, u_link])
        c = Company(
            slug="bolna",
            name="Bolna",
            domain="bolna.ai",
            city="Bengaluru",
            sector="Voice AI",
            tags=["voice-agents", "llm"],
            stage="seed",
            description="Voice AI agent platform",
            hiring_signal="Hiring ML engineers",
            rubric={"eng_depth": 5},
        )
        s.add(c)
        s.flush()
        p = Person(company_id=c.id, name="Prateek Sachan", role="Co-founder & CTO", location="Bengaluru")
        s.add(p)
        s.flush()
        s.add_all(
            [
                Fact(
                    subject_type="person",
                    subject_id=p.id,
                    kind="education",
                    value="IIT Jodhpur",
                    normalized="iit jodhpur",
                    source_url="https://example.com/a",
                ),
                Fact(
                    subject_type="person",
                    subject_id=p.id,
                    kind="past_company",
                    value="Zomato",
                    normalized="zomato",
                    source_url="https://example.com/a",
                ),
                Fact(
                    subject_type="person",
                    subject_id=p.id,
                    kind="hometown",
                    value="Udaipur",
                    normalized="udaipur",
                    source_url="https://example.com/a",
                ),
                Fact(
                    subject_type="company",
                    subject_id=c.id,
                    kind="hiring_signal",
                    value="Hiring ML engineers",
                    source_url="https://example.com/b",
                ),
                Fact(
                    subject_type="company",
                    subject_id=c.id,
                    kind="description",
                    value="Voice AI agent platform",
                    source_url="https://example.com/b",
                ),
            ]
        )
        s.commit()
        return {"person_id": p.id, "company_id": c.id}
