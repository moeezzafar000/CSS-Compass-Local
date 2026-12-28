"""M01 FR-004: per-subject progress as two distinct counts, each with its catalogue denominator.

"Questions attempted" and "resources opened" are never combined and never called mastery.
Everything is measured against what is published now, so a withdrawn item leaves both the
numerator and the denominator. A subject with nothing published shows zero available, which the
screen words as "no approved content yet", never as 0 %.
"""

from bson import ObjectId

from app.repositories import activity_events, attempts, question_versions, resources, subjects
from app.schemas.subject_progress import SubjectProgressOut, SubjectProgressRow


def build(user_id: ObjectId) -> SubjectProgressOut:
    """GET /me/subject-progress for the compulsory subjects, in syllabus order."""
    compulsory = subjects.find_compulsory_ordered()
    subject_ids = [subject["_id"] for subject in compulsory]
    questions = question_versions.published_question_ids_by_subject(subject_ids)
    attempted = attempts.answered_question_ids_by_subject(user_id, subject_ids)
    catalogue = resources.published_ids_by_subject(subject_ids)
    rows = []
    for subject in compulsory:
        subject_id = subject["_id"]
        available_questions = questions.get(subject_id, set())
        available_resources = catalogue.get(subject_id, set())
        opened = activity_events.opened_resource_ids(user_id, available_resources)
        rows.append(
            SubjectProgressRow(
                subject_id=str(subject_id),
                subject_name=subject["name"],
                questions_attempted=len(attempted.get(subject_id, set()) & available_questions),
                questions_available=len(available_questions),
                resources_opened=len(opened),
                resources_available=len(available_resources),
            )
        )
    return SubjectProgressOut(items=rows)
