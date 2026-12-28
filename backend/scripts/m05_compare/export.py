"""The paired export: score every answer with both methods through the application's own
evaluator, so both see the same windows, targets, preprocessing and caution rules.

    uv run python -m scripts.m05_compare.export --rubrics rubrics.json \\
        --dev-answers dev_answers.json --answers dev_answers.json --split DEV \\
        --out export_dev.csv --manifest export_dev.manifest.json

Answers files are JSON `{"answers": [{response_id, author_code, prompt_key, family_id, split,
subject, answer_text}, ...]}`; `prompt_key` is a rubric `key`. Run it where the answers are
kept (never in Git unless they are synthetic). The export has no answer text and no gold
labels: join the labels separately with `scripts.m05_compare.labels`.

TF-IDF is fitted on the rubric targets and the development answers only (`--dev-answers`,
which must hold DEV rows only). A TEST export refits the same vocabulary from the same files
and must match the development manifest's hash (`--expect-vocabulary`).

Scores come from the application at its stored precision (4 decimals, `ConceptResult`).
"""

import argparse
import dataclasses
import hashlib
import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.ai.encoder import MODEL_ID, SentenceEncoder
from app.services import semantic_evaluation as m05
from scripts.m05_compare.dataset import SPLITS, SUBJECTS, DatasetError, require, write_rows
from scripts.m05_compare.tfidf import PREPROCESSING, TfidfEncoder
from scripts.seed_build import concept_resource_ids

# Raw scores, not statuses, are exported: t_low 0 lets the negation guard report every
# negated evidence sentence; the scorer then applies it only at score >= its own low value.
EXPORT_CONFIG = dataclasses.replace(
    m05.DEFAULT_CONFIG, config_id="m05-export-raw", t_low=0.0, t_high=1.0
)
ABSTENTION_CODES = {"too_many_uncertain", "caution_rule", "prompt_not_validated"}
ANSWER_KEYS = ("response_id", "author_code", "prompt_key", "family_id", "split", "subject")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_rubrics(path: Path) -> dict[str, dict[str, Any]]:
    """Rubrics shaped like `data/fixtures/rubrics.json`, keyed by `key`."""
    body = json.loads(path.read_text(encoding="utf-8"))
    out = {}
    for rubric in body["rubrics"]:
        require(rubric["key"] not in out, f"rubric {rubric['key']} appears twice")
        out[rubric["key"]] = {
            **rubric,
            # A concept's note keys become ids, as in a stored rubric (D40).
            "concepts": [concept_resource_ids(c) for c in rubric.get("concepts") or []],
            "rubric_id": rubric["key"],
            "version": rubric.get("version", 1),
        }
    return out


def load_answers(path: Path) -> list[dict[str, str]]:
    body = json.loads(path.read_text(encoding="utf-8"))
    answers = body["answers"]
    seen: set[str] = set()
    for a in answers:
        for key in (*ANSWER_KEYS, "answer_text"):
            require(isinstance(a.get(key), str) and a[key] != "", f"{path.name}: {key} missing")
        require(a["split"] in SPLITS, f"{a['response_id']}: unknown split")
        require(a["subject"] in SUBJECTS, f"{a['response_id']}: subject must be PA or CA")
        require(a["response_id"] not in seen, f"{a['response_id']} appears twice")
        seen.add(a["response_id"])
    return answers


def targets(rubrics: dict[str, dict[str, Any]]) -> list[str]:
    """The texts the evaluator compares answers with: each description and alias."""
    return [
        t
        for r in rubrics.values()
        for c in r.get("concepts") or []
        for t in [c["description"], *c["aliases"]]
    ]


def fit_tfidf(
    rubrics: dict[str, dict[str, Any]],
    dev_answers: Sequence[dict[str, str]],
    minilm: SentenceEncoder,
) -> TfidfEncoder:
    require(
        all(a["split"] == "DEV" for a in dev_answers),
        "the TF-IDF fit corpus may hold DEV answers only",
    )
    corpus = targets(rubrics) + [a["answer_text"] for a in dev_answers]
    return TfidfEncoder(corpus, minilm.count_tokens, minilm.max_tokens)


def _evaluate(
    answer: dict[str, str], rubric: dict[str, Any], encoder: SentenceEncoder
) -> m05.SemanticEvaluation:
    return m05.evaluate_answer(
        answer["answer_text"], rubric, answer["subject"], encoder=encoder, config=EXPORT_CONFIG
    )


def _supported(result: m05.SemanticEvaluation) -> bool:
    return result.status in (m05.EvaluationStatus.EVALUATED, m05.EvaluationStatus.ABSTAINED)


def _notes(result: m05.SemanticEvaluation) -> set[str]:
    return {r.code for r in result.reasons if r.code not in ABSTENTION_CODES}


def export_rows(
    answers: Sequence[dict[str, str]],
    rubrics: dict[str, dict[str, Any]],
    minilm: SentenceEncoder,
    tfidf: SentenceEncoder,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for answer in answers:
        rubric = rubrics.get(answer["prompt_key"])
        require(rubric is not None, f"{answer['response_id']}: no rubric {answer['prompt_key']}")
        require(
            rubric.get("subject") == answer["subject"],
            f"{answer['response_id']}: subject differs from its rubric",
        )
        results = {
            "tfidf": _evaluate(answer, rubric, tfidf),
            "minilm": _evaluate(answer, rubric, minilm),
        }
        supported = {m: _supported(r) for m, r in results.items()}
        notes = {m: _notes(r) for m, r in results.items()}
        # Input checks do not depend on the vectors, so both methods must agree here.
        require(
            supported["tfidf"] == supported["minilm"], f"{answer['response_id']}: support differs"
        )
        require(notes["tfidf"] == notes["minilm"], f"{answer['response_id']}: input notes differ")
        concepts = rubric["concepts"]
        total = sum(float(c["weight"]) for c in concepts)
        by_id = {m: {c.concept_id: c for c in r.concepts} for m, r in results.items()}
        for concept in concepts:
            row: dict[str, object] = {k: answer[k] for k in ANSWER_KEYS}
            row.update(
                concept_id=concept["id"], weight=repr(float(concept["weight"]) / total), gold=""
            )
            row.update(supported=int(supported["minilm"]), input_note=int(bool(notes["minilm"])))
            for method in ("tfidf", "minilm"):
                found = by_id[method].get(concept["id"])
                scored = supported[method] and found is not None and found.similarity is not None
                rules = found.caution_rule_ids if scored else []
                evidence = found.evidence if scored else None
                row[method] = repr(found.similarity) if scored else ""
                row[f"{method}_caution"] = int(any(r != m05.NEGATION_RULE_ID for r in rules))
                row[f"{method}_negation"] = int(m05.NEGATION_RULE_ID in rules)
                row[f"{method}_start"] = evidence.focus_start if evidence else ""
                row[f"{method}_end"] = evidence.focus_end if evidence else ""
            rows.append(row)
    return rows


def _minilm_versions() -> dict[str, Any]:
    """Model revision and file hashes from the local cache (SRS 6.8 manifest)."""
    info: dict[str, Any] = {"model_id": MODEL_ID}
    try:
        import sentence_transformers
        import torch
        from huggingface_hub import snapshot_download

        info["sentence_transformers"] = sentence_transformers.__version__
        info["torch"] = torch.__version__
        folder = Path(snapshot_download(MODEL_ID, local_files_only=True))
        info["revision"] = folder.name
        info["files_sha256"] = {
            p.name: sha256(p)
            for p in sorted(folder.iterdir())
            if p.is_file() and p.suffix in {".safetensors", ".bin", ".json", ".txt"}
        }
    except Exception as exc:  # recorded, never hidden
        info["versions_error"] = f"{type(exc).__name__}: {exc}"
    return info


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip() or None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.m05_compare.export")
    parser.add_argument("--rubrics", type=Path, required=True)
    parser.add_argument(
        "--dev-answers", type=Path, required=True, help="TF-IDF fit corpus (DEV only)"
    )
    parser.add_argument("--answers", type=Path, required=True, help="the answers to score")
    parser.add_argument("--split", choices=SPLITS, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--expect-vocabulary", help="TEST: the DEV manifest's vocabulary_sha256")
    args = parser.parse_args(argv)
    try:
        for path in (args.out, args.manifest):
            require(not path.exists(), f"{path} exists; nothing is overwritten")
        rubrics = load_rubrics(args.rubrics)
        answers = load_answers(args.answers)
        require(
            all(a["split"] == args.split for a in answers), f"every answer must be {args.split}"
        )
        from app.ai.encoder import MiniLMEncoder  # E2 needs the real model: no stand-in

        minilm = MiniLMEncoder()
        tfidf = fit_tfidf(rubrics, load_answers(args.dev_answers), minilm)
        if args.split == "TEST":
            require(args.expect_vocabulary is not None, "TEST needs --expect-vocabulary from DEV")
        if args.expect_vocabulary:
            require(
                tfidf.vocabulary_sha256 == args.expect_vocabulary,
                "TF-IDF vocabulary differs from DEV",
            )
        rows = export_rows(answers, rubrics, minilm, tfidf)
    except DatasetError as exc:
        print(f"Not exported: {exc}", file=sys.stderr)
        return 2
    write_rows(args.out, rows)
    manifest = {
        "split": args.split,
        "answers": len(answers),
        "rows": len(rows),
        "commit": _git_commit(),
        "evaluator": {
            "config_id": m05.DEFAULT_CONFIG.config_id,
            "window_tokens": EXPORT_CONFIG.window_tokens,
            "overlap_tokens": EXPORT_CONFIG.overlap_tokens,
            "negation_guard": EXPORT_CONFIG.negation_guard,
            "units": "token-bounded windows plus single sentences (decision D6)",
        },
        "minilm": _minilm_versions(),
        "tfidf": {
            "preprocessing": PREPROCESSING,
            "vocabulary_sha256": tfidf.vocabulary_sha256,
            "vocabulary_size": tfidf.vocabulary_size,
            "fit_corpus_texts": tfidf.corpus_size,
            "inputs_encoded": tfidf.encoded,
            "inputs_out_of_vocabulary": tfidf.out_of_vocabulary,
        },
        "files_sha256": {
            "rubrics": sha256(args.rubrics),
            "dev_answers": sha256(args.dev_answers),
            "answers": sha256(args.answers),
        },
    }
    with args.manifest.open("x", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)
        handle.write("\n")
    print(f"{len(rows)} rows written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
