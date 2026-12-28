"""Reproducible synthetic challenges, independent of learner records. Never a grading accuracy study."""
import os
import statistics
import time
import json

os.environ.update(SEMANTIC_MODEL_ENABLED="true",HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",OMP_NUM_THREADS="2")

from app.services.semantic_evaluation import evaluate_answer
from app.ai.encoder import get_encoder
from app.ai.text_windows import get_nlp
from scripts.pilot_content import COACHING

QUESTION="Explain the significance of the Lahore Resolution for the Muslim League."
cases=[
 ("wrong year","The Muslim League adopted the Lahore Resolution in March 1957. The demand reflected concerns about permanent minority status and the limits of constitutional safeguards.","event_conflict"),
 ("right year","The Muslim League adopted the Lahore Resolution in March 1940. The demand reflected concerns about permanent minority status and the limits of constitutional safeguards.","clear"),
 ("comparison","Unlike the 1935 Act, the Lahore Resolution adopted in March 1940 sought self-government for regions with Muslim majorities.","clear"),
 ("negation","The Muslim League did not adopt the Lahore Resolution in March 1940.","uncertain"),
 ("wrong actor","The Indian National Congress adopted the Lahore Resolution in March 1940. Its impact on politics was immense.","actor_conflict"),
 ("wrong month","The Muslim League adopted the Lahore Resolution in December 1940.","event_conflict"),
 ("other event","The Muslim League adopted the Lahore Resolution in March 1940. India and Pakistan became independent in 1947.","clear"),
 ("keyword list","Lahore, March, minority, territorial, nationhood, Muslim League, safeguards.","guidance"),
 ("copied question",QUESTION,"guidance"),
 ("repetition","The Muslim League adopted the Lahore Resolution in March 1940. "*4,"guidance"),
 ("irrelevant","First mix the flour with eggs and cocoa. Bake the cake until the centre feels firm.","guidance"),
 ("paraphrase","At its March 1940 gathering in Lahore, the League backed autonomous political units in areas where Muslims formed a majority.","related"),
 ("alternative","One reading stresses bargaining leverage. By calling for autonomous units in Muslim-majority regions, the League strengthened its negotiating position without resolving the final constitutional form.","related"),
 ("disagreement","The Muslim League adopted the Lahore Resolution in 1940. Yet the Lahore Resolution was passed in 1957.","event_conflict"),
 ("mixed date trap","In March 1957 the Muslim League adopted the Lahore Resolution, which was discussed in relation to 1940.","event_conflict"),
 ("inaccurate name","Lord Mountbatten moved the Lahore Resolution in March 1940.","actor_conflict"),
]


def rubric(points):
    return {"question_type":"DESCRIPTIVE","concepts":[
        dict(id=f"c{i}",description=d,aliases=[a,b],weight=.25)
        for i,(d,a,b) in enumerate(points,1)]}


def assess(text,points,code,prompt):
    start=time.perf_counter()
    result=evaluate_answer(text,rubric(points),code,prompt=prompt)
    flags={flag for c in result.concepts for flag in c.caution_rule_ids}
    assert result.coverage_index is None
    return result,flags,round(1000*(time.perf_counter()-start),1)


if __name__=="__main__":
    get_nlp()
    get_encoder()
    report=[]
    for label,text,want in cases:
        result,flags,ms=assess(text,COACHING[0][-1],"PA",QUESTION)
        guidance=result.status.value=="UNSUPPORTED_INPUT"
        related=any(c.status.value in ("detected","uncertain") for c in result.concepts)
        checks={"clear":not flags.intersection({"actor_conflict","event_conflict"}) and related,
            "uncertain":any(c.status.value=="uncertain" for c in result.concepts),
            "guidance":guidance,"related":related}
        report.append(dict(case=label,expected=want,passed=checks.get(want,want in flags),
                     flags=sorted(flags),status=result.status.value,latency_ms=ms,
                     evidence=[{"status":c.status.value, "similarity":getattr(c,"similarity",None)} for c in result.concepts]))
    for code,_,_,title,points in COACHING:
        for label,text in [("unrelated","My recipe needs two eggs and sugar. Bake the cake until the centre is firm."),("word list","red, flour, Lahore, sugar, moon, law, rights")]:
            result,flags,ms=assess(text,points,code,title)
            report.append(dict(case=title+" / "+label,expected="guidance",passed=result.status.value=="UNSUPPORTED_INPUT",flags=sorted(flags),status=result.status.value,latency_ms=ms))
    print(json.dumps({"cases":report,"passed":sum(c["passed"] for c in report),"count":len(report),
          "median_ms":statistics.median(c["latency_ms"] for c in report)},indent=2))
