"""Paired local checks for source-specific warnings and their presentation. Synthetic only."""
import json
import statistics
from pathlib import Path

from scripts.defence_checks import COACHING, assess, get_encoder, get_nlp
from app.services.claim_checks import CHECKS, ADVICE
from app.services import assessment_semantic, results, learner_view

from scripts.pilot_pairs import PAIRS


def main():
    get_nlp()
    get_encoder()
    catalogue = json.loads((Path(__file__).parents[2]/"data/catalogue/base.json").read_text(encoding="utf8"))
    sources = {doc["title"]:doc.get("body_markdown") for doc in catalogue["resources"]}
    report = []
    for (index, wrong, right), (concept, title, anchor, _, flag) in zip(PAIRS, CHECKS, strict=True):
        assert anchor in sources[title], title
        code, _, _, exercise, points = COACHING[index]
        assert concept in [c[0] for c in points]
        for kind, text in [("conflict",wrong), ("control",right), ("mixed",right+" "+wrong)]:
            evaluation, flags, ms = assess(text, points, code, exercise)
            stored = assessment_semantic.to_item(
                dict(question_id="demo", type="DESCRIPTIVE", method="SEMANTIC_FEEDBACK", max_mark=20),
                evaluation)
            item = results._item(stored, None, {"answer_text":text})
            public = learner_view.coaching(item)
            notes = public["passages"]
            assert all(text[p["start"]:p["end"]] == p["quote"] for p in notes)
            assert item.mark is None and item.coverage_index is None
            assert flag not in str(public) and concept not in str(public)
            triggered = flag in flags
            ok = (not triggered and bool(notes)) if kind=="control" else (
                triggered and public["next_step"]==ADVICE[flag] and notes[0]["quote"]==wrong)
            report.append(dict(topic=exercise,case=kind,passed=ok,triggered=triggered,
                quoted=notes[0]["quote"] if notes else None,advice=public["next_step"],latency_ms=ms))
    print(json.dumps(dict(count=len(report), passed=sum(case["passed"] for case in report),
          median_ms=statistics.median(r["latency_ms"] for r in report), cases=report),indent=2))
    return all(case["passed"] for case in report)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
