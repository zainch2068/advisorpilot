"""A student's academic record, validated with Pydantic v2."""
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from .codes import normalize_code

CODE_PATTERN = r"^[A-Z]{2,5} \d{3}[A-Z]?$"


class Status(str, Enum):
    COMPLETED = "completed"        # passing grade, credits earned
    FAILED = "failed"              # F / WF / NC / U
    IN_PROGRESS = "in_progress"    # IP: being studied now (the older ungraded term)
    REGISTERED = "registered"      # REG: already selected for the next term (the newer ungraded term)
    WITHDRAWN = "withdrawn"        # W (no credit, not a fail)
    UNVERIFIED = "unverified"      # incomplete row — student must confirm


class CourseRecord(BaseModel):
    term: str = ""
    code: str = Field(pattern=CODE_PATTERN)
    title: str = ""
    grade: str = ""
    credits_attempted: Optional[float] = Field(default=None, ge=0, le=12)
    credits_earned: Optional[float] = Field(default=None, ge=0, le=12)
    quality_points: Optional[float] = Field(default=None, ge=0, le=60)
    grade_points: Optional[float] = Field(default=None, ge=0, le=4.0)   # per-credit value from the grading scale
    status: Status = Status.UNVERIFIED
    repeated: bool = False                 # the same course appears more than once on the transcript
    counts: bool = True                    # False for an attempt replaced by a later/better one
    flags: list[str] = []
    source: str = "manual"

    @field_validator("code", mode="before")
    @classmethod
    def _norm_code(cls, v):
        return normalize_code(v) or v

    @field_validator("grade", mode="before")
    @classmethod
    def _norm_grade(cls, v):
        return str(v or "").strip().upper().replace(" ", "")
