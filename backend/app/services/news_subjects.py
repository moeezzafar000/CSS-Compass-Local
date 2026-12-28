"""M07: which CSS subjects a news category belongs to (FR-040, decision D46).

A fixed table, not a model. A subject link is worked out from an item's reviewed categories each
time it is read, so correcting a category corrects the links and nothing extra is stored. The
table names subjects by their syllabus code. It is a starting rule for the demo: a subject expert
should confirm it before any pilot.
"""

from app.schemas.news import Category

CATEGORY_SUBJECTS: dict[Category, tuple[str, ...]] = {
    Category.PAKISTAN: ("PA", "CA"),
    Category.INTERNATIONAL: ("CA",),
    Category.ECONOMY: ("CA",),
    Category.ENVIRONMENT: ("CA", "GSA"),
    Category.SCIENCE_TECH: ("GSA", "CA"),
    Category.GOVERNANCE: ("PA", "CA"),
}


def subject_codes(categories: list[str]) -> list[str]:
    """Subject codes for these categories, each once, in the table's order."""
    found: dict[str, None] = {}
    for name in categories:
        for code in CATEGORY_SUBJECTS.get(Category(name), ()):
            found[code] = None
    return list(found)


def categories_for(code: str) -> list[str]:
    """The categories whose items belong to the subject with this code."""
    return [c.value for c, codes in CATEGORY_SUBJECTS.items() if code in codes]
