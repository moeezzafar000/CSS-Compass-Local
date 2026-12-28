"""T5 mock papers: compose a paper in the FPSC layout, enforce its rules, group its marks.

The real compulsory papers (FPSC CE question papers) are 100 marks in 3 hours:

- Pakistan Affairs, Current Affairs, Islamic Studies: Part I, 20 MCQs (20 marks), collected
  after 30 minutes; Part II, attempt any 4 of 7 questions (80 marks).
- General Science and Ability: the same Part I; Part II has Section A (science) and
  Section B (ability), attempt 2 from each.
- English Essay: write one essay from a list of topics (100 marks).
- English (Précis and Composition): 20 objective marks plus 80 written marks.

A mock paper follows that layout with the published questions of the subject. When the bank
is too small, each part holds what exists, the number to attempt shrinks in proportion, and
the time is scaled to the marks at the real pace. The layout says so (`full_size`, `notes`).

Marks come only from M09 (API-18). `paper_results` groups them by part and adds nothing: a
part has a total only when every answer counted in it has a real mark. Until then it gives a
provisional subtotal with its own denominator (`mock_subtotals`, A1.18).
"""

import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from bson import ObjectId

from app.errors import AppError
from app.repositories import attempts, question_versions, subjects, topics
from app.schemas.attempts import AttemptStart
from app.schemas.mock_papers import (
    PaperLayout,
    PaperPreview,
    PaperQuestionResult,
    PaperResults,
    PaperSection,
    PaperSectionResult,
    PaperSubtotal,
)
from app.services import content_common, mock_subtotals, results, writing_rules
from app.services.attempt_snapshots import invalid
from app.services.rehearsal import supplements

PART_ONE = "PART_I"
# Longer written types first inside a part, so the paper reads like the real one.
_TYPE_ORDER = ("DESCRIPTIVE", "ANALYTICAL", "COMPREHENSION", "PRECIS", "ESSAY", "SHORT", "MCQ")
_WRITTEN = frozenset({"DESCRIPTIVE", "ANALYTICAL", "COMPREHENSION", "SHORT"})
_ROMAN_PARTS = ((10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i"))


def _roman(n: int) -> str:
    """Lower-case Roman numerals, as the paper numbers MCQ parts: 1 -> i, 14 -> xiv."""
    out = ""
    for value, letters in _ROMAN_PARTS:
        while n >= value:
            out, n = out + letters, n - value
    return out


@dataclass(frozen=True)
class SectionPlan:
    """One part as the real paper sets it. `attempt` None means every question counts."""

    key: str
    title: str
    types: frozenset[str]
    offer: int
    attempt: int | None
    marks: float
    minutes: int | None = None
    topic_codes: frozenset[str] | None = None
    opens_after: str | None = None
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class PaperPlan:
    sections: tuple[SectionPlan, ...]
    minutes: int = 180
    marks: float = 100
    instructions: tuple[str, ...] = field(default=())


_MCQ_PART = SectionPlan(
    PART_ONE,
    "Part I (MCQs)",
    frozenset({"MCQ"}),
    offer=20,
    attempt=None,
    marks=20,
    minutes=30,
    notes=(
        "Choose the best option for each question. There is no negative marking.",
        "Part I is collected when its time ends. Hand it in earlier to start Part II.",
    ),
)
_EXAM_RULES = (
    "Part II opens once Part I is handed in or its time ends.",
    "Answers are saved as you write. When the paper's time ends it is submitted for you.",
)


def _part_two(offer: int = 7, attempt: int = 4) -> SectionPlan:
    return SectionPlan(
        "PART_II",
        "Part II",
        _WRITTEN,
        offer=offer,
        attempt=attempt,
        marks=80,
        opens_after=PART_ONE,
    )


STANDARD = PaperPlan(sections=(_MCQ_PART, _part_two()), instructions=_EXAM_RULES)
PLANS: dict[str, PaperPlan] = {
    "PA": STANDARD,
    "CA": STANDARD,
    "ISL": STANDARD,
    "GSA": PaperPlan(
        sections=(
            _MCQ_PART,
            SectionPlan(
                "SECTION_A",
                "Part II, Section A (General Science)",
                _WRITTEN,
                offer=4,
                attempt=2,
                marks=40,
                topic_codes=frozenset({"GSA-01", "GSA-02", "GSA-03", "GSA-06"}),
                opens_after=PART_ONE,
            ),
            SectionPlan(
                "SECTION_B",
                "Part II, Section B (General Ability)",
                _WRITTEN,
                offer=3,
                attempt=2,
                marks=40,
                topic_codes=frozenset({"GSA-04", "GSA-05"}),
                opens_after=PART_ONE,
                notes=("Calculators are not allowed.",),
            ),
        ),
        instructions=_EXAM_RULES,
    ),
    "ENG-ESSAY": PaperPlan(
        sections=(
            SectionPlan(
                "ESSAY",
                "Essay",
                frozenset({"ESSAY"}),
                offer=10,
                attempt=1,
                marks=100,
                notes=(
                    "Write one essay on any one topic. Plan an outline first.",
                    "A CSS essay is usually 2,500 to 3,000 words.",
                ),
            ),
        ),
        instructions=("Answers are saved as you write. When time ends the paper is submitted.",),
    ),
    "ENG-PC": PaperPlan(
        sections=(
            _MCQ_PART,
            SectionPlan(
                "PART_II",
                "Part II (written)",
                frozenset({"PRECIS", "COMPREHENSION", "DESCRIPTIVE", "ANALYTICAL", "SHORT"}),
                offer=6,
                attempt=None,
                marks=80,
                opens_after=PART_ONE,
            ),
        ),
        instructions=_EXAM_RULES,
    ),
}


def plan_for(subject: dict[str, Any]) -> PaperPlan:
    """An unknown (admin-made) subject gets the standard Part I + Part II layout."""
    return PLANS.get(subject.get("code") or "", STANDARD)


# --- composing ----------------------------------------------------------------------------


def _newest_published(pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One version per question: the highest published (M10 note)."""
    best: dict[Any, dict[str, Any]] = {}
    for question in pool:
        current = best.get(question["question_id"])
        if current is None or question["version"] > current["version"]:
            best[question["question_id"]] = question
    return list(best.values())


def _fits(plan: SectionPlan, question: dict[str, Any], codes: dict[ObjectId, str]) -> bool:
    if question["type"] not in plan.types:
        return False
    if plan.topic_codes is None:
        return True
    return any(codes.get(t) in plan.topic_codes for t in question.get("topic_ids") or [])


def _attempt_count(plan: SectionPlan, count: int) -> int:
    """The real share of questions to answer, kept when the part is smaller (4 of 7 -> 3 of
    4), never more than offered."""
    if plan.attempt is None:
        return count
    return min(plan.attempt, count, max(1, math.ceil(count * plan.attempt / plan.offer)))


def _instructions(plan: SectionPlan, count: int, attempt: int) -> list[str]:
    if attempt == count:
        lead = "Answer the question." if count == 1 else "All questions are compulsory."
    else:
        lead = (
            f"Attempt only {attempt} of these {count} questions. An answer to one more is not "
            "accepted: clear an answer first to switch questions."
        )
    return [lead, *plan.notes]


def _minutes_per_mark(paper: PaperPlan) -> float:
    """The pace of the parts without their own time: 150 minutes for 80 marks in the
    standard paper, 180 for 100 in the Essay paper."""
    own_minutes = sum(s.minutes or 0 for s in paper.sections)
    own_marks = sum(s.marks for s in paper.sections if s.minutes)
    return (paper.minutes - own_minutes) / (paper.marks - own_marks)


def _numbers(key: str, count: int, first: int) -> tuple[list[str], int]:
    if key == PART_ONE:
        return [f"1 ({_roman(i + 1)})" for i in range(count)], 2
    return [str(first + i) for i in range(count)], first + count


@dataclass
class Composed:
    questions: list[dict[str, Any]]
    layout: dict[str, Any]


def compose(
    subject: dict[str, Any],
    pool: list[dict[str, Any]],
    codes: dict[ObjectId, str],
    rng: random.Random | None = None,
) -> Composed:
    """Pick questions for each part from `pool` (published question versions). The layout
    holds stored values (ObjectId question ids, no clock times yet)."""
    paper = plan_for(subject)
    remaining = _newest_published(pool)
    (rng or random).shuffle(remaining)
    sections: list[dict[str, Any]] = []
    chosen: list[dict[str, Any]] = []
    notes: list[str] = []
    full_size = True
    next_number = 1
    for plan in paper.sections:
        fits = [q for q in remaining if _fits(plan, q, codes)]
        fits.sort(key=lambda q: _TYPE_ORDER.index(q["type"]) if q["type"] in _TYPE_ORDER else 99)
        if subject.get("code") == "ENG-PC" and plan.key == "PART_II":
            # Pick one précis and one comprehension before the four language tasks.
            # Additional published précis items must not crowd out required skills.
            slots = []
            for kind in ("PRECIS", "COMPREHENSION"):
                candidates = [q for q in fits if q["type"] == kind]
                if candidates:
                    slots.append(min(candidates, key=lambda q: q["max_mark"] != 20))
                else:
                    full_size = False
            language = [q for q in fits if q["type"] not in {"PRECIS", "COMPREHENSION"}]
            language.sort(key=lambda q: (q["max_mark"] != 10, q.get("task_order", 99)))
            fits = slots + language[:4]
            if [q["max_mark"] for q in fits] != [20, 20, 10, 10, 10, 10]:
                full_size = False
        picked = fits[: plan.offer]
        if len(picked) < plan.offer:
            full_size = False
        if not picked:
            notes.append(f"{plan.title} is left out: no published questions for it yet.")
            continue
        taken = {id(q) for q in picked}
        remaining = [q for q in remaining if id(q) not in taken]
        attempt = _attempt_count(plan, len(picked))
        marks = sorted((float(q["max_mark"]) for q in picked), reverse=True)
        if sum(marks[:attempt]) != plan.marks or (attempt < len(marks) and len(set(marks)) > 1):
            full_size = False
        numbers, next_number = _numbers(plan.key, len(picked), next_number)
        sections.append(
            {
                "key": plan.key,
                "title": plan.title,
                "instructions": _instructions(plan, len(picked), attempt),
                "question_ids": [q["question_id"] for q in picked],
                "numbers": numbers,
                "question_count": len(picked),
                "attempt": attempt,
                "compulsory": attempt == len(picked),
                "max_mark": sum(marks[:attempt]),
                "minutes": None,
                "closes_at": None,
                "opens_after": plan.opens_after,
                "_plan": plan,
            }
        )
        chosen.extend(picked)
    if not sections:
        raise invalid("subject_id", "no_published_questions", "No questions to practise yet.")
    present = {s["key"] for s in sections}
    pace = _minutes_per_mark(paper)
    total = 0
    for section in sections:
        plan = section.pop("_plan")
        if section["opens_after"] not in present:
            section["opens_after"] = None
        if plan.minutes:
            section["minutes"] = max(1, math.ceil(plan.minutes * section["max_mark"] / plan.marks))
            total += section["minutes"]
    rest = sum(s["max_mark"] for s in sections if s["minutes"] is None)
    total = max(1, min(paper.minutes, total + math.ceil(pace * rest)))
    total_marks = sum(s["max_mark"] for s in sections)
    if not full_size:
        explanation = (
            "The question bank is not big enough for the full paper yet, so this one has "
            if len(chosen) < sum(s.offer for s in paper.sections)
            else "Reduced practice layout. The weights differ from the plan. This has "
        )
        notes.insert(
            0,
            explanation
            + f"{len(chosen)} questions for {total_marks:g} marks. The time is scaled to the "
            "marks at the real exam pace.",
        )
    if any(q.get("rehearsal") for q in chosen):
        notes.insert(0, "Includes original practice questions. Descriptive marks are estimates for revision.")
    layout = {
        "title": f"{subject.get('name', 'Subject')} · Practice paper",
        "instructions": list(paper.instructions)
        if any(s["opens_after"] for s in sections)
        else [i for i in paper.instructions if not i.startswith("Part II")],
        "total_marks": total_marks,
        "total_minutes": total,
        "full_size": full_size,
        "notes": notes,
        "sections": sections,
    }
    return Composed(questions=chosen, layout=layout)


def _topic_codes(pool: list[dict[str, Any]], subject: dict[str, Any]) -> dict[ObjectId, str]:
    if not any(s.topic_codes for s in plan_for(subject).sections):
        return {}
    ids = {t for q in pool for t in q.get("topic_ids") or []}
    return {t["_id"]: t.get("code") for t in topics.find_by_ids(ids)}


def compose_for_subject(subject: dict[str, Any]) -> Composed:
    pool = question_versions.find_published_outline(subject["_id"]) + supplements(subject)
    composed = compose(subject, pool, _topic_codes(pool, subject))
    full = {
        d["_id"]: d for d in question_versions.find_by_ids([q["_id"] for q in composed.questions if not q.get("rehearsal")]) if d["status"]=="PUBLISHED"
    }
    full.update({q["_id"]:q for q in composed.questions if q.get("rehearsal")})
    missing = [q for q in composed.questions if q["_id"] not in full]
    if missing:  # withdrawn between the two reads: rare, and a retry fixes it
        raise AppError(409, "REVISION_CONFLICT", "The question bank changed. Try again.")
    composed.questions = [full[q["_id"]] for q in composed.questions]
    return composed


def check_start(start: AttemptStart) -> None:
    """A mock paper always uses the whole subject, chosen by the server."""
    for name in ("topic_ids", "question_ids"):
        if getattr(start, name):
            raise invalid(name, "not_for_mock_paper", "A practice paper uses the whole subject.")


def start_clock(layout: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Set Part I's closing time from the start time."""
    for section in layout["sections"]:
        if section["minutes"]:
            section["closes_at"] = now + timedelta(minutes=section["minutes"])
    return layout


# --- reading the layout -------------------------------------------------------------------


def layout_out(layout: dict[str, Any] | None) -> PaperLayout | None:
    if not layout:
        return None
    sections = [
        PaperSection(**{**s, "question_ids": [str(q) for q in s["question_ids"]]})
        for s in layout["sections"]
    ]
    return PaperLayout(**{**layout, "sections": sections})


def preview(subject: dict[str, Any]) -> PaperLayout:
    """The layout a paper would have now, without questions or clock times."""
    pool = question_versions.find_published_outline(subject["_id"]) + supplements(subject)
    layout = compose(subject, pool, _topic_codes(pool, subject), random.Random(0)).layout
    for section in layout["sections"]:
        section["question_ids"], section["numbers"] = [], []
    return PaperLayout.model_validate(layout)


def _section_of(layout: dict[str, Any], question_id: Any) -> dict[str, Any] | None:
    for section in layout["sections"]:
        if question_id in section["question_ids"]:
            return section
    return None


def _by_key(layout: dict[str, Any], key: str | None) -> dict[str, Any] | None:
    return next((s for s in layout["sections"] if s["key"] == key), None)


def _answered(response: dict[str, Any] | None) -> bool:
    if not response:
        return False
    text = response.get("answer_text")
    return response.get("selected_option_id") is not None or writing_rules.count_words(text) > 0


def timed_section_index(attempt: dict[str, Any], key: str) -> int:
    layout = attempt.get("paper") or {"sections": []}
    for index, section in enumerate(layout["sections"]):
        if section["key"] == key and section.get("closes_at") is not None:
            return index
    raise AppError(404, "NOT_FOUND", "This paper has no timed part with that name.")


def check_save(
    attempt: dict[str, Any], question_id: Any, answer: dict[str, Any], now: datetime
) -> None:
    """The paper rules on one save (API-16), before the conditional update. The update also
    matches the revision, so two saves racing past these checks cannot both land."""
    layout = attempt.get("paper")
    if not layout:
        return
    section = _section_of(layout, question_id)
    if section is None:
        return
    closes_at = section.get("closes_at")
    # No late-save grace (issue 42): the part takes saves only while closes_at > now.
    if closes_at is not None and now >= closes_at:
        raise AppError(
            409, "SECTION_CLOSED", f"{section['title']} has been collected. It can't be changed."
        )
    before = _by_key(layout, section.get("opens_after"))
    if before is not None and before.get("closes_at") is not None and now < before["closes_at"]:
        raise AppError(
            409,
            "SECTION_NOT_OPEN",
            f"{section['title']} opens once {before['title']} is handed in or its time ends.",
        )
    if section["compulsory"] or not _answered(answer):
        return
    responses = {r["question_id"]: r for r in attempt.get("responses") or []}
    others = sum(
        1 for q in section["question_ids"] if q != question_id and _answered(responses.get(q))
    )
    if others >= section["attempt"]:
        raise AppError(
            409,
            "CHOICE_LIMIT",
            f"You have already answered {section['attempt']} questions in {section['title']}. "
            "Clear one of them to answer this one instead.",
        )


# --- results ------------------------------------------------------------------------------

_MESSAGES = {
    "IN_PROGRESS": "This paper is still open. Submit it to see results.",
    "SUBMITTED": "Your paper is submitted and waiting to be marked.",
    "EVALUATING": "Your paper is being marked.",
    "EVALUATION_FAILED": "Marking could not finish. No marks are shown rather than wrong ones.",
}


def _section_result(
    section: dict[str, Any],
    responses: dict[Any, dict[str, Any]],
    items: dict[str, Any],
    snapshots: dict[Any, dict[str, Any]],
) -> tuple[PaperSectionResult, mock_subtotals.Tally]:
    rows: list[PaperQuestionResult] = []
    for number, question_id in zip(section["numbers"], section["question_ids"], strict=True):
        item = items.get(str(question_id))
        snapshot = snapshots.get(question_id) or {}
        answered = _answered(responses.get(question_id))
        rows.append(
            PaperQuestionResult(
                question_id=str(question_id),
                number=number,
                answered=answered,
                counted=answered or section["compulsory"],
                mark=item.mark if item else None,
                max_mark=float(snapshot.get("max_mark") or 0.0),
                item_status=item.item_status if item else None,
                type=snapshot.get("type") or getattr(item, "type", None),
            )
        )
    answered_rows = [r for r in rows if r.answered]
    counted = [r for r in rows if r.counted]
    unanswered_required = (
        len([r for r in counted if not r.answered])
        if section["compulsory"]
        else max(0, section["attempt"] - len(answered_rows))
    )
    awaiting = len([r for r in answered_rows if r.mark is None])
    section_types = {r.type for r in rows if r.type}
    tally = mock_subtotals.tally_section(section, rows, section_types) if items else None
    mark = None
    if tally is not None and tally.unmarked == 0:
        # Every answer that counts has a mark. A skipped objective question is a real 0
        # (inside `marked_mark`); writing without a mark would have kept this null.
        mark = round(tally.marked_mark, 6)
    result = PaperSectionResult(
        key=section["key"],
        title=section["title"],
        attempt=section["attempt"],
        answered=len(answered_rows),
        unanswered_required=unanswered_required,
        awaiting_mark=awaiting,
        mark=mark,
        max_mark=section["max_mark"],
        questions=rows,
        marked_mark=(
            round(tally.marked_mark, 6) if tally is not None and tally.marked_max > 0 else None
        ),
        marked_max=float(tally.marked_max) if tally is not None else 0.0,
        unmarked=tally.unmarked if tally is not None else 0,
        unmarked_max=float(tally.unmarked_max) if tally is not None else 0.0,
    )
    return result, tally or mock_subtotals.Tally()


def paper_results(attempt: dict[str, Any], marked: Any) -> PaperResults:
    """Group M09's API-18 result (`marked`) by paper part. `attempt` is the stored document."""
    layout = attempt.get("paper")
    if not layout:
        raise AppError(404, "NOT_FOUND", "This attempt is not a practice paper.")
    responses = {r["question_id"]: r for r in attempt.get("responses") or []}
    items = {i.question_id: i for i in marked.items}
    snapshots = {s["question_id"]: s for s in attempt.get("snapshots") or []}
    parts = [_section_result(s, responses, items, snapshots) for s in layout["sections"]]
    sections = [part for part, _ in parts]
    total = None
    subtotal = None
    if items and all(s.mark is not None for s in sections):
        total = round(sum(s.mark or 0.0 for s in sections), 6)
    if items:
        everything = mock_subtotals.Tally()
        for _, tally in parts:
            everything.add(tally)
        subtotal = PaperSubtotal(
            mark=round(everything.marked_mark, 6) if everything.marked_max > 0 else None,
            max_mark=float(everything.marked_max),
            unmarked_questions=everything.unmarked,
            unmarked_max=float(everything.unmarked_max),
            summary=mock_subtotals.summary(everything),
        )
        message = (
            "Every answer that counts has a mark."
            if total is not None
            else "Incomplete written sections or short answers that need review prevent a full score, so "
            "there is no paper total. The subtotal counts only marks that exist. Unmarked "
            "answers are not zeros."
        )
    else:
        message = _MESSAGES.get(marked.status, marked.message)
    return PaperResults(
        attempt_id=str(attempt["_id"]),
        status=marked.status,
        title=layout["title"],
        total_mark=total,
        total_max=layout["total_marks"],
        message=message,
        sections=sections,
        subtotal=subtotal,
    )


# --- service entry points (routes call these) ----------------------------------------------


def read_preview(subject_id: str) -> PaperPreview:
    subject = subjects.find_by_id(content_common.parse_id(subject_id))
    if subject is None:
        raise content_common.not_found()
    return PaperPreview(subject_id=str(subject["_id"]), layout=preview(subject))


def read_paper_results(attempt_id: str, user_id: ObjectId) -> PaperResults:
    attempt = attempts.find_owned(content_common.parse_id(attempt_id), user_id)
    if attempt is None:
        raise content_common.not_found()
    return paper_results(attempt, results.read_results(attempt_id, user_id))
