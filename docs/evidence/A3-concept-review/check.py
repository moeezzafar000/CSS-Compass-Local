"""End-to-end check of D40 on a throwaway demo database with the real content batches.

Synthetic answer, written for this check (not a student's). Run in backend/ with
MONGODB_URI=.../css_compass_m05links_demo after demo_reset + load_content.
"""
import json
import sys

from fastapi.testclient import TestClient

from app.main import app
from app.worker.__main__ import main as worker_main
from scripts.seed import DEMO_PASSWORD
from scripts.seed_build import stable_id

ANSWER = (
    "The Lahore Resolution demanded that the Muslim-majority areas in the north-west and east "
    "be grouped into independent states. It was moved at the Muslim League session at Lahore "
    "in March 1940."
)
c = TestClient(app, headers={"Origin": "http://localhost:5173"})
r = c.post("/api/v1/auth/login", json={"email": "student1@example.test", "password": DEMO_PASSWORD})
assert r.status_code == 200, r.text
csrf = {"X-CSRF-Token": r.json()["csrf_token"]}
q = str(stable_id("question", "PA-DESC-1"))
subject = str(stable_id("subject", "PA"))
r = c.post("/api/v1/attempts", headers=csrf, json={"mode": "TOPIC", "subject_id": subject,
           "topic_ids": [str(stable_id("topic", "PA-01"))], "question_ids": [q]})
assert r.status_code == 201, r.text
attempt = r.json()["id"]
r = c.put(f"/api/v1/attempts/{attempt}/responses/{q}", headers=csrf, json={"answer_text": ANSWER, "expected_revision": r.json()["revision"]})
assert r.status_code == 200, r.text
r = c.post(f"/api/v1/attempts/{attempt}/submit", headers=csrf)
assert r.status_code == 202, r.text
worker_main(["--once"])
res = c.get(f"/api/v1/attempts/{attempt}/results").json()
item = res["items"][0]
print("results:", res["status"], item["item_status"])
for concept in item["concepts"]:
    print("  ", concept["id"], concept["status"], [l["title"] for l in concept.get("resource_links", [])])
rec = c.get("/api/v1/me/recommendations").json()
print("study next: cold_start", rec["cold_start"], "topic items", len(rec["items"]), "record", rec["snapshot_id"])
for review in rec["concept_reviews"]:
    print("  review", review["concept_id"], review["concept_description"], "->", [x["title"] for x in review["resources"]])
record = c.get(f"/api/v1/me/recommendations/records/{rec['snapshot_id']}").json()
print("record schema", record["schema_version"], "reviews", len(record["concept_reviews"]))
json.dump({"results": res, "recommendations": rec}, open(sys.argv[1], "w"), indent=2, default=str)
