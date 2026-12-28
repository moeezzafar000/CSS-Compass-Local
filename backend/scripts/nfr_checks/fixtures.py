"""Synthetic load content: the placeholder fixtures plus generated notes and MCQs.

Everything generated is invented filler, marked "[Synthetic load]", deterministic (fixed seed)
and written to a folder outside Git. It is load-test data only: never evaluation data and
never imported into a real database.
"""

import json
import random
import shutil
from pathlib import Path
from typing import Any

LOAD_LABEL = "[Synthetic load]"
LOAD_SUBJECT = "GSA"  # the subject that receives the 30 load MCQs
LOAD_MCQS = 30
WRITING_WORD_LIMIT = 600

# Neutral study words, so a search for any of them has matches across subjects.
_VOCABULARY = (
    "constitution federal province assembly senate court judiciary budget inflation trade "
    "export import energy water climate glacier monsoon flood agriculture industry treaty "
    "region border security policy reform education health census election governance "
    "accountability transparency economy growth deficit revenue taxation planning science "
    "technology research innovation environment pollution forest river canal irrigation "
    "history movement independence resolution amendment parliament cabinet minister"
)
WORDS = tuple(_VOCABULARY.split())
SEARCH_TERMS = (
    "constitution",
    "inflation",
    "glacier",
    "irrigation",
    "election",
    "budget deficit",
    "climate policy",
    "water treaty",
    "parliament reform",
    "energy security",
)


def _sentence(rng: random.Random) -> str:
    words = rng.sample(WORDS, rng.randint(8, 14))
    return " ".join(words).capitalize() + "."


def _body(rng: random.Random, title: str, words: int) -> str:
    lines = [f"# {title}", "", "Synthetic filler for load tests only. Not study material.", ""]
    count = 0
    while count < words:
        paragraph = " ".join(_sentence(rng) for _ in range(4))
        count += len(paragraph.split())
        lines += [paragraph, ""]
    return "\n".join(lines)


def _load(folder: Path, name: str) -> dict[str, Any]:
    return json.loads((folder / name).read_text(encoding="utf-8"))


def _save(folder: Path, name: str, body: dict[str, Any]) -> None:
    (folder / name).write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")


def build(source: Path, target: Path, notes: int, seed: int = 2026) -> dict[str, int]:
    """Copy the placeholder fixtures to `target` and add `notes` notes and 30 GSA MCQs.

    Returns what was added. `target` must not exist.
    """
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("*.csv", "*.xml"))
    rng = random.Random(seed)
    subjects = _load(target, "subjects.json")["subjects"]

    resources = _load(target, "resources.json")
    for number in range(1, notes + 1):
        subject = subjects[number % len(subjects)]
        topic = subject["topics"][number % len(subject["topics"])]
        title = f"{LOAD_LABEL} {' '.join(rng.sample(WORDS, 3))} note {number:04d}"
        resources["resources"].append(
            {
                "key": f"LOAD-NOTE-{number:04d}",
                "type": "NOTE",
                "title": title,
                "subject": subject["code"],
                "topics": [topic["code"]],
                "source": "TEAM-PLACEHOLDER",
                "body_markdown": _body(rng, title, rng.randint(150, 450)),
            }
        )
    _save(target, "resources.json", resources)

    mcqs = _load(target, "questions_mcq.json")
    gsa = next(s for s in subjects if s["code"] == LOAD_SUBJECT)
    for number in range(1, LOAD_MCQS + 1):
        options = [{"id": letter, "text": _sentence(rng)} for letter in "ABCD"]
        mcqs["questions"].append(
            {
                "key": f"LOAD-MCQ-{number:02d}",
                "subject": LOAD_SUBJECT,
                "topics": [gsa["topics"][number % len(gsa["topics"])]["code"]],
                "source": "TEAM-PLACEHOLDER",
                "prompt": f"{LOAD_LABEL} Item {number:02d}: which option is the key?",
                "options": options,
                "correct": "ABCD"[number % 4],
                "max_mark": 1,
                "explanation": f"{LOAD_LABEL} Filler explanation.",
            }
        )
    _save(target, "questions_mcq.json", mcqs)

    # NFR-03 times answers of up to 600 words; the placeholder questions allow 400. The copy
    # (never the repo's fixtures) raises them to the pilot maximum, 600.
    written = _load(target, "questions_descriptive.json")
    for question in written["questions"]:
        question["word_limit"] = WRITING_WORD_LIMIT
    _save(target, "questions_descriptive.json", written)
    return {"notes": notes, "mcqs": LOAD_MCQS, "descriptive_word_limit": WRITING_WORD_LIMIT}


_NOUNS_TEXT = (
    "constitution province assembly senate court judiciary budget inflation trade export energy "
    "water climate glacier monsoon flood agriculture industry treaty region border security "
    "policy reform education health census election governance accountability transparency "
    "economy growth deficit revenue taxation planning science technology research innovation "
    "environment pollution forest river canal irrigation history movement independence "
    "resolution amendment parliament cabinet minister railway port harbour highway village "
    "city district council tribunal ombudsman audit pension subsidy tariff currency bank "
    "market labour wage school university hospital clinic vaccine drought harvest wheat cotton "
    "textile mineral copper coal pipeline grid dam reservoir aquifer coastline fishery tourism "
    "heritage archive museum library newspaper broadcaster charter mandate quota merit civil "
    "service bureaucracy police prison verdict appeal statute ordinance federation diplomacy "
    "alliance embassy refugee migration remittance investment loan debt bond credit"
)
_NOUNS = tuple(_NOUNS_TEXT.split())
_VERBS_TEXT = (
    "affects shapes improves reduces supports limits requires strengthens weakens influences "
    "explains reflects protects expands delays funds guides reviews balances challenges "
    "restricts encourages measures links divides unites replaces rebuilds slows speeds "
    "threatens secures empowers questions documents records predicts sustains drives"
)
_VERBS = tuple(_VERBS_TEXT.split())
_ADJECTIVES_TEXT = (
    "federal provincial local national regional economic political social legal fiscal "
    "monetary rural urban coastal northern southern modern historic weak strong stable "
    "uneven gradual sudden costly cheap public private elected appointed annual seasonal "
    "careful lasting narrow broad"
)
_ADJECTIVES = tuple(_ADJECTIVES_TEXT.split())


def _prose(rng: random.Random) -> str:
    """One plain sentence with a verb, so the answer reads as prose, not a keyword list."""
    first, second, third = rng.sample(_NOUNS, 3)
    return (
        f"The {rng.choice(_ADJECTIVES)} {first} {rng.choice(_VERBS)} the {second} of the "
        f"{rng.choice(_ADJECTIVES)} {third}."
    )


def writing_answer(rng: random.Random, words: int, marker: str, model_answer: str) -> str:
    """A synthetic written answer of about `words` words (never over 590).

    Plain sentences with verbs and a wide vocabulary, so it passes the M05 input checks (not a
    keyword list, not repetitive) and takes the full model path; each sentence of the rubric's
    placeholder model answer is used at most once, so the marker finds some points.
    `marker` is a unique value the log scan looks for.
    """
    words = min(words, 590)
    reference = [s.strip() + "." for s in model_answer.replace("\n", " ").split(".") if s.strip()]
    rng.shuffle(reference)
    parts = [f"Synthetic answer {marker}."]
    while sum(len(p.split()) for p in parts) < words:
        if reference and rng.random() < 0.3:
            parts.append(reference.pop())
        else:
            parts.append(_prose(rng))
    text = " ".join(" ".join(parts).split()[:words])
    return text if text.endswith(".") else text + "."
