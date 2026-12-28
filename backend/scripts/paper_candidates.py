"""Inventory first-page headers. Does not copy, publish or certify any papers."""

import hashlib
import json
import re
import sys
from pathlib import Path

from pypdf import PdfReader

LABELS = {
    "ESSAY": "ENG-ESSAY",
    "ENGLISH (PRECIS": "ENG-PC",
    "GENERAL SCIENCE": "GSA",
    "CURRENT AFFAIRS": "CA",
    "PAKISTAN AFFAIRS": "PA",
    "ISLAMIC STUDIES": "ISL",
}


def scan(root: Path) -> list[dict]:
    rows = {}
    for pdf in sorted(root.glob("*.pdf")):
        doc = PdfReader(pdf)
        first = " ".join(doc.pages[0].extract_text().upper().split())
        head = re.search(
            r"COMPETITIVE EXAMINATION\D{0,6}(20\d\d).{0,100}?FEDERAL GOVERNMENT (.{1,100})", first
        )
        if not head:
            continue
        code = next((code for label, code in LABELS.items() if label in head[2]), None)
        if not code:
            continue
        digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
        rows[digest] = dict(
            subject=code,
            year=int(head[1]),
            pages=len(doc.pages),
            sha256=digest,
            file=pdf.name,
            status="HEADER_ONLY",
        )
    return sorted(rows.values(), key=lambda r: (r["subject"], r["year"]))


if __name__ == "__main__":
    print(json.dumps(scan(Path(sys.argv[1])), indent=2))
