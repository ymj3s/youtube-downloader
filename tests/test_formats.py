import pytest

from app.core.formats import available_heights, build_video_selector, parse_quality


@pytest.mark.parametrize("text, expected", [
    ("best", None), ("BEST", None), ("1080p", 1080), ("720", 720), (" 480p ", 480),
])
def test_parse_quality(text, expected):
    assert parse_quality(text) == expected


@pytest.mark.parametrize("text", ["", "hd", "0p", "-720"])
def test_parse_quality_invalid(text):
    with pytest.raises(ValueError):
        parse_quality(text)


def test_video_selector_with_ffmpeg_limits_height():
    sel = build_video_selector(720, has_ffmpeg=True)
    assert sel.startswith("bv*[height<=720][ext=mp4]+ba[ext=m4a]")
    assert sel.endswith("/b")


def test_video_selector_without_ffmpeg_uses_merged_only():
    sel = build_video_selector(1080, has_ffmpeg=False)
    assert "+" not in sel
    assert "b[height<=1080]" in sel


def test_video_selector_best_has_no_height_filter():
    assert "height" not in build_video_selector(None, has_ffmpeg=True)


def test_available_heights_skips_audio_and_dedupes():
    info = {"formats": [
        {"height": 360, "vcodec": "avc1"},
        {"height": 1080, "vcodec": "vp9"},
        {"height": 1080, "vcodec": "avc1"},
        {"height": None, "vcodec": "none"},  # 음성 전용
        {"vcodec": "avc1"},  # 높이 정보 없음
    ]}
    assert available_heights(info) == [1080, 360]
