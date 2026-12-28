"""Paired synthetic diagnostics. No student data, held-out labels, or accuracy estimates."""
import csv
import sys

from scripts.defence_checks import COACHING, QUESTION, cases, evaluate_answer, get_encoder, rubric
from scripts.m05_compare.tfidf import TfidfEncoder
from app.services.semantic_evaluation import DEFAULT_CONFIG, concept_status


def main():
    model = get_encoder()
    # Fit only on rubric descriptions and aliases. No challenge answer enters the vocabulary.
    targets = [phrase for row in COACHING for concept in row[-1] for phrase in concept]
    lexical = TfidfEncoder(targets, model.count_tokens, model.max_tokens)
    body = rubric(COACHING[0][-1])
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["synthetic case", "concept position", "TF-IDF cosine", "MiniLM cosine",
                     "MiniLM threshold alone", "with cautions", "checks", "decision"])
    for label, answer, _ in cases:
        pair = [evaluate_answer(answer, body, "PA", encoder=encoder, prompt=QUESTION)
                for encoder in (lexical, model)]
        for idx, (base, guarded) in enumerate(zip(pair[0].concepts, pair[1].concepts, strict=True), 1):
            score = guarded.similarity
            raw = concept_status(score, False, DEFAULT_CONFIG).value if score is not None else ""
            writer.writerow([label, idx, base.similarity, score, raw, guarded.status.value,
                             " | ".join(guarded.caution_rule_ids), pair[1].status.value])


if __name__ == "__main__":
    main()
