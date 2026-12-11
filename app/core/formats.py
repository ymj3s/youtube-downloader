"""화질 선택과 포맷 목록 정리.

yt-dlp에 넘길 format 문자열을 만들고, 영상 정보에서 받을 수 있는 화질 목록을 뽑는다.
"""

from __future__ import annotations

# 화면에 보여줄 화질 선택지. None은 "제한 없음(최고 화질)".
QUALITY_PRESETS: dict[str, int | None] = {
    "best": None,
    "2160p": 2160,
    "1440p": 1440,
    "1080p": 1080,
    "720p": 720,
    "480p": 480,
    "360p": 360,
}

AUDIO_FORMATS = ("mp3", "m4a")


def parse_quality(quality: str) -> int | None:
    """'1080p', '1080', 'best' 같은 입력을 최대 높이(px)로 바꾼다."""
    q = quality.strip().lower()
    if q in QUALITY_PRESETS:
        return QUALITY_PRESETS[q]
    digits = q.removesuffix("p")
    if digits.isdigit() and int(digits) > 0:
        return int(digits)
    raise ValueError(f"알 수 없는 화질입니다: {quality!r} (예: best, 1080p, 720p)")


def build_video_selector(max_height: int | None, has_ffmpeg: bool) -> str:
    """영상 다운로드용 yt-dlp format 문자열.

    ffmpeg이 있으면 영상/음성을 따로 받아 합친다(고화질 가능).
    호환성을 위해 mp4+m4a 조합을 먼저 시도하고, 없으면 아무 조합이나 받는다.
    ffmpeg이 없으면 영상과 음성이 이미 합쳐진 파일만 받을 수 있다(보통 720p 이하).
    """
    h = f"[height<={max_height}]" if max_height else ""
    if has_ffmpeg:
        return (
            f"bv*{h}[ext=mp4]+ba[ext=m4a]"
            f"/bv*{h}+ba"
            f"/b{h}"
            f"/b"
        )
    return f"b{h}[ext=mp4]/b{h}/b"


def build_audio_selector() -> str:
    """음원 추출용 format 문자열: 가장 좋은 음성, 없으면 합쳐진 파일."""
    return "ba[ext=m4a]/ba/b"


def available_heights(info: dict) -> list[int]:
    """영상 정보의 formats에서 받을 수 있는 화질(높이) 목록을 큰 순서로 돌려준다."""
    heights = {
        f["height"]
        for f in info.get("formats") or []
        if f.get("vcodec") not in (None, "none") and isinstance(f.get("height"), int)
    }
    return sorted(heights, reverse=True)
