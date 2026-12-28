"""M06 approved question templates (FR-034).

A template is fixed wording with two blanks, the topic name and the source titles. When the
topic has sub-topics in the syllabus, a fixed closing sentence names them (version 2). Nothing
is written by a model, and a draft is a practice prompt, never a prediction of a future paper
(BR-10). Editing the wording of a template means a new `version`.
"""

from dataclasses import dataclass

GENERATOR_TEMPLATE = "TEMPLATE"


@dataclass(frozen=True)
class QuestionTemplate:
    id: str
    version: int
    type: str  # a rubric-assessed question type
    label: str
    wording: str  # {topic} and {sources} are the only blanks
    max_mark: float

    def fill(self, topic: str, source_titles: list[str], subtopics: list[str] | None = None) -> str:
        text = self.wording.format(topic=topic, sources="; ".join(source_titles))
        if subtopics:
            text += f" Refer in particular to: {'; '.join(subtopics)}."
        return text


TEMPLATES: tuple[QuestionTemplate, ...] = (
    QuestionTemplate(
        "EXPLAIN",
        2,
        "DESCRIPTIVE",
        "Explain",
        "Explain the main points a candidate should know about {topic}. "
        "Support your answer with reference to the study material: {sources}.",
        10,
    ),
    QuestionTemplate(
        "ANALYSE",
        2,
        "ANALYTICAL",
        "Analyse",
        "Critically analyse {topic}. Discuss its causes, its effects and one point of "
        "disagreement, drawing on: {sources}.",
        10,
    ),
    QuestionTemplate(
        "SHORT_NOTE",
        2,
        "DESCRIPTIVE",
        "Short note",
        "Write a short note on {topic}, covering the key facts found in: {sources}.",
        5,
    ),
    QuestionTemplate(
        "DISCUSS",
        2,
        "DESCRIPTIVE",
        "Discuss",
        "Discuss the importance of {topic} for a CSS candidate, giving relevant facts, "
        "dates or examples from: {sources}.",
        10,
    ),
    QuestionTemplate(
        "EVALUATE",
        2,
        "ANALYTICAL",
        "Evaluate",
        "Evaluate the arguments for and against the main positions on {topic}, "
        "and reach a reasoned conclusion using: {sources}.",
        10,
    ),
)

_BY_ID = {template.id: template for template in TEMPLATES}


def find(template_id: str) -> QuestionTemplate | None:
    return _BY_ID.get(template_id)
