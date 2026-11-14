"""Agent 1 output: structured JD analysis (Tracker F07)."""

from pydantic import BaseModel, Field


class JDAnalysis(BaseModel):
    title: str = Field(min_length=1)
    seniority: str | None = Field(default=None, description="e.g. intern, fresher")
    language: str = Field(description="vi | en | mixed")
    responsibilities: list[str] = []
    skills: list[str] = []
    experience: list[str] = []
    education: list[str] = []
    domain_knowledge: list[str] = []
    # Requirements that a CV cannot evidence (availability, working days...). CXN-15:
    # proposed as non-scoring; HR / Hiring Manager decide.
    eligibility_or_logistics: list[str] = []
    nice_to_have: list[str] = []
