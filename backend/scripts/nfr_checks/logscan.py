"""NFR-14: look for seeded private values in log text. Reports where, never the value itself."""

from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import quote, quote_plus

MIN_SECRET_CHARS = 8  # shorter values would match ordinary words


@dataclass(frozen=True)
class Finding:
    source: str  # which log
    label: str  # what kind of value, e.g. "password"
    line: int  # 1-based line number


def _forms(value: str) -> set[str]:
    """The value as written, and as it would look in a URL or a query string."""
    return {value, quote(value, safe=""), quote_plus(value)}


def scan(logs: Mapping[str, str], secrets: Mapping[str, str]) -> list[Finding]:
    """Every line of every log that holds any seeded value (or its URL-encoded form).

    `secrets` maps a value to its label. Values under MIN_SECRET_CHARS are refused, so a
    short value cannot pass by matching nothing useful.
    """
    for value in secrets:
        if len(value) < MIN_SECRET_CHARS:
            raise ValueError(f"a seeded value is shorter than {MIN_SECRET_CHARS} characters")
    findings: list[Finding] = []
    for source, text in logs.items():
        for number, line in enumerate(text.splitlines(), start=1):
            for value, label in secrets.items():
                if any(form in line for form in _forms(value)):
                    findings.append(Finding(source, label, number))
    return findings
