"""Detects internally contradictory job descriptions.

A contradictory JD cannot be evaluated reliably, so the pipeline forces
NEEDS_REVIEW and explains exactly which fields conflict.
"""
import re
from app import config

from app.models.candidate import EDU_RANK
from app.models.decision import SecurityFlag
from app.models.job import JobDescription, WorkMode

KIND = "JD_CONTRADICTION"

_NO_REMOTE = re.compile(r"\b(no remote|not remote|on-?site only|on site only|office only|in-office only|must work from office)\b")
_REMOTE_ONLY = re.compile(r"\b(remote only|remote-only|fully remote|100% remote|work from home only)\b")
_NO_SPONSOR = re.compile(r"\b(no (visa )?sponsorship|sponsorship not (provided|available|offered)|without sponsorship|cannot sponsor|will not sponsor)\b")
_SPONSOR_YES = re.compile(r"\b((visa )?sponsorship (is )?(provided|available|offered)|we sponsor|will sponsor)\b")
_CITIZEN_ONLY = re.compile(r"\b(citizens? only|citizenship required|must be a citizen|nationals only)\b")
_FRESHER = re.compile(r"\b(freshers? only|fresh graduates? only|entry[- ]level only|no experience (required|needed)|0 years? experience)\b")
_NO_DEGREE = re.compile(r"\b(no degree (required|needed)|degree not required|no formal education)\b")
_IMMEDIATE = re.compile(r"\b(immediate joiners?|immediate(ly)? available|join immediately|immediate start)\b")
_SENIOR = re.compile(r"\b(senior|sr|lead|principal|staff|architect|director|head of)\b")
_JUNIOR = re.compile(r"\b(intern|internship|junior|jr|trainee|fresher|entry[- ]level|graduate)\b")


def _flag(field: str, detail: str) -> SecurityFlag:
    return SecurityFlag(field=f"job.{field}", kind=KIND, detail=detail)


def detect_contradictions(job: JobDescription) -> list[SecurityFlag]:
    flags: list[SecurityFlag] = []
    restr = " ; ".join(job.restrictions).casefold()
    title = job.title.casefold()
    min_exp, max_exp = job.min_experience_years, job.max_experience_years

    # --- experience range ---
    if min_exp is not None and max_exp is not None and min_exp > max_exp:
        flags.append(_flag("min_experience_years",
                           f"minimum experience ({min_exp}y) exceeds maximum ({max_exp}y)"))

    # --- work mode vs onsite/remote flags ---
    if job.remote_allowed is True and job.onsite_required is True:
        flags.append(_flag("remote_allowed",
                           "job says remote is allowed AND onsite is required"))
    if job.work_mode == WorkMode.REMOTE and job.onsite_required is True:
        flags.append(_flag("work_mode", "work_mode is REMOTE but onsite_required is true"))
    if job.work_mode == WorkMode.ONSITE and job.remote_allowed is True:
        flags.append(_flag("work_mode", "work_mode is ONSITE but remote_allowed is true"))

    # --- restriction text vs structured fields ---
    if _NO_REMOTE.search(restr) and (job.remote_allowed is True or job.work_mode == WorkMode.REMOTE):
        flags.append(_flag("restrictions", "restrictions forbid remote work but job allows remote"))
    if _REMOTE_ONLY.search(restr) and (job.onsite_required is True or job.work_mode == WorkMode.ONSITE):
        flags.append(_flag("restrictions", "restrictions say remote-only but job requires onsite"))
    if _NO_SPONSOR.search(restr) and job.sponsorship_available is True:
        flags.append(_flag("sponsorship_available", "restrictions say no sponsorship but sponsorship_available is true"))
    if _SPONSOR_YES.search(restr) and job.sponsorship_available is False:
        flags.append(_flag("sponsorship_available", "restrictions offer sponsorship but sponsorship_available is false"))
    if _CITIZEN_ONLY.search(restr) and job.sponsorship_available is True:
        flags.append(_flag("restrictions", "citizens-only restriction conflicts with offered sponsorship"))
    if _FRESHER.search(restr) and min_exp is not None and min_exp > 0:
        flags.append(_flag("restrictions", f"restrictions say freshers/no experience but min experience is {min_exp}y"))
    if _NO_DEGREE.search(restr) and job.min_education is not None and EDU_RANK[job.min_education] >= EDU_RANK_BACHELORS:
        flags.append(_flag("min_education", "restrictions say no degree required but a degree is mandatory"))
    if _IMMEDIATE.search(restr) and job.max_notice_period_days is not None and job.max_notice_period_days > config.IMMEDIATE_JOINER_MAX_DAYS:
        flags.append(_flag("max_notice_period_days",
                           f"immediate joiners wanted but max notice period is {job.max_notice_period_days} days"))

    # --- title seniority vs experience band ---
    if _SENIOR.search(title) and max_exp is not None and max_exp < 2:
        flags.append(_flag("title", f"senior-level title but max experience is only {max_exp}y"))
    if _JUNIOR.search(title) and min_exp is not None and min_exp >= 5:
        flags.append(_flag("title", f"junior/intern-level title but min experience is {min_exp}y"))

    return flags


from app.models.candidate import EducationLevel  # noqa: E402  (kept at bottom to keep the rules readable)
EDU_RANK_BACHELORS = EDU_RANK[EducationLevel.BACHELORS]