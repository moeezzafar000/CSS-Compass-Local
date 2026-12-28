"""M01 FR-004: GET /me/subject-progress. Two separate counts per subject, never one percentage."""

from pydantic import BaseModel


class SubjectProgressRow(BaseModel):
    """One compulsory subject.

    `questions_attempted` counts distinct published questions the student answered in a
    handed-in attempt. `resources_opened` counts distinct published resources the student
    opened or downloaded. Both are measured against what is published now (the `_available`
    numbers), so a count never exceeds its denominator. Neither is a mastery measure.
    """

    subject_id: str
    subject_name: str
    questions_attempted: int
    questions_available: int
    resources_opened: int
    resources_available: int


class SubjectProgressOut(BaseModel):
    items: list[SubjectProgressRow]
