"""Optional local, versioned practice supplements. Never published as reviewed bank items."""
import hashlib
import json
import os
from pathlib import Path

from bson import ObjectId

from app.db import get_db


def supplements(subject):
    if os.getenv("COMPASS_REHEARSAL") != "1":
        return []
    spec = json.loads((Path(__file__).resolve().parents[3] / "data/catalogue/rehearsal.json").read_text(encoding="utf8"))
    code = subject["code"]
    topics = {t["code"]: t["_id"] for t in get_db().topics.find({"subject_id": subject["_id"]})}
    rows = []

    def add(topic, prompt, kind, marks, options=None, key=None, order=0):
        identifier = f"rehearsal/{spec['version']}/{code}/{prompt}"
        oid = ObjectId(hashlib.sha256(identifier.encode()).digest()[:12])
        rows.append(dict(_id=oid, question_id=oid, subject_id=subject["_id"],
                         topic_ids=[topics[topic]], version=spec["version"], type=kind,
                         max_mark=marks, prompt=prompt, options=options, key=key or {},
                         practice_only=kind != "MCQ", rehearsal=True, task_order=order))

    for i, (topic, prompt) in enumerate(spec["written"].get(code, [])):
        kind = "ESSAY" if code == "ENG-ESSAY" else "COMPREHENSION" if topic == "PC-02" else "DESCRIPTIVE"
        marks = 100 if kind == "ESSAY" else 10 if code == "ENG-PC" and i > 0 else 20
        add(topic, prompt, kind, marks, order=i+1)
    if code == "ENG-PC":
        for i, record in enumerate(spec["vocabulary"]):
            word, correct, *others = record.split("|")
            position = (3*i+1) % 4
            others.insert(position,correct)
            options = [{"id": k, "text": v} for k,v in zip("ABCD",others,strict=True)]
            task = "closest" if i < 5 else "opposite"
            add("PC-04", f"Select the word or phrase {task} in meaning to {word}.", "MCQ", 1,
                options, {"option_id":"ABCD"[position],"explanation":f"{correct.capitalize()} is {task} in meaning to {word}."})
    return rows
