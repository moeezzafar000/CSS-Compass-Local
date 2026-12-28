"""Mutating student and reviewer acceptance checks. ONLY on a disposable local install."""
import os
import secrets
import time
if os.environ.get("DISPOSABLE_COMPASS") != "I_CREATED_THIS_TEST_INSTALL" or os.getenv("ASPIRANT_ISOLATED") != "1":
    raise SystemExit("Explicit opt-in required. Do not use a learner database.")

import http.cookiejar
import json
import urllib.error
import urllib.request
from pathlib import Path

accounts = Path("../runtime/qa/storage/pilot-accounts.txt")
origin = "http://127.0.0.1:5196"


class Session:
    def __init__(self, line):
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )
        self.token = ""
        email, password = line.split()
        self.token = self.call("/auth/login", "POST", dict(email=email, password=password))[
            "csrf_token"
        ]

    def call(self, path, method="GET", data=None):
        req = urllib.request.Request(
            origin + "/api/v1" + path,
            data=json.dumps(data).encode() if data is not None else None,
            headers={
                "Origin": origin,
                "Content-Type": "application/json",
                "X-CSRF-Token": self.token,
            },
            method=method,
        )
        try:
            with self.opener.open(req, timeout=90) as r:
                return None if r.status == 204 else json.load(r)
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{path} returned {e.code}") from None


a,b=accounts.read_text().splitlines()
s,r=Session(a),Session(b)


def denied(call, codes=(403,404)):
    try:
        call()
    except RuntimeError as e:
        assert int(str(e).split()[-1]) in codes, e
        return
    raise AssertionError("Expected request to fail")


def private(data):
    hidden = {"model_hash","rule_id","threshold","similarity","retrieval","model_answer","rubric_version",
              "coverage_index","index_status","concept_id","concepts","rule_version","caution",
              "evaluation_status","versions","smoothed_score","s_rank","mean_coverage","inputs","rank",
              "template_version","template_id","accepted_answers","tolerance","reviewer_id","score"}
    if isinstance(data,dict):
        assert not hidden.intersection(data), hidden.intersection(data)
        for value in data.values():private(value)
    if isinstance(data,list):
        for value in data:private(value)


def finish(session,url):
    session.call(url+"/submit","POST")
    session.call(url+"/submit","POST")
    for _ in range(75):
        result=session.call(url+"/results")
        if result["items"]:
            private(result)
            return result
        time.sleep(1)
    raise AssertionError("Worker timeout")


def save(session,url,q,value):
    return session.call(url+"/responses/"+q["question_id"],"PUT",
        {"expected_revision":session.call(url)["revision"], "selected_option_id" if q["type"]=="MCQ" else "answer_text":value})


def learner():
    email="study"+secrets.token_hex(4)+"@example.test"
    password=secrets.token_urlsafe(16)+"A1"
    s.call("/auth/register","POST",dict(email=email,password=password,name="Disposable learner"))
    return Session(email+" "+password)


def reviews():
    original="The Muslim League adopted the Lahore Resolution in March 1957. The demand reflected concerns about permanent minority status and the limits of constitutional safeguards."
    p=next(x for x in s.call("/practice/inventory")["choices"] if x["title"].startswith("Nationhood"))
    q=p["question_id"]
    result=None
    for text in [original.replace("1957","1940"),original]:
        attempt=s.call("/attempts","POST",dict(subject_id=p["subject_id"],mode="QUESTION_BANK",question_ids=[q],timed=False))
        url="/attempts/"+attempt["id"]
        save(s,url,attempt["questions"][0],text)
        result=finish(s,url)
        row=result["items"][0]
        assert 0 <= row["mark"] <= row["max_mark"] and row["answer_text"]==text and row["resource_links"]
        print("Date check",text[56:64],row["next_step"],flush=True)
        assert ("Recheck" in row["next_step"]) == ("1957" in text)
    other=learner()
    endpoint = url + "/questions/" + q + "/preview"
    correction = {"draft": original.replace("1957", "1940")}
    denied(lambda:other.call(endpoint,"POST",correction))
    denied(lambda:r.call(endpoint,"POST",correction))
    for draft in (" ", original, "word " * 601):
        denied(lambda:s.call(endpoint, "POST", {"draft":draft}), (422,))
    before = s.call("/me/analytics")
    preview = s.call(endpoint, "POST", correction)
    private(preview)
    assert "did not recur" in preview["change"] and "Recheck" not in preview["next_step"], preview["change"]
    assert preview["resource_links"] and 0 <= preview["mark"] <= row["max_mark"]
    both = correction["draft"] + " Yet the Lahore Resolution was passed in 1957."
    conflict = s.call(endpoint, "POST", {"draft":both})
    private(conflict)
    assert "1957" in conflict["passages"][0]["quote"]
    assert all(both[x["start"]:x["end"]] == x["quote"] for x in conflict["passages"])
    assert s.call(url + "/results") == result
    after = s.call("/me/analytics")
    for key in ("answers", "attempts", "by_method", "by_topic", "over_time"):
        assert after[key] == before[key], key
    print("Revision preview, private fields, mixed-date highlight and immutable original passed")
    denied(lambda:other.call(url))
    denied(lambda:other.call(url+"/results"))
    for link in ["/admin/users","/admin/overview","/answer-reviews","/admin/rubrics","/admin/questions"]:
        denied(lambda:s.call(link))
    review=s.call(url+"/reviews/"+q,"POST")
    path="/answer-reviews/"+review["id"]
    for year in ["1957","1940"]:
        claimed=r.call(path+"/claim","POST",dict(revision=review["revision"]))
        denied(lambda:r.call(path+"/claim","POST",dict(revision=review["revision"])),(409,))
        body=dict(revision=claimed["revision"],criterion=claimed["criteria"][0],feedback="Compare the session date with your source.",next_step="Explain the demand for autonomy.")
        denied(lambda:r.call(path+"/release","POST",dict(**body,quote="This phrase is absent")),(422,))
        released=r.call(path+"/release","POST",dict(**body,quote="March "+year))
        if year=="1957":
            review=s.call(path+"/appeal","POST",dict(revision=released["revision"],reason="I revised the date.",revision_text=original.replace("1957","1940")))
    hist=s.call(url+"/reviews")
    private(hist)
    assert len([e for e in hist[0]["history"] if e["action"]=="Released"])==2
    assert not other.call(url+"/reviews")
    assert s.call(url+"/results")==result
    print("Owner, review, revision, appeal, role and conflict checks passed",flush=True)


def mocks():
    u=learner()
    for subject in u.call("/subjects")["items"]:
        sid=subject["id"]
        layout=u.call("/mock-papers/"+sid)["layout"]
        print("Preview",subject["code"],layout["total_marks"],layout["total_minutes"],[(i["question_count"],i["attempt"]) for i in layout["sections"]],flush=True)
        assert layout["full_size"] and layout["total_minutes"]==180 and layout["total_marks"]==100
        a=u.call("/attempts","POST",dict(subject_id=sid,mode="MOCK_PAPER",timed=True))
        url="/attempts/"+a["id"]
        assert a["deadline"]==u.call(url)["deadline"]
        questions={q["question_id"]:q for q in a["questions"]}
        sections=a["paper"]["sections"]
        if subject["code"]=="ENG-PC":
            written=[questions[x]["type"] for x in sections[1]["question_ids"]]
            assert written[:2]==["PRECIS","COMPREHENSION"] and len(written)==6 and written.count("PRECIS")==1
            print("Composition tasks",written,flush=True)
        if sections[0]["key"]=="PART_I":
            quiz=questions[sections[0]["question_ids"][0]]
            first=questions[sections[1]["question_ids"][0]]
            denied(lambda:save(u,url,first,"Too soon"),(409,422))
            save(u,url,quiz,quiz["options"][0]["id"])
            u.call(url+"/sections/PART_I/close","POST")
            locked=questions[sections[0]["question_ids"][1]]
            denied(lambda:save(u,url,locked,locked["options"][0]["id"]),(409,422))
            sections=sections[1:]
        for section in sections:
            for i,identifier in enumerate(section["question_ids"]):
                if i==section["attempt"]:
                    denied(lambda:save(u,url,questions[identifier],"One too many."),(409,422))
                    break
                save(u,url,questions[identifier],"This is a disposable written answer for a timed practice check.")
        result=finish(u,url)
        summary=u.call(url+"/paper-results")
        assert result["overall_mark"] == summary["total_mark"]
        if summary["subtotal"]["unmarked_questions"]:
            assert summary["total_mark"] is None
        elif summary["total_mark"] is not None:
            assert 0 <= summary["total_mark"] <= layout["total_marks"]
        print("Completed",subject["code"],summary["subtotal"],flush=True)


def assistant():
    topics=s.call("/topics")["items"]
    for mode,topic,question in [
      ("EXPLAIN","Freedom movement","What did the Lahore Resolution of 1940 demand?"),
      ("OUTLINE","Geography and resources","Discuss water insecurity, land use and agriculture in Pakistan."),
      ("IMPROVE","Freedom movement","Why was the Lahore Resolution significant?"),
      ("EXPLAIN","Freedom movement","How do I bake a chocolate cake?")]:
        tid=next(x["id"] for x in topics if x["name"]==topic)
        body={"mode":mode,"query":question,"topic_id":tid}
        if mode=="IMPROVE":body["draft_text"]="Muslims wanted a separate country. The resolution was important."
        start=time.perf_counter()
        result=s.call("/assistant/guidance","POST",body)
        private(result)
        print(mode, result["status"],round(time.perf_counter()-start,2), result.get("lead"), [c["title"] for c in result["citations"]],flush=True)
        if "cake" in question:assert result["status"]=="NO_CONTEXT" and not result["passages"]
        else:
            assert result["status"]=="OK" and result["passages"]
            if mode=="EXPLAIN":assert "majority" in result["lead"] and "independent" in result["lead"]
            if mode=="OUTLINE":assert result["outline"]["sections"]
            if mode=="IMPROVE":assert 1<=len(result["suggestions"])<=3
            for citation in result["citations"]:assert s.call("/materials/"+citation["resource_id"])["title"]==citation["title"]
    for query,draft in [("",None),("a"*1001,None),("question",""),("question","word "*601)]:
        denied(lambda:s.call("/assistant/guidance","POST",dict(topic_id=tid,query=query,mode="EXPLAIN" if draft is None else "IMPROVE",draft_text=draft)),(422,))


def evidence():
    """Regression examples for the supplied catalogue, not a measure of general accuracy."""
    account = learner()
    topics = {row["code"]: row["id"] for row in account.call("/topics")["items"]}
    cases = [
        ("PA-01", "What arrangement did the Muslim League seek at Lahore?", ["independent", "minorities"]),
        ("PA-01", "Who moved the Lahore Resolution?", ["Fazlul Huq"]),
        ("CA-01", "How is the unemployment rate calculated?", ["labour force"]),
        ("GSA-01", "Why are the seasons opposite in the northern and southern hemispheres?", ["tilt"]),
        ("PC-01", "How do I write a précis?", ["passage"]),
        ("CA-04", "What happens to import costs when the rupee depreciates?", ["invoice"]),
        ("PA-03", "Compare Articles 141 and 142.", ["territorial", "subject matter"]),
        ("CA-05", "What is the Paris Agreement temperature goal?", ["1.5", "2°C"]),
        ("PA-06", "Why is the timing of water supply important for farming?", ["timing", "irrigation"]),
        ("PA-03", "Compare Article 141 and Article 998.", []),
        ("PA-01", "How do I bake a cake?", []),
    ]
    first = None
    for code, query, terms in cases:
        response = account.call("/assistant/guidance", "POST", dict(topic_id=topics[code], query=query))
        private(response)
        if not terms:
            assert response["status"] == "NO_CONTEXT" and not response["citations"]
            continue
        lead = {"text": response["lead"], "citation": response["lead_citation"]}
        points = [lead, *response["support"]]
        text = " ".join(point["text"] for point in points).casefold()
        assert all(term.casefold() in text for term in terms), (code, query)
        for point in points:
            material = account.call("/materials/" + point["citation"]["resource_id"])
            assert point["text"] in material["body_markdown"]
        first = first or lead["citation"]["resource_id"]
    for question, expected in (("Why was it significant?", "OK"), ("How do I bake a cake?", "NO_CONTEXT")):
        response = account.call("/assistant/guidance", "POST", dict(
            topic_id=topics["PA-01"], query=question, context_resource_id=first))
        assert response["status"] == expected
        assert all(c["resource_id"] == first for c in response["citations"])
    print("Catalogue evidence and follow-up checks passed", len(cases) + 2)


def lifecycle():
    source=r.call("/admin/materials?type=NOTE&status=PUBLISHED")["items"][0]
    payload={key:source[key] for key in ["subject_id","topic_ids","source_id","type"]}
    record=r.call("/admin/materials","POST",dict(**payload,title="Temporary release check "+secrets.token_hex(3),body_markdown="Only for disposable tests."))
    rid=record["id"]
    url="/materials/"+rid
    denied(lambda:s.call(url))
    record=r.call("/admin"+url,"PATCH",dict(expected_revision=record["revision"],body_markdown="A revised temporary note."))
    for action in ["SUBMIT","APPROVE","WITHDRAW","RESTORE","SUBMIT","REJECT"]:
        record=r.call("/admin/content/resource/"+rid+"/review","POST",dict(decision=action,expected_revision=record["revision"],reason="Disposable lifecycle check."))
        if action=="APPROVE":assert s.call(url)["body_markdown"]=="A revised temporary note."
        else:denied(lambda:s.call(url))
    print("Draft, edit, review, publish, withdraw, restore and rejection passed")


if __name__=="__main__":
    import sys
    checks={"reviews":reviews,"mocks":mocks,"assistant":assistant,"lifecycle":lifecycle,"evidence":evidence}
    for name in sys.argv[1:] or checks:
        checks[name]()
    for endpoint in ["/me/analytics","/me/recommendations","/me/next-action","/me/recommendations/records"]:
        private(s.call(endpoint))
    print("Student privacy on analytics, suggestions and history passed")
