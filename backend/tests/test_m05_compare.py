"""A1.11: the M05 comparison tools (E1 TF-IDF, E2 MiniLM, E3 abstention; SRS 6.8).

Everything here is synthetic. The "MiniLM" side is a character-trigram stand-in so CI needs no
model; the TF-IDF side is the real baseline (scikit-learn, `uv sync --group experiments`).
A split called TEST appears only in made-up rows inside temporary folders.
"""

import csv
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from scripts.m05_compare import dataset, export, labels, metrics, score
from scripts.m05_compare.dataset import COLUMNS, DatasetError
from scripts.m05_compare.metrics import DETECTED, MISSING, UNCERTAIN, status

sklearn = pytest.importorskip("sklearn")
from scripts.m05_compare.tfidf import TfidfEncoder, preprocess  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "data" / "fixtures" / "m05_comparison_synthetic.json"
RUBRICS = ROOT / "data" / "fixtures" / "rubrics.json"


class TrigramEncoder:
    """Deterministic stand-in for MiniLM: hashed character trigrams, L2-normalised."""

    model_id = "test/trigram"
    max_tokens = 256

    def __init__(self) -> None:
        self.seen: list[str] = []

    def count_tokens(self, text: str) -> int:
        return len(text.split())

    def encode(self, texts: list[str]) -> np.ndarray:
        self.seen.extend(texts)
        out = np.zeros((len(texts), 512), dtype=np.float32)
        for row, text in enumerate(texts):
            padded = f"  {text.lower()}  "
            for i in range(len(padded) - 2):
                out[row, hash(padded[i : i + 3]) % 512] += 1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(norms == 0, 1, norms)


class Recording(TfidfEncoder):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.seen: list[str] = []

    def encode(self, texts: list[str]) -> np.ndarray:
        self.seen.extend(texts)
        return super().encode(texts)


# ---- statuses and metrics -----------------------------------------------------------------


def test_status_boundaries_match_the_application() -> None:
    assert [status(x, 0.45, 0.70, False, False) for x in (0.449, 0.45, 0.699, 0.70)] == [
        MISSING,
        UNCERTAIN,
        UNCERTAIN,
        DETECTED,
    ]
    assert status(0.99, 0.45, 0.70, True, False) == UNCERTAIN  # a caution rule always wins
    assert status(0.10, 0.45, 0.70, True, False) == UNCERTAIN  # even on a low score
    assert status(0.99, 0.45, 0.70, False, True) == UNCERTAIN  # negation at a high score
    assert status(0.40, 0.45, 0.70, False, True) == MISSING  # negation below low: not applied
    assert status(None, 0.45, 0.70, False, False) == MISSING  # unsupported: nothing claimed


def test_status_agrees_with_the_app_rule_on_every_grid_pair() -> None:
    from app.services.semantic_evaluation import EvaluatorConfig, concept_status

    names = {"detected": DETECTED, "uncertain": UNCERTAIN, "not_detected": MISSING}
    for low, high in metrics.GRIDS["minilm"] + metrics.GRIDS["tfidf"][::7]:
        config = EvaluatorConfig(t_low=low, t_high=high)
        for x in (low - 1e-9, low, (low + high) / 2, high - 1e-9, high, 0.999):
            for caution in (False, True):
                app = names[concept_status(x, caution, config).value]
                assert status(x, low, high, caution, False) == app


def answer(scores, golds, *, weights=None, caution=None, supported=True, note=False, family="F"):
    weights = weights or [1.0] * len(scores)
    caution = caution or [False] * len(scores)
    rows = tuple(
        metrics.ConceptRow(f"c{i + 1}", w, g, s, c, False)
        for i, (s, g, w, c) in enumerate(zip(scores, golds, weights, caution, strict=True))
    )
    return metrics.Answer(
        "r", "w", "p", family, "PA", supported, note, {"tfidf": rows, "minilm": rows}
    )


def one(a, low=0.45, high=0.70, abstain=True):
    return metrics.summary(metrics.score_answers([a], "minilm", low, high, abstain))


def test_one_uncertain_of_four_is_eligible_two_are_not() -> None:
    a = answer([0.8, 0.8, 0.8, 0.5], [2, 2, 2, 2])
    s = one(a)
    assert s["eligible"] == 1 and s["coverage_mae"] == 25.0 and s["fn"] == 1
    b = answer([0.8, 0.8, 0.5, 0.5], [2, 2, 2, 2])
    s = one(b)
    assert s["eligible"] == 0 and s["coverage_mae"] is None and s["fn"] == 2
    assert one(b, abstain=False)["eligible"] == 1  # E3: abstention removed, nothing else


def test_caution_unsupported_and_input_notes_are_never_eligible() -> None:
    assert one(answer([0.8] * 4, [2] * 4, caution=[True, False, False, False]))["eligible"] == 0
    unsupported = one(answer([None] * 4, [2] * 4, supported=False))
    assert unsupported["eligible"] == 0 and unsupported["fn"] == 4  # kept in recall
    assert one(answer([0.8] * 4, [2] * 4, note=True), abstain=False)["eligible"] == 0


def test_coverage_error_uses_normalised_weights() -> None:
    a = answer([0.8, 0.1, 0.1, 0.1], [2, 2, 0, 0], weights=[3, 1, 2, 2])
    assert one(a)["coverage_mae"] == pytest.approx(100 * 1 / 8)


def test_undefined_metrics_are_none_never_zero() -> None:
    s = one(answer([0.1] * 4, [0] * 4))
    assert s["precision"] is None and s["recall"] is None and s["f1"] is None
    assert s["tn"] == 4 and s["quadratic_kappa"] is None  # one category on each side


def test_kappa_matches_scikit_learn() -> None:
    from sklearn.metrics import cohen_kappa_score

    gold = [0, 0, 1, 2, 2, 1, 0, 2, 2, 1, 0, 0]
    pred = [0, 1, 1, 2, 1, 1, 0, 2, 0, 2, 0, 1]
    ours = metrics.quadratic_kappa(Counter(zip(gold, pred, strict=True)))
    assert ours == pytest.approx(cohen_kappa_score(gold, pred, weights="quadratic"))


def test_tuning_needs_precision_then_takes_f1_eligibility_high_low() -> None:
    answers = [answer([0.65, 0.65, 0.3, 0.3], [2, 2, 0, 0], family=f"F{i}") for i in range(3)]
    tuned = metrics.tune(answers, "minilm")
    # 0.65 is detected only with high 0.60; every low gives the same counts, so the lowest
    # low wins the final tie (D24.1 proposed rule).
    assert (tuned["low"], tuned["high"], tuned["qualified"]) == (0.35, 0.60, True)
    assert len(tuned["grid"]) == 9 and len(metrics.GRIDS["tfidf"]) == 171


def test_tuning_without_a_qualifying_pair_is_flagged() -> None:
    answers = [answer([0.9, 0.9, 0.9, 0.9], [2, 0, 0, 0])]
    tuned = metrics.tune(answers, "minilm")
    assert tuned["qualified"] is False and tuned["qualified_pairs"] == 0


def test_bootstrap_is_seeded_and_resamples_families() -> None:
    scored = metrics.score_answers(
        [answer([0.8, 0.1], [2, 0], family=f"F{i}") for i in range(4)], "minilm", 0.45, 0.7
    )
    first = metrics.bootstrap(scored, scored, seed=2027, draws=50)
    assert first == metrics.bootstrap(scored, scored, seed=2027, draws=50)
    assert first["families"] == 4 and first["f1_minilm_minus_tfidf"]["bounds"] == [0.0, 0.0]


# ---- TF-IDF ---------------------------------------------------------------------------------


def test_tfidf_keeps_negation_and_is_l2_normalised() -> None:
    assert preprocess("It DIDN'T happen") == "it did not happen"
    corpus = ["the plan was not approved", "the plan was approved"]
    enc = TfidfEncoder(corpus, lambda t: len(t.split()), 256)
    vectors = enc.encode(["plan not approved", "plan approved", "zzz qqq"])
    assert np.allclose(np.linalg.norm(vectors[:2], axis=1), 1.0)
    assert float(vectors[0] @ vectors[1]) < 1.0  # "not" changes the vector
    assert enc.out_of_vocabulary == 1 and not vectors[2].any()
    again = TfidfEncoder(corpus, len, 256)
    assert again.vocabulary_sha256 == enc.vocabulary_sha256


def test_tfidf_is_never_fitted_on_held_out_answers() -> None:
    rubrics = export.load_rubrics(RUBRICS)
    with pytest.raises(DatasetError, match="DEV answers only"):
        export.fit_tfidf(rubrics, [{"split": "TEST", "answer_text": "x"}], TrigramEncoder())


# ---- export -----------------------------------------------------------------------------------


def synthetic_answers() -> list[dict]:
    return export.load_answers(FIXTURE)


def make_export(tmp_path: Path) -> tuple[Path, TrigramEncoder, Recording]:
    rubrics = export.load_rubrics(RUBRICS)
    answers = synthetic_answers()
    minilm = TrigramEncoder()
    corpus = export.targets(rubrics) + [a["answer_text"] for a in answers]
    tfidf = Recording(corpus, minilm.count_tokens, minilm.max_tokens)
    rows = export.export_rows(answers, rubrics, minilm, tfidf)
    path = tmp_path / "export.csv"
    dataset.write_rows(path, rows)
    return path, minilm, tfidf


def test_export_scores_both_methods_on_the_same_inputs(tmp_path) -> None:
    path, minilm, tfidf = make_export(tmp_path)
    # Same windows, sentences and targets reach both vectorisers.
    assert Counter(minilm.seen) == Counter(tfidf.seen) and minilm.seen
    with path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert list(rows[0]) == COLUMNS and COLUMNS[:14] == dataset.TEMPLATE
    by_answer = Counter(r["response_id"] for r in rows)
    assert set(by_answer.values()) == {4} and len(by_answer) == 12
    texts = {a["answer_text"] for a in synthetic_answers()}
    assert not any(v in texts for r in rows for v in r.values())  # no answer text exported
    for rid in by_answer:
        weights = [float(r["weight"]) for r in rows if r["response_id"] == rid]
        assert sum(weights) == pytest.approx(1.0)
    assert {r["gold"] for r in rows} == {""}


def test_export_marks_unsupported_input_without_scores(tmp_path) -> None:
    path, *_ = make_export(tmp_path)
    rows = dataset.read_rows(path)
    listed = [r for r in rows if r["response_id"] == "SYN-CA1-C"]  # a keyword list
    assert {r["supported"] for r in listed} == {"0"}
    assert {r["tfidf"] for r in listed} == {r["minilm"] for r in listed} == {""}
    negated = [r for r in rows if r["response_id"] == "SYN-CA3-B"]
    assert any(r["minilm_negation"] == "1" for r in negated)  # the guard is exported raw
    supported = [r for r in rows if r["supported"] == "1"]
    for r in supported:
        answer_text = next(a for a in synthetic_answers() if a["response_id"] == r["response_id"])[
            "answer_text"
        ]
        for m in ("tfidf", "minilm"):
            start, end = int(r[f"{m}_start"]), int(r[f"{m}_end"])
            assert 0 <= start < end <= len(answer_text)


def test_export_refuses_a_rubric_from_another_subject(tmp_path) -> None:
    rubrics = export.load_rubrics(RUBRICS)
    wrong = {**synthetic_answers()[0], "subject": "CA"}
    with pytest.raises(DatasetError, match="subject differs"):
        export.export_rows([wrong], rubrics, TrigramEncoder(), TrigramEncoder())


# ---- labels and the full development run ---------------------------------------------------


def write_labels(path: Path, drop: int = 0) -> None:
    rows = [
        {"response_id": a["response_id"], "concept_id": c, "label": v}
        for a in json.loads(FIXTURE.read_text(encoding="utf-8"))["answers"]
        for c, v in a["labels"].items()
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["response_id", "concept_id", "label"])
        writer.writeheader()
        writer.writerows(rows[drop:])


def test_join_requires_a_label_for_every_decision(tmp_path) -> None:
    path, *_ = make_export(tmp_path)
    write_labels(tmp_path / "short.csv", drop=1)
    with pytest.raises(DatasetError, match="have no label"):
        labels.join(path, tmp_path / "short.csv", tmp_path / "joined.csv")


def test_development_run_writes_a_synthetic_report_and_never_overwrites(tmp_path) -> None:
    path, *_ = make_export(tmp_path)
    write_labels(tmp_path / "labels.csv")
    labels.join(path, tmp_path / "labels.csv", tmp_path / "joined.csv")
    argv = ["dev", str(tmp_path / "joined.csv"), "--lock", str(tmp_path / "lock.json")]
    argv += ["--report", str(tmp_path / "report.json"), "--data-kind", "synthetic"]
    assert score.main(argv) == 0
    report = json.loads((tmp_path / "report.json").read_text())
    assert report["notice"].startswith("SYNTHETIC DEVELOPMENT OUTPUT")
    assert report["protocol_checks"]["prompt_count"] is False  # 4 prompts, not 18
    assert set(report["results_at_selected"]) == {
        "tfidf",
        "minilm",
        "minilm_without_uncertainty_abstention",
    }
    assert report["results_at_selected"]["tfidf"]["all"]["concepts"] == 48
    assert score.main(argv) == 2  # the lock exists: nothing is overwritten
    assert score.main([*argv, "--protocol"]) == 2  # the D24.1 design is not met


# ---- validation and the frozen held-out run (made-up TEST rows only) -------------------------


def fake_rows(split: str, prefix: str, families: int = 2) -> list[dict]:
    rows = []
    for f in range(families):
        for w in range(2):
            for c in range(4):
                gold, score_value = [(2, 0.9), (0, 0.1), (2, 0.5), (0, 0.2)][c]
                rows.append(
                    {
                        "response_id": f"{prefix}-R{f}{w}",
                        "author_code": f"{prefix}-W{w}",
                        "prompt_key": f"{prefix}-P{f}",
                        "family_id": f"{prefix}-F{f}",
                        "split": split,
                        "subject": "PA" if f % 2 == 0 else "CA",
                        "concept_id": f"c{c + 1}",
                        "weight": "0.25",
                        "gold": str(gold),
                        "tfidf": str(score_value),
                        "minilm": str(score_value),
                        "tfidf_caution": "0",
                        "minilm_caution": "0",
                        "supported": "1",
                        "tfidf_negation": "0",
                        "minilm_negation": "0",
                        "input_note": "0",
                        "tfidf_start": "0",
                        "tfidf_end": "5",
                        "minilm_start": "0",
                        "minilm_end": "5",
                    }
                )
    return rows


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"minilm": ""}, "minilm score is missing"),
        ({"tfidf": "1.5"}, "outside the cosine range"),
        ({"gold": "3"}, "gold label"),
        ({"split": "TEST"}, "expected DEV"),
        ({"weight": "0"}, "weight must be positive"),
        ({"input_note": "1"}, "answer-level columns differ"),
        ({"supported": "0"}, "unsupported answer has no tfidf score"),
    ],
)
def test_invalid_rows_block_the_run(tmp_path, change, message) -> None:
    rows = fake_rows("DEV", "D")
    rows[0].update(change)
    dataset.write_rows(tmp_path / "bad.csv", rows)
    with pytest.raises(DatasetError, match=message):
        dataset.load(tmp_path / "bad.csv", "DEV")


def test_frozen_test_run_checks_lock_script_and_split(tmp_path) -> None:
    dataset.write_rows(tmp_path / "dev.csv", fake_rows("DEV", "D"))
    dev = ["dev", str(tmp_path / "dev.csv"), "--lock", str(tmp_path / "lock.json")]
    assert (
        score.main([*dev, "--report", str(tmp_path / "dev.json"), "--data-kind", "synthetic"]) == 0
    )

    dataset.write_rows(tmp_path / "test.csv", fake_rows("TEST", "T"))
    test = ["test", str(tmp_path / "test.csv"), "--lock", str(tmp_path / "lock.json")]
    test += ["--data-kind", "synthetic"]
    assert score.main([*test, "--report", str(tmp_path / "a.json")]) == 2  # not --frozen
    assert score.main([*test, "--report", str(tmp_path / "t.json"), "--frozen"]) == 0
    final = json.loads((tmp_path / "t.json").read_text())
    assert final["gate_conditions_all_met"] is False  # synthetic data can never pass
    assert final["intervals"]["seed"] == score.SEED and final["intervals"]["draws"] == 1000

    dataset.write_rows(tmp_path / "leak.csv", fake_rows("TEST", "D"))  # same IDs as DEV
    leak = ["test", str(tmp_path / "leak.csv"), "--lock", str(tmp_path / "lock.json")]
    leak += ["--data-kind", "synthetic", "--frozen", "--report", str(tmp_path / "l.json")]
    assert score.main(leak) == 2 and not (tmp_path / "l.json").exists()

    lock = json.loads((tmp_path / "lock.json").read_text())
    lock["script_sha256"] = "0" * 64
    (tmp_path / "lock2.json").write_text(json.dumps(lock))
    changed = ["test", str(tmp_path / "test.csv"), "--lock", str(tmp_path / "lock2.json")]
    changed += ["--data-kind", "synthetic", "--frozen", "--report", str(tmp_path / "c.json")]
    assert score.main(changed) == 2


def test_agreement_counts_pairs_and_needs_first_labels(tmp_path) -> None:
    def write(path: Path, items: list[tuple[str, str, int]]) -> None:
        with path.open("w", encoding="utf-8", newline="") as handle:
            w = csv.writer(handle)
            w.writerow(["response_id", "concept_id", "label"])
            w.writerows(items)

    write(tmp_path / "a.csv", [("r1", "c1", 2), ("r1", "c2", 0), ("r2", "c1", 1), ("r2", "c2", 2)])
    write(tmp_path / "b.csv", [("r1", "c1", 2), ("r1", "c2", 1), ("r2", "c1", 1)])
    out = labels.agreement(tmp_path / "a.csv", tmp_path / "b.csv")
    assert out["pairs"] == 3 and out["exact_agreement"] == pytest.approx(2 / 3)
    write(tmp_path / "c.csv", [("r9", "c1", 2)])
    with pytest.raises(DatasetError, match="needs a first label"):
        labels.agreement(tmp_path / "a.csv", tmp_path / "c.csv")
