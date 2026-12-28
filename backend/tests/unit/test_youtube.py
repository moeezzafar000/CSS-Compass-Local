import pytest

from app.services.youtube import video_id

ID = "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "url",
    [
        f"https://www.youtube.com/watch?v={ID}",
        f"https://YOUTUBE.com/watch?v={ID}&list=PL1&t=9",
        f"https://youtu.be/{ID}",
        f"https://www.youtube.com/live/{ID}",
        f"https://www.youtube-nocookie.com/embed/{ID}",
    ],
)
def test_extracts_the_id(url) -> None:
    assert video_id(url) == ID


@pytest.mark.parametrize(
    "url",
    [
        "",
        "not a url",
        f"http://youtu.be/{ID}",
        f"https://youtu.be/{ID}/extra",
        f"https://www.youtube.com/watch?v={ID}x",
        "https://www.youtube.com/watch",
        f"https://www.youtube.com/channel/{ID}",
        f"https://notyoutube.com/watch?v={ID}",
        f"https://www.youtube.com:bad/watch?v={ID}",
        f"javascript:alert('{ID}')",
    ],
)
def test_rejects_everything_else(url) -> None:
    assert video_id(url) is None
