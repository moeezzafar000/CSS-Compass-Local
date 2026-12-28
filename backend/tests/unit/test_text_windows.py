"""M05 preprocessing (FR-025, UT-05): offsets, negation kept, token-bounded windows."""

from app.ai.text_windows import analyse, build_windows


def words(text: str) -> int:
    return len(text.split())


def test_sentences_keep_original_offsets_and_text() -> None:
    text = "  The  Resolution was adopted in 1940.\n\nIt did not   ask for safeguards!  "
    answer = analyse(text)
    assert len(answer.sentences) == 2
    for sentence in answer.sentences:
        assert text[sentence.start : sentence.end] == sentence.text
    assert answer.sentences[1].encoder_text == "It did not ask for safeguards!"


def test_negation_numbers_and_punctuation_reach_the_encoder() -> None:
    plain, negated = analyse("Pakistan is a federation."), analyse("Pakistan is not a federation.")
    assert plain.sentences[0].encoder_text != negated.sentences[0].encoder_text
    assert "not" in negated.sentences[0].encoder_text
    assert "1973," in analyse("It was adopted in 1973, then amended.").sentences[0].encoder_text


def test_negation_tokens_are_found_but_not_only_is_emphasis() -> None:
    assert analyse("It did not demand a homeland.").sentences[0].negations
    assert analyse("There was no separate homeland.").sentences[0].negations
    assert analyse("It never won support.").sentences[0].negations
    assert not analyse("It was not only a demand but also a goal.").sentences[0].negations


def test_verbless_sentences_are_marked() -> None:
    answer = analyse("separate homeland independent states Lahore session")
    assert not any(s.has_verb for s in answer.sentences)
    assert analyse("The League demanded independent states.").sentences[0].has_verb


def test_short_answer_is_one_window() -> None:
    answer = analyse("One sentence here. Another sentence there.")
    [window] = build_windows(answer, words, max_tokens=180)
    assert window.sentence_ids == (0, 1)
    assert window.text == answer.text


def test_windows_stay_within_the_budget_and_overlap_by_one_sentence() -> None:
    text = " ".join(f"Sentence number {i} has exactly seven words." for i in range(10))
    answer = analyse(text)
    windows = build_windows(answer, words, max_tokens=21)  # three sentences fit
    assert all(w.token_count <= 21 for w in windows)
    assert [w.sentence_ids for w in windows][:3] == [(0, 1, 2), (2, 3, 4), (4, 5, 6)]
    # FR-025: text after the first model window is represented.
    assert windows[-1].end == answer.sentences[-1].end
    for window in windows:
        assert text[window.start : window.end] == window.text


def test_an_overlong_sentence_is_split_with_overlap() -> None:
    text = " ".join(f"w{i}" for i in range(50)) + "."
    answer = analyse(text)
    windows = build_windows(answer, words, max_tokens=20, overlap_tokens=5)
    assert len(windows) > 2
    assert all(w.token_count <= 20 for w in windows)
    assert windows[0].text.split()[-5:] == windows[1].text.split()[:5]
    assert windows[-1].end == len(text)
    for window in windows:
        assert text[window.start : window.end] == window.text
