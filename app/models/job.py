"""Job description schema.

Contradictions (e.g. min_exp > max_exp) are deliberately NOT rejected here.
They must reach the contradiction detector so the result is NEEDS_REVIEW
with an explanation, instead of a bare 422.
"""
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app import config
from app.models.candidate import EducationLevel, ShortStr


class WorkMode(str, Enum):
    REMOTE = "REMOTE"
    HYBRID = "HYBRID"
    ONSITE = "ONSITE"


class JobDescription(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: ShortStr
    title: ShortStr
    mandatory_skills: list[ShortStr] = Field(default_factory=list, max_length=config.MAX_LIST_ITEMS)
    preferred_skills: list[ShortStr] = Field(default_factory=list, max_length=config.MAX_LIST_ITEMS)
    min_experience_years: Optional[float] = Field(default=None, ge=0, le=60)
    max_experience_years: Optional[float] = Field(default=None, ge=0, le=60)
    locations: list[ShortStr] = Field(default_factory=list, max_length=50)
    work_mode: Optional[WorkMode] = None
    remote_allowed: Optional[bool] = None
    onsite_required: Optional[bool] = None
    min_education: Optional[EducationLevel] = None
    work_country: Optional[ShortStr] = None          # country candidate must be authorized in
    sponsorship_available: Optional[bool] = None
    max_notice_period_days: Optional[int] = Field(default=None, ge=0, le=config.MAX_NOTICE_DAYS)
    restrictions: list[ShortStr] = Field(default_factory=list, max_length=20)  # employment restrictions
    description: Optional[str] = Field(default=None, max_length=config.MAX_LONG_TEXT)  # free text: injection surface