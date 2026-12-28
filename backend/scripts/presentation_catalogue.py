"""Normalize legacy starter labels. Never touch submissions, grades or passwords."""
from app.config import get_settings
from app.db import get_db
from scripts.pilot_setup import URI


def normalize(db):
    replacements = (
        ("question_versions", "prompt", "[Pilot · unverified] ", ""),
        ("resources", "title", "Pilot · ", ""),
        ("resources", "body_markdown", "Local exercise · pending subject review",
         "Study guide · pending subject review"),
        ("rubric_versions", "title", "Pilot · ", ""),
        ("rubric_versions", "author_note", "AI-generated draft for local rehearsal. No expert approval.",
         "AI-assisted material awaiting subject review."),
    )
    for collection, field, prefix, replacement in replacements:
        table = db[collection]
        for row in table.find({"seed_set": "pilot"}, {field: 1}):
            value = row.get(field)
            if isinstance(value, str) and value.startswith(prefix):
                table.update_one({"_id": row["_id"], field: value},
                                 {"$set": {field: replacement + value[len(prefix):]}})
    db.sources.update_many(
        {"publisher": "CSS Compass local rehearsal", "title": "Pilot exercises • AI drafts awaiting subject review"},
        {"$set": {"publisher": "The Aspirant",
                  "title": "Guided exercises • AI-assisted material awaiting subject review",
                  "permission_basis": "Educational practice only"}})
    # Only this installation's team labels. Preserve external publishers and source IDs.
    for old, new in (("CSS Compass", "The Aspirant"), ("CSS Compass AI", "The Aspirant"),
                     ("CSS Compass AI team", "The Aspirant team")):
        db.sources.update_many({"source_kind": "TEAM_AUTHORED", "publisher": old},
                               {"$set": {"publisher": new}})
    for role in ("reviewer", "student"):
        db.users.update_one({"email_normalized": role + "@example.test", "name": "Demo " + role},
                            {"$set": {"name": role.title()}})


if __name__ == "__main__":
    if get_settings().mongodb_uri != URI:
        raise SystemExit("Unexpected catalogue database.")
    normalize(get_db())
