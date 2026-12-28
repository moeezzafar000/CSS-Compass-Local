"""Read-only local pilot gap report. No learner data or tokens are queried."""
import csv
import sys
from collections import Counter

from pymongo import MongoClient

from scripts.pilot_setup import URI


def main():
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["subject","scope","label","notes","books","articles","videos","papers","mapped questions","gap"])
    with MongoClient(URI, serverSelectionTimeoutMS=3000) as client:
        db = client.get_default_database()
        for sub in db.subjects.find().sort("code",1):
            sid = sub["_id"]
            rows = list(db.resources.find({"subject_id":sid,"status":"PUBLISHED"}))
            def report(kind, key, subset, mapped="", gap=""):
                counts = Counter(item["type"] for item in subset)
                writer.writerow([sub["code"],kind,key,*[counts[t] for t in
                    ("NOTE","BOOK","ARTICLE","VIDEO","PAPER")],mapped,gap])
            report("subject",sub["name"],rows)
            for topic in db.topics.find({"subject_id":sid}).sort("code",1):
                hits = [r for r in rows if topic["_id"] in r.get("topic_ids", [])]
                missing = []
                if sum(r["type"]=="NOTE" for r in hits)<2:
                    missing.append("under two notes")
                if not any(r["type"]=="VIDEO" for r in hits):
                    missing.append("no lecture")
                report("topic",topic["code"]+" "+topic["name"],hits,gap=", ".join(missing))
            for year in range(2016,2027):
                papers = [r for r in rows if r["type"]=="PAPER" and r["year"]==year]
                mapped = sum(len(r.get("paper_tags", [])) for r in papers)
                report("year",year,papers,mapped,"missing paper" if not papers else
                       "no mapping" if not mapped else "")
if __name__ == "__main__":
    main()
