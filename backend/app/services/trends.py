"""M06 past-paper topic trends (API-22).

A "paper" is one exam year of one subject. A topic is counted once per paper however many of
that paper's questions are tagged with it. Published paper outlines supplement published
questions. A real question takes precedence over an outline at the same year and number.

    F = papers with the topic / papers counted
    w = 1 / (1 + latest paper year - this paper's year), so the latest paper weighs 1, a paper
        a year older 1/2, two years older 1/3 ...   (SRS 5.1.5, Algorithm 5.5: inverse age)
    R = weight of the papers with the topic / weight of all papers
    H = 0.7 F + 0.3 R                                            (SRS 5.1.5, FR-033)

Order: H, then more papers, then topic code (then topic id, only so the order is total). H is
computed with exact fractions so that two topics that are equal on paper are equal here and
the tie-breaks apply; the rounded score is only what is shown.

With fewer than MIN_PAPERS papers the topics are still ranked and the response carries the
small-inventory warning (SRS I.4). An empty inventory gives no ranking. Any change to the
rule is a new RULE_VERSION.
"""

from collections import Counter, defaultdict
from fractions import Fraction
from typing import Any

from bson import ObjectId

from app.errors import AppError
from app.repositories import paper_inventory, question_versions, resources, subjects, topics
from app.schemas.trends import (
    PaperInventory,
    SourceQuestion,
    TrendItem,
    TrendQuery,
    TrendsOut,
    UnavailablePaper,
)

RULE_VERSION = "M06-R2"
W_FREQUENCY, W_RECENCY = Fraction(7, 10), Fraction(3, 10)
MIN_PAPERS = 5
DECIMALS = 4

MESSAGE_THIN = (
    "Small inventory: only {have} papers are recorded (fewer than {min}). "
    "The ranking below is shown but is weak evidence."
)
MESSAGE_EMPTY = "No past-paper questions are tagged for this subject yet."
MESSAGE_OK = "History only. A topic that appeared often may not appear next year."

# FR-031: always shown, because the inventory is hand-transcribed. The second sentence depends on
# whether the paper inventory (D53) gives each counted paper's real question count.
LIMIT_SCOPE = "Counts cover only the questions that were transcribed, reviewed and published here."
LIMIT_UNKNOWN = (
    "The system does not know how many questions the real paper had for {years}, so those "
    "papers may be only partly recorded."
)
LIMIT_PARTIAL = "{year}: {have} of the paper's {expected} questions are recorded."
LIMIT_THIN = "Fewer than {min} papers are recorded ({have}), so this ranking rests on little data."
LIMIT_GAPS = "No paper recorded for {years} (between {first} and {last})."
LIMIT_UNAVAILABLE = "Paper not available for {year}: {reason}"
# FR-032: a question tagged with several topics counts under each of them.
LIMIT_MULTI = (
    "{count} of the questions counted {verb} tagged with more than one topic and {count_under} "
    "under each of those topics, so topic counts add up to more than the questions."
)


def paper_weights(paper_years: list[int]) -> dict[int, Fraction]:
    """Recency weight of each paper: 1 / (1 + latest paper year - its year). Not empty."""
    latest = max(paper_years)
    return {year: Fraction(1, 1 + latest - year) for year in paper_years}


def score_parts(
    appearances: set[int], weights: dict[int, Fraction]
) -> tuple[Fraction, Fraction, Fraction]:
    """(F, R, H) for one topic, exactly. `weights` covers every paper counted."""
    frequency = Fraction(len(appearances), len(weights))
    recency = sum((weights[year] for year in appearances), Fraction(0)) / sum(weights.values())
    return frequency, recency, W_FREQUENCY * frequency + W_RECENCY * recency


def heat(appearances: set[int], paper_years: list[int]) -> float:
    """H for one topic, rounded for display. `paper_years` must not be empty."""
    return round(float(score_parts(appearances, paper_weights(paper_years))[2]), DECIMALS)


def order_key(score: Fraction, count: int, code: str, topic_id: str) -> tuple[Any, ...]:
    """Sort key: H high to low, then more papers, then topic code, then id."""
    return (-score, -count, code, topic_id)


def _shown(value: Fraction) -> float:
    return round(float(value), DECIMALS)


def _latest_versions(documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One record per question. Approving a new version withdraws the old one in a separate
    write, so a crash between the two can leave both published: the newest version wins."""
    newest: dict[Any, dict[str, Any]] = {}
    for document in documents:
        key = document.get("question_id", document.get("_id"))
        if key not in newest or document.get("version", 0) > newest[key].get("version", 0):
            newest[key] = document
    return list(newest.values())


Source = tuple[int, int | None, int]  # year, question number, number of topics tagged


def _appearances(
    documents: list[dict[str, Any]],
) -> tuple[dict[Any, set[int]], dict[Any, set[Source]]]:
    seen: dict[Any, set[int]] = defaultdict(set)
    sources: dict[Any, set[Source]] = defaultdict(set)
    for document in documents:
        year = document["past_paper"]["year"]
        number = document["past_paper"].get("question_no")
        tagged = len(set(document["topic_ids"]))
        for topic_id in document["topic_ids"]:
            seen[topic_id].add(year)
            sources[topic_id].add((year, number, tagged))
    return seen, sources


def _gap_years(paper_years: list[int], query: TrendQuery) -> list[int]:
    """Years inside the range with no paper. The range is the one asked for, else the span of
    the papers found. Nothing is guessed beyond it (the SRS target is 2016 to 2025, but the
    system does not hard-code it)."""
    if not paper_years:
        return []
    first = query.from_year if query.from_year is not None else paper_years[0]
    last = query.to_year if query.to_year is not None else paper_years[-1]
    return [year for year in range(first, last + 1) if year not in set(paper_years)]


def _limitations(
    papers: list[PaperInventory],
    gaps: list[int],
    enough: bool,
    unavailable: list[UnavailablePaper],
    multi: int,
) -> list[str]:
    lines = [LIMIT_SCOPE]
    unknown = [str(p.year) for p in papers if p.expected_questions is None]
    if unknown:
        lines.append(LIMIT_UNKNOWN.format(years=", ".join(unknown)))
    for paper in papers:
        if paper.expected_questions is not None and paper.questions < paper.expected_questions:
            lines.append(
                LIMIT_PARTIAL.format(
                    year=paper.year, have=paper.questions, expected=paper.expected_questions
                )
            )
    if papers and not enough:
        lines.append(LIMIT_THIN.format(min=MIN_PAPERS, have=len(papers)))
    if gaps:
        first, last = papers[0].year, papers[-1].year
        years = ", ".join(str(year) for year in gaps)
        lines.append(LIMIT_GAPS.format(years=years, first=first, last=last))
    lines.extend(LIMIT_UNAVAILABLE.format(year=p.year, reason=p.reason) for p in unavailable)
    if multi:
        plural = multi != 1
        lines.append(
            LIMIT_MULTI.format(
                count=multi,
                verb="are" if plural else "is",
                count_under="count" if plural else "counts",
            )
        )
    return lines


def _inventory(
    subject_id: ObjectId, query: TrendQuery
) -> tuple[dict[int, dict[str, Any]], list[UnavailablePaper]]:
    """Inventory records by year (RECORDED) and the papers marked unavailable (D53)."""
    records = paper_inventory.find_for_subject(subject_id, query.from_year, query.to_year)
    held = {r["year"]: r for r in records if r["status"] == "RECORDED"}
    missing = [
        UnavailablePaper(year=r["year"], reason=r.get("reason") or "")
        for r in records
        if r["status"] == "UNAVAILABLE"
    ]
    return held, missing


def build(query: TrendQuery) -> TrendsOut:
    subject_id = ObjectId(query.subject_id)
    if subjects.find_by_id(subject_id) is None:
        raise AppError(404, "NOT_FOUND", "Subject not found.")
    documents = _latest_versions(
        question_versions.find_past_paper_questions(subject_id, query.from_year, query.to_year)
    )
    taken = {(d["past_paper"]["year"], d["past_paper"].get("question_no")) for d in documents}
    outlines = False
    for y, n, ids in resources.paper_outlines(subject_id, query.from_year, query.to_year):
        if (y, n) not in taken:
            taken.add((y, n))
            outlines = True
            documents.append({"past_paper": {"year": y, "question_no": n}, "topic_ids": ids})
    seen, source_questions = _appearances(documents)
    paper_years = sorted({d["past_paper"]["year"] for d in documents})
    per_paper = Counter(d["past_paper"]["year"] for d in documents)
    rows = {row["_id"]: row for row in topics.find_by_ids(seen)}
    enough = len(paper_years) >= MIN_PAPERS
    weights = paper_weights(paper_years) if paper_years else {}
    scored = [
        (topic_id, sorted(years), *score_parts(years, weights))
        for topic_id, years in seen.items()
        if topic_id in rows
    ]
    # H, then more papers, then topic code, then id: the order is the same on every call.
    scored.sort(
        key=lambda r: order_key(r[4], len(r[1]), str(rows[r[0]].get("code", "")), str(r[0]))
    )
    items = [
        TrendItem(
            topic_id=str(topic_id),
            name=rows[topic_id]["name"],
            count=len(years),
            years=years,
            last_year=years[-1],
            frequency=_shown(frequency),
            recency=_shown(recency),
            rank=position,
            score=_shown(score),
            questions=[
                SourceQuestion(year=year, question_no=number, topic_count=tagged)
                for year, number, tagged in sorted(
                    source_questions[topic_id], key=lambda q: (q[0], q[1] or 0)
                )
            ],
        )
        for position, (topic_id, years, frequency, recency, score) in enumerate(scored, start=1)
    ]
    if not paper_years:
        message = MESSAGE_EMPTY
    elif not enough:
        message = MESSAGE_THIN.format(min=MIN_PAPERS, have=len(paper_years))
    else:
        message = MESSAGE_OK
    held, unavailable = _inventory(subject_id, query)
    # A year marked unavailable is explained, so it is not also listed as an unexplained gap.
    explained = {paper.year for paper in unavailable}
    gaps = [year for year in _gap_years(paper_years, query) if year not in explained]
    papers = [
        PaperInventory(
            year=year,
            questions=per_paper[year],
            weight=_shown(weights[year]),
            expected_questions=held.get(year, {}).get("expected_questions"),
        )
        for year in paper_years
    ]
    multi = sum(1 for d in documents if len(set(d["topic_ids"])) > 1)
    limitations = _limitations(papers, gaps, enough, unavailable, multi)
    if outlines:
        limitations[0] = (
            "Includes topic outlines of FPSC papers. Tags are study aids pending subject review. "
            "Subparts count together under their question number."
        )
    return TrendsOut(
        rule_version=RULE_VERSION,
        papers_counted=len(paper_years),
        questions_counted=len(documents),
        paper_years=paper_years,
        min_papers=MIN_PAPERS,
        enough_data=enough,
        message=message,
        papers=papers,
        missing_years=gaps,
        unavailable=unavailable,
        multi_topic_questions=multi,
        limitations=limitations,
        items=items,
    )
