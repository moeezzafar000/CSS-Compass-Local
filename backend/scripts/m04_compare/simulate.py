"""Synthetic students for the M04 recency check (D50). Every history here is made up.

The design is fixed in docs/experiments/M04-recency-weighting.md ("Synthetic students"). Only the
standard library is used, so a seed gives the same students on every machine with Python 3.12.
"""

import math
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.schemas.recommendations import MethodGroup
from app.services.evidence import ScoredItem

SCENARIOS = ("stable", "improving", "declining")
N_TOPICS = 6
MCQ_PER_TOPIC, SHORT_PER_TOPIC = 10, 4
SHORT_MAX = 5
DIFFICULTY_SD = 0.6
GUESS = 0.25
HISTORY_MIN, HISTORY_MAX = 18, 48
OPENED_P = 0.3
RESOURCE_TYPES = ("NOTE", "NOTE", "MODEL_ANSWER", "PAPER", "BOOK", "VIDEO", "ARTICLE")
RESOURCES_MIN, RESOURCES_MAX = 2, 5
SUBJECT_ID = "5" * 24
START = datetime(2026, 1, 1, tzinfo=UTC)


def topic_id(index: int) -> str:
    return f"{index + 1:024x}"


TOPICS = tuple(topic_id(i) for i in range(N_TOPICS))  # syllabus order


@dataclass(frozen=True)
class Question:
    question_id: str
    topic_id: str
    question_type: str  # MCQ or SHORT
    max_mark: int
    difficulty: float


@dataclass(frozen=True)
class World:
    """One split's question bank and published resources (shared by all its students)."""

    bank: dict[str, tuple[Question, ...]]
    resources: tuple[dict, ...]


@dataclass(frozen=True)
class Student:
    scenario: str
    index: int
    theta_start: tuple[float, ...]
    theta_end: tuple[float, ...]
    items: tuple[ScoredItem, ...]
    opened: frozenset[str]

    @property
    def length(self) -> int:
        return len(self.items)

    @property
    def weakest(self) -> str:
        """The true weakest topic at the moment of the recommendation (lowest final ability)."""
        return TOPICS[min(range(N_TOPICS), key=lambda t: self.theta_end[t])]

    def mastery(self, topic: str) -> float:
        return sigmoid(self.theta_end[TOPICS.index(topic)])


def sigmoid(value: float) -> float:
    return 1 / (1 + math.exp(-value))


def make_world(seed: int) -> World:
    rng = random.Random(seed)
    bank: dict[str, tuple[Question, ...]] = {}
    serial = 0
    for topic in TOPICS:
        questions = []
        for kind, count, max_mark in (
            ("MCQ", MCQ_PER_TOPIC, 1),
            ("SHORT", SHORT_PER_TOPIC, SHORT_MAX),
        ):
            for _ in range(count):
                serial += 1
                questions.append(
                    Question(f"a{serial:023x}", topic, kind, max_mark, rng.gauss(0, DIFFICULTY_SD))
                )
        bank[topic] = tuple(questions)
    resources = []
    serial = 0
    for topic in TOPICS:
        for _ in range(rng.randint(RESOURCES_MIN, RESOURCES_MAX)):
            serial += 1
            resources.append(
                {"_id": f"b{serial:023x}", "type": rng.choice(RESOURCE_TYPES), "topic_ids": [topic]}
            )
    return World(bank, tuple(resources))


def abilities(scenario: str, rng: random.Random) -> tuple[list[float], list[float]]:
    """(start, end) ability per topic in logits; the planted topics are drawn at random."""
    start = [rng.uniform(0.2, 2.0) for _ in range(N_TOPICS)]
    planted = rng.sample(range(N_TOPICS), 2)
    if scenario == "stable":
        start[planted[0]] = rng.uniform(-1.6, -0.6)
        end = list(start)
    elif scenario == "improving":
        start[planted[1]] = rng.uniform(-1.2, -0.4)  # weak, flat: the true weakest at the end
        end = list(start)
        start[planted[0]] = rng.uniform(-2.2, -1.6)  # recovering
        end[planted[0]] = rng.uniform(0.8, 1.6)
    elif scenario == "declining":
        start[planted[1]] = rng.uniform(-0.9, -0.2)  # weak, flat
        end = list(start)
        start[planted[0]] = rng.uniform(0.8, 1.6)  # fading: the true weakest at the end
        end[planted[0]] = rng.uniform(-2.2, -1.6)
    else:
        raise ValueError(f"unknown scenario {scenario!r}")
    return start, end


def mark(question: Question, theta: float, rng: random.Random) -> int:
    p = sigmoid(theta - question.difficulty)
    if question.question_type == "MCQ":
        return 1 if rng.random() < GUESS + (1 - GUESS) * p else 0
    return sum(1 for _ in range(SHORT_MAX) if rng.random() < p)


def make_student(world: World, scenario: str, index: int, rng: random.Random) -> Student:
    start, end = abilities(scenario, rng)
    length = rng.randint(HISTORY_MIN, HISTORY_MAX)
    items = []
    for i in range(length):
        tau = i / (length - 1)
        t = rng.randrange(N_TOPICS)
        question = rng.choice(world.bank[TOPICS[t]])
        theta = start[t] + (end[t] - start[t]) * tau
        value = mark(question, theta, rng)
        items.append(
            ScoredItem(
                question_id=question.question_id,
                question_type=question.question_type,
                topic_ids=(question.topic_id,),
                subject_id=SUBJECT_ID,
                method=MethodGroup.OBJECTIVE,
                mark=float(value),
                max_mark=float(question.max_mark),
                x=value / question.max_mark,
                submitted_at=START + timedelta(days=i),
                evaluation_revision=1,
            )
        )
    opened = frozenset(r["_id"] for r in world.resources if rng.random() < OPENED_P)
    return Student(scenario, index, tuple(start), tuple(end), tuple(items), opened)


def make_students(world: World, scenario: str, count: int, seed: int) -> list[Student]:
    rng = random.Random(seed)
    return [make_student(world, scenario, i, rng) for i in range(count)]
