"""Give the four third-party past-paper sources distinct titles (D63).

The batch `2026-12-27-past-papers-third-party` was written with one identical title for all four
sources, so the admin source list cannot tell them apart. This rewrites only the `title` column
of the batch's `sources.csv`, naming the subject and year from each source key
(`SRC-TEAM-3P-PA-2021` -> "Pakistan Affairs 2021"). Nothing else changes, and running it twice
changes nothing. It edits a file, never a database; reload the batch afterwards (`demo.sh`).

    uv run python -m scripts.retitle_third_party_sources \
        storage/content-batches/2026-12-27-past-papers-third-party/sources.csv
"""

import csv
import io
import sys
from pathlib import Path

SUBJECTS = {"PA": "Pakistan Affairs", "CA": "Current Affairs"}
OLD_PREFIX = "Topic summaries made from a third-party copy"
NEW_TITLE = "Topic summaries, {subject} {year}, from a third-party copy, not confirmed by FPSC"


def retitle(text: str) -> str:
    """The CSV text with each old-style title replaced. Other columns and a BOM are kept."""
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    rows = list(csv.DictReader(io.StringIO(text.removeprefix("\ufeff"))))
    for row in rows:
        parts = row["key"].split("-")
        if row["title"].startswith(OLD_PREFIX) and len(parts) == 5 and parts[3] in SUBJECTS:
            row["title"] = NEW_TITLE.format(subject=SUBJECTS[parts[3]], year=parts[4])
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return bom + out.getvalue()


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    path = Path(argv[0])
    path.write_text(retitle(path.read_text(encoding="utf-8")), encoding="utf-8", newline="")
    print(f"Titles updated in {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
