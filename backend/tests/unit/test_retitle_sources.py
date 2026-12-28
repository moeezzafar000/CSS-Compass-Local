"""D63: the four third-party sources get distinct, readable titles; nothing else changes."""

from scripts.retitle_third_party_sources import retitle

OLD = "Topic summaries made from a third-party copy, not confirmed by FPSC"
HEADER = "key,publisher,title,url,access_date,permission_basis,source_kind\n"


def _csv(*keys: str, title: str = OLD) -> str:
    rows = [
        f'{key},CSS Compass AI,"{title}",,2026-12-27,Own summaries; not official.,TEAM_AUTHORED\n'
        for key in keys
    ]
    return HEADER + "".join(rows)


def test_each_title_names_its_subject_and_year() -> None:
    text = retitle(_csv("SRC-TEAM-3P-PA-2021", "SRC-TEAM-3P-CA-2022"))
    assert "Topic summaries, Pakistan Affairs 2021, from a third-party copy" in text
    assert "Topic summaries, Current Affairs 2022, from a third-party copy" in text
    assert OLD not in text


def test_running_twice_changes_nothing_and_other_columns_stay() -> None:
    once = retitle(_csv("SRC-TEAM-3P-PA-2021"))
    assert retitle(once) == once
    assert "Own summaries; not official.,TEAM_AUTHORED" in once


def test_other_sources_and_a_bom_are_left_alone() -> None:
    text = "\ufeff" + _csv("SRC-PAPER-PA-2016", title="CSS Pakistan Affairs paper 2016")
    result = retitle(text)
    assert result.startswith("\ufeff")
    assert "CSS Pakistan Affairs paper 2016" in result and "Topic summaries," not in result
