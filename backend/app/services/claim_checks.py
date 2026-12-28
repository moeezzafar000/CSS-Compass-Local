"""Narrow review prompts tied to the named pilot notes in data/catalogue/base.json.

These are possible conflicts, never assertions of correctness. Only the catalogue of
safe advice below may reach the learner. IDs, pattern matches and targets stay private.
"""
import re

ADVICE = {
        "example_only": "Connect this example to the question. Explain the consequence and check the factual detail against the reading.",
        "actor_conflict": "Verify who adopted the resolution at Lahore. Distinguish the person who moved it from the organisation that adopted it.",
        "event_conflict": "Recheck the Lahore session in March 1940. Explain why the demand went beyond minority safeguards.",
        "missing_context": "Link 1940 to the Lahore session. Explain the Muslim League decision.",
        "opposite_claim": "Was the legislature established or abolished? Name both chambers.",
        "direction": "Trace demand to earnings and reserves. Justify any opposite effect.",
        "mention_only": "Explain why this matters with a cause, an effect and an example.",
        "aligarh_date": "Recheck the Aligarh chronology. Distinguish the school in 1875, the college in 1877 and university status in 1920.",
        "labour_base": "Check the denominator. Compare the number of unemployed people with the labour force, then distinguish participation from unemployment.",
        "currency_cost": "Keep the dollar invoice fixed. Multiply it by rupees per dollar before and after the change. Separate that cost from the retail price.",
        "water_timing": "Compare the season when water arrives with the season when crops need it. Explain why an annual total can hide a shortage.",
        "corridor_status": "Distinguish support for extending the corridor from proof that it opened. Cite evidence of actual freight movements.",
        "article_scope": "Compare the territorial reach in Article 141 with the allocation of subjects in Article 142. Identify the power your example needs.",
        "builtin:negation": "Clarify what you are rejecting. State the alternative and support it with evidence from the reading.",
}

def lahore_checks(sentence: str) -> list[str]:
    """Narrow check against the linked 1940 note. Do not treat other events as dates of adoption."""
    flags = []
    for clause in re.split(r"[;.!?]|,\s*(?=(?:which|and|when|who|whose|as|then|yet|this|the)\b)|\b(?:whereas|although|while|unlike|before|after|but|compared with)\b", sentence.casefold()):
        event = re.search(r"\b(?:lahore (?:resolution|session|meeting)|(?:meet|met|gathered) (?:at|in) lahore|pakistan resolution|(?:session|meeting|resolution)[^,;]{0,40}in lahore)\b", clause)
        if not event:
            continue
        if re.search(r"\b(?:congress|nehru|gandhi|mountbatten|british parliament|indian national congress)\s+(?:had )?(?:adopted|passed|moved|proposed)\b|\bby (?:the )?(?:congress|nehru|gandhi|(?:lord )?mountbatten)\b", clause):
            flags.append("actor_conflict")
        if re.search(r"\b(?:never|did not|was not|wasn.t)\s+(?:adopt|pass|demand|call|held|move|meet|met)", clause):
            flags.append("event_conflict")
        relating = re.sub(r"\b(?:not|rather than|instead of)\s+(?:in )?(?:march )?(?:18|19|20)\d{2}\b", "", clause)
        years = list(re.finditer(r"\b(?:18|19|20)\d{2}\b", relating))
        if years and not any(y.group() == "1940" for y in years):
            if re.search(r"adopt|pass(?:ed|age)|propos|held|mov(?:ed|ing)|met\b|took place|dated|session|meeting|resolution (?:of|in)", relating):
                flags.append("event_conflict")
        if re.search(r"\b(?:january|february|april|may|june|july|august|september|october|november|december)\s+1940\b", relating):
            flags.append("event_conflict")
    return list(dict.fromkeys(flags))



# Concept, linked note, supporting fragment, trigger, advice key.
# The tests check that each fragment still exists in the named local source.
CHECKS = (
    ("Identify the educational approach", "Sir Syed Ahmad Khan and the Aligarh Movement",
     "1920:** the college became Aligarh Muslim University",
     r"\baligarh muslim university (?:was )?(?:founded|established|opened|created|set up) in (?!1920\b)(?:18|19|20)\d\d\b", "aligarh_date"),
    ("Propose a measurable test", "Employment, participation and population growth",
     "unemployed people by the labour force",
     r"\bunemployment rate (?:is |equals |measures |divides |is calculated by dividing )(?:the (?:number of )?)?unemployed(?: people| workers)? (?:divided by |as a (?:share|percentage) of |by |over )(?:the )?(?:total|entire|whole) population\b", "labour_base"),
    ("Identify external vulnerability", "Exchange rates and the rupee cost of imports",
     "an unchanged dollar invoice requires more local currency",
     r"\b(?:a )?(?:weaker rupee|rupee depreciation|depreciation of the rupee) (?:always )?(?:reduces|lowers|cuts) the rupee cost of (?:an? |the )?(?:fixed|unchanged) (?:us )?dollar invoice\b", "currency_cost"),
    ("Explain seasonal variability", "Water insecurity and land use in Pakistan",
     "A change in timing can affect irrigation",
     r"\b(?:adequate|sufficient) annual (?:water supply|rainfall|river flow|water availability) (?:always )?(?:guarantees|ensures) (?:enough |adequate |sufficient )?(?:water|irrigation)(?: water)? (?:in |for |throughout )?(?:every|all|each) seasons?\b", "water_timing"),
    ("Identify the connection", "Regional connectivity and Afghanistan in Pakistan–China diplomacy",
     "expressed support for extending CPEC to Afghanistan",
     r"\b(?:the )?(?:may 2023 (?:trilateral )?(?:dialogue|meeting|summit) (?:opened|completed|inaugurated) (?:the )?cpec (?:extension )?to afghanistan|cpec extension to afghanistan (?:was )?(?:completed|opened|inaugurated) in may 2023)\b", "corridor_status"),
    ("Identify the federal structure", "Who can legislate in Pakistan?",
     "Article 141 addresses territorial reach. Article 142 allocates subject matter.",
     r"\barticle (?:141 (?:allocates|divides|distributes) (?:the )?(?:legislative subjects|subject matter)|142 (?:only )?(?:defines|addresses|sets) (?:the )?territorial reach)\b", "article_scope"),
)


def supported_checks(sentence: str, *, concept: str | None = None, title: str | None = None):
    """Match affirmative assertions only. Exclude questions and common reports of errors."""
    for clause in re.split(r"[.;!\n]", sentence.casefold()):
        if "?" in clause or re.search(r"\b(?:incorrect|incorrectly|wrong|wrongly|mistake|not|never|false|myth|reject|deny|erroneously|whether)\b", clause):
            continue
        for label, source, anchor, pattern, key in CHECKS:
            if (concept == label or title == source) and re.search(pattern, " ".join(clause.split())):
                yield key, anchor


def conflicts(description: str, sentence: str) -> list[str]:
    target = description.casefold()
    reasons = [key for key, _ in supported_checks(sentence, concept=description)]
    if "1940" in target and "lahore" in target:
        reasons.extend(lahore_checks(sentence))
    sentences = [sentence]
    if "bicameral" in target and any(
        re.search(r"bicameral|two houses|senate", s, re.I)
        and re.search(r"\b(abolish\w*|eliminat\w*|remov\w*|never|not)\b", s, re.I)
        for s in sentences
    ):
        reasons.append("opposite_claim")
    if any(
        term in target
        for term in ("lower export demand", "pressure on remittances", "reserves pressure")
    ):
        for s in sentences:
            if re.search(r"export|textile|financing|reserve|remittance", s, re.I) and re.search(
                r"\b(boost\w*|increas\w*|rais\w*|improv\w*|strengthen\w*|rise|rose|grew)\b", s, re.I
            ):
                reasons.append("direction")
                break
    return reasons

# A relevant example alone does not establish the rubric concept. For a weak
# embedding match, request the missing link instead of counting a detection.
EXAMPLES = {
    "Identify external vulnerability": (r"\b(?:rupee|exchange rate|depreciation)\b", r"\b(?:invoice|imports?|dollar)\b"),
    "Identify the connection": (r"\bcpec\b", r"\b(?:afghanistan|extension|corridor)\b"),
    "Identify the federal structure": (r"\barticle 14[12]\b", r"\b(?:legislative|subject matter|territorial)\b"),
}


def topic_example(description: str, sentence: str) -> bool:
    markers = EXAMPLES.get(description)
    return bool(markers and all(re.search(term, sentence, re.I) for term in markers))
