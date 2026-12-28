"""Read-only diagnostics for the local demo, never a grading benchmark."""

from collections import Counter

from app.config import get_settings
from app.db import get_db
from app.services import assessment_rules, attempt_snapshots, retrieval
from scripts.pilot_setup import URI


def main() -> None:
    if get_settings().mongodb_uri != URI:
        raise SystemExit("Select the isolated pilot database first.")
    db = get_db()
    published = {"status": "PUBLISHED"}
    notes = list(db.resources.find({**published, "type": "NOTE"}))
    found = 0
    for note in notes:
        hits = retrieval.search(note["title"], topic_id=note["topic_ids"][0]).hits
        found += int(bool(hits and hits[0].resource_id == str(note["_id"])))
    print(f"Exact title first in topic: {found}/{len(notes)}")
    questions = list(
        db.question_versions.find({**published, "seed_set": "pilot", "type": "DESCRIPTIVE"})
    )
    print("Model answers reuse retrieval targets. This tests plumbing only.")
    statuses = Counter()
    for q in attempt_snapshots.build_snapshots(questions):
        item = assessment_rules.grade_item(q, {"answer_text": q["rubric"]["model_answer"]})
        if item["mark"] is not None or item["coverage_index"] is not None:
            raise RuntimeError("Unexpected numeric result")
        statuses[item["item_status"]] += 1
        print(q["rubric"]["title"], item["item_status"], [c["status"] for c in item["concepts"]])
    print("Feedback ready", statuses["FEEDBACK_READY"], "of", len(questions))
    if not notes or found != len(notes) or statuses["FEEDBACK_READY"] != 10:
        raise SystemExit("Check worker indexing, pilot content and local model.")


if __name__ == "__main__":
    main()
