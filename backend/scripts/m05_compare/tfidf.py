"""E1: the word unigram/bigram TF-IDF baseline, shaped as a `SentenceEncoder`.

Because it has the encoder interface, the application's own evaluator
(`semantic_evaluation.evaluate_answer`) runs it on exactly the same sentences, windows,
targets (description and aliases), input checks, caution rules and negation guard as MiniLM.
Only the vectors differ. `count_tokens` and `max_tokens` come from the MiniLM encoder, so the
windows are cut at the same places (SRS 4.9: 180 tokenizer tokens).

Preprocessing (logged in the export manifest): lowercase; "n't" becomes " not" so negation
stays a word; tokens are runs of letters and digits; unigrams and bigrams; no stopword
removal, no lemmas. Vectors are L2-normalised, so a dot product is the TF-IDF cosine.

Fit the vocabulary and IDF on development material only: the rubric targets (known inputs
for both splits) and development answers. `fit` refuses any held-out answer.

scikit-learn is an experiments-only dependency (`uv sync --group experiments`); the
application never imports this module.
"""

import hashlib
import json
import re
from collections.abc import Callable, Sequence

import numpy as np

PREPROCESSING = (
    "lowercase; n't -> not; token pattern (?u)\\b\\w+\\b; word 1-2 grams; "
    "no stopword removal; no lemmatisation; smooth idf; l2 norm"
)
_NOT = re.compile(r"n[’']t\b", re.IGNORECASE)


def preprocess(text: str) -> str:
    return _NOT.sub(" not", text.lower())


class TfidfEncoder:
    """A frozen TF-IDF vectoriser with the `SentenceEncoder` protocol."""

    def __init__(
        self,
        corpus: Sequence[str],
        count_tokens: Callable[[str], int],
        max_tokens: int,
    ) -> None:
        from sklearn.feature_extraction.text import TfidfVectorizer

        if not corpus:
            raise ValueError("the TF-IDF corpus is empty")
        self._vectorizer = TfidfVectorizer(
            preprocessor=preprocess,
            token_pattern=r"(?u)\b\w+\b",
            ngram_range=(1, 2),
            norm="l2",
            dtype=np.float64,
        ).fit(list(corpus))
        self._count = count_tokens
        self.max_tokens = max_tokens
        self.corpus_size = len(corpus)
        self.vocabulary_sha256 = self._fingerprint()
        self.model_id = f"tfidf-word-1-2:{self.vocabulary_sha256[:12]}"
        self.encoded = 0
        self.out_of_vocabulary = 0  # inputs with no known term: their cosine is 0

    def _fingerprint(self) -> str:
        vocabulary = sorted(self._vectorizer.vocabulary_.items())
        idf = [round(float(x), 10) for x in self._vectorizer.idf_]
        body = json.dumps({"vocabulary": vocabulary, "idf": idf, "pre": PREPROCESSING})
        return hashlib.sha256(body.encode()).hexdigest()

    @property
    def vocabulary_size(self) -> int:
        return len(self._vectorizer.vocabulary_)

    def count_tokens(self, text: str) -> int:
        return self._count(text)

    def encode(self, texts: list[str]) -> np.ndarray:
        matrix = self._vectorizer.transform(texts).toarray()
        self.encoded += len(texts)
        self.out_of_vocabulary += int((np.abs(matrix).sum(axis=1) == 0).sum())
        return matrix.astype(np.float32)
