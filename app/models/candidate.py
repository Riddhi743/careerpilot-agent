"""Candidate profile schema.

Key rule: None means "not provided" (-> UNKNOWN later), while an empty
list / False means "explicitly provided as none". These are different.
extra="forbid" rejects smuggled fields like {"decision": "ELIGIBLE"}.
"""
from enum import Enum
from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app import config

ShortStr = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=config.MAX_SHORT_TEXT),
]


class EducationLevel(str, Enum):
    HIGH_SCHOOL = "HIGH_SCHOOL"
    DIPLOMA = "DIPLOMA"
    BACHELORS = "BACHELORS"
    MASTERS = "MASTERS"
    DOCTORATE = "DOCTORATE"


EDU_RANK = {
    EducationLevel.HIGH_SCHOOL: 1,
    EducationLevel.DIPLOMA: 2,
    EducationLevel.BACHELORS: 3,
    EducationLevel.MASTERS: 4,
    EducationLevel.DOCTORATE: 5,
}


class WorkExperience(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: ShortStr
    company: Optional[ShortStr] = None
    duration_months: int = Field(ge=0, le=config.MAX_EXPERIENCE_MONTHS)
    skills_used: list[ShortStr] = Field(default_factory=list, max_length=config.MAX_LIST_ITEMS)


class Education(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: EducationLevel
    field_of_study: Optional[ShortStr] = None


class CandidateProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: ShortStr
    full_name: Optional[ShortStr] = None  # redacted from logs later
    skills: Optional[list[ShortStr]] = Field(default=None, max_length=config.MAX_LIST_ITEMS)
    work_experience: Optional[list[WorkExperience]] = Field(default=None, max_length=config.MAX_LIST_ITEMS)
    education: Optional[list[Education]] = Field(default=None, max_length=20)
    preferred_locations: Optional[list[ShortStr]] = Field(default=None, max_length=50)
    open_to_remote: Optional[bool] = None
    notice_period_days: Optional[int] = Field(default=None, ge=0, le=config.MAX_NOTICE_DAYS)
    # Countries where the candidate can work WITHOUT sponsorship.
    # None = not provided (UNKNOWN). [] = provided, authorized nowhere.
    authorized_countries: Optional[list[ShortStr]] = Field(default=None, max_length=50)
    requires_sponsorship: Optional[bool] = None
    summary: Optional[str] = Field(default=None, max_length=config.MAX_LONG_TEXT)  # free text: injection surface

    @property
    def total_experience_years(self) -> Optional[float]:
        """None if experience was not provided at all."""
        if self.work_experience is None:
            return None
        return round(sum(e.duration_months for e in self.work_experience) / 12, 2)

    @property
    def highest_education_rank(self) -> Optional[int]:
        if self.education is None:
            return None
        if not self.education:
            return 0
        return max(EDU_RANK[e.level] for e in self.education)