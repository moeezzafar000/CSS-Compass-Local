"""Sort imported news: the trained classifier when it is on, else the keyword rules (D39).

An admin still reviews every item. The keyword score, matched words and dictionary version are
always stored (FR-038); the classifier only changes the suggested category and the reason an
item is held:

- the classifier is below its confidence limit: held, LOW_CONFIDENCE;
- it says NOT_RELEVANT: held, NOT_RELEVANT. Nothing is rejected without an admin.

Two more rules, only for a classifier that cannot answer PAKISTAN (the first one):

- the keyword rules suggest PAKISTAN: that stands;
- it says INTERNATIONAL about a text with a word from the PAKISTAN dictionary: held,
  LOW_CONFIDENCE, because in its training data Pakistan is always foreign news.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.ai.errors import ModelUnavailableError
from app.ai.news_classifier import NOT_RELEVANT, NewsClassifier, Prediction, get_classifier
from app.schemas.news import Category
from app.services import news_categories
from app.services.news_categories import Suggestion

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Sorted:
    suggestion: Suggestion
    prediction: Prediction | None = None  # None: the keyword rules decided alone
    classifier_version: str | None = None


def combine(
    text: str, prediction: Prediction, limit: float, knows_pakistan: bool = False
) -> Suggestion:
    rules = news_categories.score(text)
    if rules.category is Category.PAKISTAN and not knows_pakistan:
        return rules
    if prediction.confidence < limit:
        return replace(rules, category=None, flag="LOW_CONFIDENCE")
    if prediction.label == NOT_RELEVANT:
        return replace(rules, category=None, flag="NOT_RELEVANT")
    category = Category(prediction.label)
    foreign = category is Category.INTERNATIONAL and not knows_pakistan
    if foreign and news_categories.mentions(text, Category.PAKISTAN):
        return replace(rules, category=None, flag="LOW_CONFIDENCE")
    return replace(rules, category=category, flag=None)


def sort_with(classifier: NewsClassifier, texts: Sequence[str]) -> list[Sorted]:
    out = []
    for text, prediction in zip(texts, classifier.predict(texts), strict=True):
        if prediction is None:
            out.append(Sorted(news_categories.score(text)))
        else:
            combined = combine(text, prediction, classifier.limit, classifier.knows_pakistan)
            out.append(Sorted(combined, prediction, classifier.version))
    return out


def sort_items(texts: Sequence[str]) -> list[Sorted]:
    """Never fails because of the classifier: any problem with it means the keyword rules."""
    try:
        return sort_with(get_classifier(), texts)
    except ModelUnavailableError as error:
        logger.info("News sorted by the keyword rules: %s", error)
    except Exception:
        logger.exception("The news classifier failed; news sorted by the keyword rules")
    return [Sorted(news_categories.score(text)) for text in texts]
