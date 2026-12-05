from pydantic import BaseModel, Field


class Education(BaseModel):
    institution: str
    degree: str | None = None
    field: str | None = None
    end_year: int | None = None


class Experience(BaseModel):
    company: str
    title: str | None = None
    period: str | None = None
    highlight: str | None = None


class Project(BaseModel):
    name: str
    summary: str = Field(description="what it is, under 15 words")
    tech: list[str] = Field(default_factory=list)
    highlight: str | None = None


class ProfileExtraction(BaseModel):
    name: str
    email: str | None = None
    headline: str = Field(description="one-line professional summary built only from resume facts")
    current_location: str | None = None
    education: list[Education] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    links: list[str] = Field(default_factory=list)


class Hooks(BaseModel):
    connection_fact_ids: list[str] = Field(default_factory=list)
    company_fact_ids: list[str] = Field(default_factory=list)
    my_fact_ids: list[str] = Field(default_factory=list)
    angle: str
    proof_of_work: str = ""


class Sentence(BaseModel):
    paragraph: int = Field(ge=1, le=4)
    text: str
    fact_ids: list[str] = Field(default_factory=list)


class EmailDraft(BaseModel):
    subject: str
    greeting: str = Field(description="e.g. 'Hey Prateek,'")
    sentences: list[Sentence] = Field(min_length=3, max_length=12)


class Unsupported(BaseModel):
    index: int
    reason: str


class GroundReport(BaseModel):
    unsupported: list[Unsupported] = Field(default_factory=list)


class ReviewDecision(BaseModel):
    action: str = Field(pattern="^(send|regenerate|discard)$")
    instruction: str = ""
