"""M08 reviewed outline templates (FR-043, SRS 4.9.3).

Fixed, team-written section plans. They are reviewed through pull requests like any other
code: change a template's text -> bump its `version`, so a saved screenshot or test can name
the exact template it came from. The assistant only adds retrieved sentences (with their
citations) to the section marked `points`; it never writes answer text itself.

These are practice outlines, not official FPSC marking schemes.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class TemplateSection:
    heading: str
    guidance: str
    points: bool = False  # retrieved topic points are listed under this section


@dataclass(frozen=True)
class OutlineTemplate:
    template_id: str
    version: int
    title: str
    sections: tuple[TemplateSection, ...]


ANSWER = OutlineTemplate(
    template_id="descriptive-answer",
    version=1,
    title="Descriptive answer outline",
    sections=(
        TemplateSection(
            "Introduction",
            "Answer the question directly in two or three sentences and say how the answer "
            "is organised.",
        ),
        TemplateSection(
            "Background",
            "Give only the context the reader needs: dates, people or terms the question "
            "depends on.",
        ),
        TemplateSection(
            "Main points",
            "One paragraph per point. Open with a topic sentence, then support it with a fact, "
            "date or example from your reading.",
            points=True,
        ),
        TemplateSection(
            "Analysis",
            "Explain why the points matter for the question: causes, effects or significance.",
        ),
        TemplateSection(
            "Conclusion",
            "Tie the points back to the question in a few sentences. Add no new points here.",
        ),
    ),
)

ISSUE = OutlineTemplate(
    template_id="current-affairs-issue",
    version=1,
    title="Current-affairs issue outline",
    sections=(
        TemplateSection(
            "Introduction",
            "Define the issue and state your position on the question in two or three sentences.",
        ),
        TemplateSection(
            "Background",
            "Summarise how the issue developed, with the key dates and actors.",
        ),
        TemplateSection(
            "Key dimensions",
            "Cover the political, economic, social or strategic sides one paragraph at a time, "
            "each supported by evidence.",
            points=True,
        ),
        TemplateSection(
            "Implications for Pakistan",
            "Explain what the issue means for Pakistan and the region.",
        ),
        TemplateSection(
            "Way forward",
            "Suggest practical, specific policy options and who would carry them out.",
        ),
        TemplateSection(
            "Conclusion",
            "Restate your position in new words and close the argument.",
        ),
    ),
)

ESSAY = OutlineTemplate(
    template_id="argumentative-essay",
    version=1,
    title="Argumentative essay outline",
    sections=(
        TemplateSection(
            "Introduction and thesis",
            "Set the context briefly and end with one clear thesis that answers the topic.",
        ),
        TemplateSection(
            "Arguments",
            "Three to five arguments, one per paragraph, each opened by a topic sentence and "
            "supported by facts, examples or data.",
            points=True,
        ),
        TemplateSection(
            "Counter-argument",
            "State the strongest opposing view fairly, then answer it.",
        ),
        TemplateSection(
            "Conclusion",
            "Restate the thesis in new words and give a way forward. Add no new arguments.",
        ),
    ),
)

PRECIS = OutlineTemplate(
    template_id="precis",
    version=1,
    title="Précis plan",
    sections=(
        TemplateSection(
            "Central idea",
            "Read the passage twice and write its central idea in one sentence of your own.",
        ),
        TemplateSection(
            "Title",
            "Give a short title that names the central idea.",
        ),
        TemplateSection(
            "Supporting ideas",
            "List only the ideas that support the central idea. Leave out examples, "
            "repetition and figures of speech.",
            points=True,
        ),
        TemplateSection(
            "Writing",
            "Write one connected paragraph, in the third person and your own words, about one "
            "third of the passage's length.",
        ),
    ),
)

BY_SUBJECT_CODE = {"ENG-ESSAY": ESSAY, "ENG-PC": PRECIS, "CA": ISSUE}

NOTE = (
    "A practice outline written and reviewed by the team, not an official FPSC scheme. "
    "Points are sentences copied from approved study material; you write the answer."
)


def for_subject(subject_code: str | None) -> OutlineTemplate:
    """The template for a subject; any other subject gets the descriptive-answer outline."""
    return BY_SUBJECT_CODE.get(subject_code or "", ANSWER)


def writing_kind(subject_code: str | None) -> str:
    """The `writing_checks` question type a draft for this subject is checked as."""
    return {"ENG-ESSAY": "ESSAY", "ENG-PC": "PRECIS"}.get(subject_code or "", "DESCRIPTIVE")
