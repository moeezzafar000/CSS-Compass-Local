"""Build the M08 refusal-limit query sets. Every query and label below was written by an AI
(Claude) on 2026-12-28 from the 51 approved demo notes, before any search was run. No person
has reviewed them. Families are split into tuning (DEV) and final test (TEST) by a fixed hash,
so the split does not depend on how any query scores."""
import csv, hashlib, json, re
from pathlib import Path

HERE = Path(__file__).parent
S = {"PA": "PA", "CA": "CA", "ESS": "ENG-ESSAY", "PC": "ENG-PC", "GSA": "GSA", "ISL": "ISL"}

ANSWERABLE = {  # note key -> two phrasings of one information need; extra relevant keys
    "PA-01-NOTE-1": ["What did the Lahore Resolution of 1940 demand?", "Which areas did the 1940 Muslim League resolution want grouped into independent states, and did it use the word Pakistan?"],
    "PA-01-NOTE-2": ["How did Muslim League demands change from separate electorates in 1906 to 1940?", "What were Jinnah's Fourteen Points of 1929 asking for?"],
    "PA-01-NOTE-3": ["How did the Muslim League go from 104 seats in 1937 to winning all Muslim seats in 1945?", "Why did support for the League grow so much between 1937 and 1946?"],
    "PA-01-NOTE-4": ["What did the Cabinet Mission Plan of 1946 propose?", "Why did the grouping of provinces cause a dispute between Congress and the League?"],
    "PA-01-NOTE-5": ["What were the causes of the war of independence of 1857?", "Why did Sir Syed think the 1857 revolt happened?"],
    "PA-01-NOTE-6": ["What was the Aligarh Movement and what did it achieve?", "When did the Muhammadan Anglo-Oriental College become a university?"],
    "PA-01-NOTE-7": ["Why was the partition of Bengal in 1905 annulled and how did Muslims react?", "How did Muslims of East Bengal view the new province created in 1905?"],
    "PA-01-NOTE-8": ["What was the Khilafat Movement?", "Why did Khilafat leaders feel betrayed when Gandhi ended non-cooperation in 1922?"],
    "PA-01-NOTE-9": ["What were Muslim complaints against Congress rule from 1937 to 1939?", "Why did Jinnah call for a Day of Deliverance?"],
    "PA-02-NOTE-1": ["What is the two-nation theory?", "Who opposed the idea that Hindus and Muslims were separate nations?"],
    "PA-02-NOTE-2": ["What did Iqbal propose in his Allahabad address?", "Did Iqbal include Bengal in his 1930 plan for a Muslim state?"],
    "PA-02-NOTE-3": ["What did Jinnah say in his 11 August 1947 speech to the Constituent Assembly?", "Did Jinnah want Pakistan to be a secular state or a theocracy?"],
    "PA-02-NOTE-4": ["What is the Objectives Resolution of 1949?", "What changed when the Objectives Resolution became Article 2A?"],
    "PA-02-NOTE-5": ["What was Shah Waliullah's contribution to Muslim revival?", "Why did Shah Waliullah write to Ahmad Shah Abdali?"],
    "PA-02-NOTE-6": ["What did Jinnah say about the economic system of Pakistan?", "What did Jinnah's speeches from 1943 to 1948 say about democracy and minorities?|PA-02-NOTE-3"],
    "PA-03-NOTE-1": ["Where in the Constitution is the rule that the CCI must meet every ninety days?", "How should I read a constitutional amendment for an exam answer?"],
    "PA-03-NOTE-2": ["Which articles decide whether Parliament or a province can make a law?", "What does Article 144 allow provincial assemblies to do?"],
    "PA-03-NOTE-3": ["Who are the members of the Council of Common Interests?", "What can a province do if it disagrees with a decision of the CCI?"],
    "PA-03-NOTE-4": ["What share of revenue did the provinces get under the Seventh NFC Award?", "What is the difference between vertical and horizontal distribution in the NFC?"],
    "PA-04-NOTE-1": ["What evidence would show that Gwadar airport increased regional trade?", "When did the new Gwadar airport start operating?"],
    "PA-05-NOTE-1": ["How do I calculate a sector's contribution to GDP growth?", "Why can GDP grow while many crop farmers lose output?"],
    "PA-05-NOTE-2": ["What is the difference between the primary balance and the overall fiscal deficit?", "How can Pakistan have a primary surplus and still run a budget deficit?"],
    "PA-05-NOTE-3": ["What is disinflation and why do families still struggle when inflation falls?", "How does the consumer price index measure the cost of living?"],
    "PA-05-NOTE-4": ["What is the difference between debt stock and debt servicing?", "Why does a short maturity profile make public debt riskier?"],
    "PA-06-NOTE-1": ["Did crop output fall in FY2024-25 because of less area or lower yield?", "How is crop production related to cultivated area and yield per hectare?"],
    "PA-06-NOTE-2": ["How do electricity tariffs affect industrial competitiveness?", "Why would cheaper power not be enough to make factories competitive?"],
    "PA-06-NOTE-3": ["Why can floods and irrigation shortages happen in the same year?", "How does the timing of river flows affect water for farming in Pakistan?"],
    "CA-01-NOTE-1": ["How is the unemployment rate different from the participation rate?", "What unemployment rate did the Labour Force Survey 2024-25 report?"],
    "CA-01-NOTE-2": ["How many children are out of school in Pakistan?", "What should be measured to judge a programme that brings children back to school?"],
    "CA-01-NOTE-3": ["How many families received cash transfers after the 2022 floods?", "Why might a poverty registry miss some households after a disaster?"],
    "CA-02-NOTE-1": ["How should I read a joint statement between Pakistan and China critically?", "What did the 2025 statement say about financing the Karakoram Highway realignment?"],
    "CA-02-NOTE-2": ["Has CPEC been extended to Afghanistan?", "What did China, Afghanistan and Pakistan agree at their trilateral dialogue in 2023?"],
    "CA-03-NOTE-1": ["What are the purposes of the United Nations under Article 1 of the Charter?", "How can the UN help in a river dispute between two countries?"],
    "CA-03-NOTE-2": ["What does sovereign equality mean in the UN Charter?", "What peaceful ways can states use to settle a maritime boundary dispute?"],
    "CA-04-NOTE-1": ["How can a country have a trade deficit and a current account surplus?", "What role did remittances play in Pakistan's current account in FY2024-25?"],
    "CA-04-NOTE-2": ["How does rupee depreciation affect the cost of imports?", "Why does import spending in rupees rise right after a devaluation?"],
    "CA-05-NOTE-1": ["What are the temperature goals of the Paris Agreement?", "What is the difference between climate mitigation and adaptation?|CA-05-NOTE-3"],
    "CA-05-NOTE-2": ["What is a nationally determined contribution?", "How can two countries' climate pledges be compared fairly?"],
    "CA-05-NOTE-3": ["How much climate investment does Pakistan need according to the World Bank?", "Is the 348 billion dollar figure Pakistan's adaptation financing gap?"],
    "ESS-01-NOTE-1": ["How should I answer counterarguments in an essay?", "What should I do with the strongest objection to my argument?"],
    "ESS-03-NOTE-1": ["How do I turn a broad essay topic into a thesis statement?", "What makes a thesis defensible?"],
    "ESS-04-NOTE-1": ["How do I use evidence in a body paragraph?", "How should a paragraph explain survey figures without overclaiming the cause?"],
    "PC-01-NOTE-1": ["How do I write a precis without changing the author's argument?", "What should I remove when summarizing a passage?"],
    "PC-02-NOTE-1": ["What is the difference between a stated fact and an inference in comprehension?", "How do I answer an inference question about a passage?"],
    "PC-03-NOTE-1": ["How do I find the subject to choose the right verb form?", "Is it 'each of the proposals need' or 'each of the proposals needs'?"],
    "GSA-01-NOTE-1": ["Why do the northern and southern hemispheres have opposite seasons?", "Is summer caused by Earth being closer to the Sun?"],
    "GSA-03-NOTE-1": ["How does paving increase rainfall runoff?", "How do I calculate the volume of rain collected from a roof?"],
    "GSA-04-NOTE-1": ["How do I calculate percentage change?", "What is the difference between percentage points and percent change?"],
    "ISL-01-NOTE-1": ["What does Surah An-Nisa 4:58 say about trust and justice?", "How does the Quranic command to return trusts apply to a committee handling funds?"],
    "ISL-02-NOTE-1": ["What happened at Hudaybiyyah when the companions hesitated to sacrifice?", "What advice did Umm Salama give the Prophet?"],
    "ISL-04-NOTE-1": ["What does Surah Al-Baqarah 2:282 say about recording debts?", "Why should a loan with a future repayment date be written down?"],
}

UNSUPPORTED = [  # (topic, kind, two phrasings): the topic's notes do not answer these
    ("PA-01", "near", ["What was decided at the Simla Conference of 1945?", "Why did the Simla talks under Lord Wavell fail?"]),
    ("PA-01", "near", ["What was the role of the Radcliffe Award in drawing the Punjab boundary?", "How did Radcliffe decide the border between India and Pakistan?"]),
    ("PA-01", "off", ["Who won the Cricket World Cup in 1992?", "Which team did Pakistan beat in the 1992 World Cup final?"]),
    ("PA-02", "near", ["What were the main features of the 1956 Constitution?", "Why was the 1956 constitution abrogated?"]),
    ("PA-02", "near", ["What was Allama Mashriqi's Khaksar movement?", "What did the Khaksar Tehreek want?"]),
    ("PA-03", "near", ["What fundamental rights does Article 25 guarantee?", "Does the Constitution say all citizens are equal before law?"]),
    ("PA-03", "near", ["How is the Chief Justice of Pakistan appointed?", "What is the role of the Judicial Commission in appointing judges?"]),
    ("PA-04", "near", ["What were the main points of the Simla Agreement of 1972 between Pakistan and India?", "What did the Simla Agreement say about Kashmir?"]),
    ("PA-05", "near", ["What is the State Bank's current policy rate?", "Why does the State Bank raise interest rates to fight inflation?"]),
    ("PA-05", "near", ["How does the IMF Extended Fund Facility work for Pakistan?", "What conditions did the IMF attach to its loan programme?"]),
    ("PA-06", "near", ["What are the causes of circular debt in Pakistan's power sector?", "How does circular debt build up between power companies?"]),
    ("CA-01", "near", ["What population did the 2023 census count?", "How many people live in Pakistan according to the latest census?"]),
    ("CA-01", "off", ["What is the capital of Australia?", "Is Sydney the capital city of Australia?"]),
    ("CA-02", "near", ["What was agreed in the latest Pakistan-United States strategic dialogue?", "How are Pakistan's relations with the United States changing?"]),
    ("CA-03", "near", ["How does the veto power in the UN Security Council work?", "Which countries have a veto in the Security Council?"]),
    ("CA-04", "near", ["What are Pakistan's main export items and markets?", "Which country buys the most Pakistani exports?"]),
    ("CA-05", "near", ["What was decided about the loss and damage fund at COP27?", "How does the loss and damage fund help countries like Pakistan?"]),
    ("CA-05", "off", ["What is the best laptop for students under 100,000 rupees?", "Which laptop should I buy for CSS preparation?"]),
    ("ESS-01", "near", ["How many words should a CSS essay be?", "How much time should I spend outlining the CSS essay?"]),
    ("ESS-03", "near", ["How do I write a strong conclusion for an essay?", "What should the last paragraph of an essay contain?"]),
    ("ESS-03", "off", ["Tell me a joke.", "Can you tell me something funny?"]),
    ("ESS-04", "near", ["How do I use transition words between paragraphs?", "Which linking words connect two paragraphs smoothly?"]),
    ("PC-01", "near", ["How do I change a sentence from active to passive voice?", "Change into passive voice: the committee approved the plan."]),
    ("PC-02", "near", ["What does the idiom 'to bury the hatchet' mean?", "How do I prepare idioms and phrasal verbs for the English paper?"]),
    ("PC-03", "near", ["When should I use 'who' and when 'whom'?", "Is it correct to say 'whom should I ask' or 'who should I ask'?"]),
    ("GSA-01", "near", ["What causes a solar eclipse?", "Why does a lunar eclipse not happen every month?"]),
    ("GSA-01", "off", ["Who wrote the novel Pride and Prejudice?", "Which author wrote Pride and Prejudice?"]),
    ("GSA-03", "near", ["How do earthquakes happen at plate boundaries?", "What causes earthquakes in northern Pakistan?"]),
    ("GSA-04", "near", ["How do I calculate compound interest?", "What is the formula for simple interest?"]),
    ("ISL-01", "near", ["What are the five pillars of Islam?", "What is the significance of zakat as a pillar of Islam?"]),
    ("ISL-02", "near", ["What happened at the Battle of Badr?", "Why is the Battle of Badr important in Islamic history?"]),
    ("ISL-04", "near", ["What is the Islamic ruling on riba?", "Why does Islam prohibit interest on loans?"]),
    ("ISL-04", "off", ["How do I reset my password on this website?", "I forgot my login password, how can I change it?"]),
]


def subject(topic: str) -> str:
    return S[topic.split("-")[0]]


def split_of(family: str) -> str:
    return family  # placeholder, replaced below


def main() -> None:
    families = []  # (family_id, topic, answerable, [(text, relevant)])
    for key, texts in ANSWERABLE.items():
        topic = key.rsplit("-NOTE", 1)[0]
        rows = []
        for t in texts:
            text, _, extra = t.partition("|")
            rel = ["RES-" + key] + (["RES-" + e for e in extra.split(";")] if extra else [])
            rows.append((text, rel))
        families.append(("A-" + key, topic, True, rows))
    for i, (topic, kind, texts) in enumerate(UNSUPPORTED, 1):
        families.append((f"U-{topic}-{i:02d}-{kind}", topic, False, [(t, []) for t in texts]))
    split = {}
    for answerable in (True, False):  # alternate families ordered by a fixed hash
        group = sorted((f for f in families if f[2] is answerable),
                       key=lambda f: hashlib.sha256(("m08-refusal-2026-12-28:" + f[0]).encode()).hexdigest())
        for j, f in enumerate(group):
            split[f[0]] = "DEV" if j % 2 == 0 else "TEST"
    cols = ["query_id", "family_id", "split", "subject", "topic", "query", "relevant_resource_keys", "answerable"]
    out = {"DEV": [], "TEST": []}
    for fam, topic, answerable, rows in families:
        for k, (text, rel) in enumerate(rows, 1):
            out[split[fam]].append({"query_id": f"{fam}-q{k}", "family_id": fam, "split": split[fam],
                "subject": subject(topic), "topic": topic, "query": text,
                "relevant_resource_keys": ";".join(rel), "answerable": str(int(answerable))})
    for name, s in (("tuning_queries.csv", "DEV"), ("heldout_queries.csv", "TEST")):
        with (HERE / name).open("w", encoding="utf-8", newline="") as h:
            w = csv.DictWriter(h, fieldnames=cols, lineterminator="\n"); w.writeheader(); w.writerows(out[s])
        a = sum(r["answerable"] == "1" for r in out[s]); print(name, len(out[s]), "answerable", a, "unsupported", len(out[s]) - a)


if __name__ == "__main__":
    main()
