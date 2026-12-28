class ModelUnavailableError(RuntimeError):
    """A model M05 needs (spaCy or the sentence encoder) is disabled or not installed.

    Callers report "feedback unavailable" (503 or a not-scored status), never a score.
    """
