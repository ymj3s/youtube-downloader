"""yt-dlp를 감싸는 다운로더.

화면(UI)과 독립적으로 동작한다. UI는 progress_callback으로 진행 상황을 받고,
cancel_event로 다운로드를 중단시킬 수 있다. 다운로드는 시간이 걸리므로
GUI에서는 별도 스레드에서 download()를 호출해야 한다.
"""

from __future__ import annotations

import shutil
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

import yt_dlp
from yt_dlp.utils import DownloadError

from .formats import (
    AUDIO_FORMATS,
    available_heights,
    build_audio_selector,
    build_video_selector,
)

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}


class DownloaderError(Exception):
    """사용자에게 보여줄 수 있는 다운로드 오류."""


class DownloadCancelled(DownloaderError):
    """사용자가 다운로드를 취소함."""


@dataclass
class VideoInfo:
    id: str
    title: str
    uploader: str | None
    duration: int | None  # 초
    thumbnail: str | None
    webpage_url: str
    heights: list[int] = field(default_factory=list)  # 받을 수 있는 화질, 큰 순서
    is_live: bool = False

    @property
    def duration_text(self) -> str:
        if not self.duration:
            return "-"
        m, s = divmod(int(self.duration), 60)
        h, m = divmod(m, 60)
        return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


@dataclass
class DownloadProgress:
    status: str  # "downloading" | "processing" | "finished"
    filename: str | None = None
    downloaded_bytes: int = 0
    total_bytes: int | None = None
    speed: float | None = None  # bytes/s
    eta: int | None = None  # 초

    @property
    def percent(self) -> float | None:
        if self.total_bytes:
            return min(100.0, self.downloaded_bytes * 100 / self.total_bytes)
        return None


ProgressCallback = Callable[[DownloadProgress], None]


def validate_url(url: str) -> str:
    url = url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or parsed.hostname not in YOUTUBE_HOSTS:
        raise DownloaderError("유튜브 주소가 아닙니다. https://www.youtube.com/watch?v=... 형태로 입력해 주세요.")
    return url


def find_ffmpeg() -> str | None:
    """exe에 같이 넣은 ffmpeg을 먼저 찾고, 없으면 PATH에서 찾는다."""
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        bundled = base / "ffmpeg" / "ffmpeg.exe"
        if bundled.is_file():
            return str(bundled)
    return shutil.which("ffmpeg")


class _SilentLogger:
    """yt-dlp 메시지를 버린다. 창 모드 exe에는 콘솔(stdout/stderr)이 없어 직접 출력하면 오류가 난다.
    오류는 DownloadError 예외로 따로 전달되므로 여기서 버려도 된다."""

    def debug(self, msg: str) -> None: ...
    def info(self, msg: str) -> None: ...
    def warning(self, msg: str) -> None: ...
    def error(self, msg: str) -> None: ...


class Downloader:
    def __init__(self, output_dir: str | Path, ffmpeg_location: str | None = None):
        self.output_dir = Path(output_dir)
        self.ffmpeg_location = ffmpeg_location or find_ffmpeg()

    @property
    def has_ffmpeg(self) -> bool:
        return bool(self.ffmpeg_location)

    def _base_opts(self) -> dict:
        opts = {
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "noplaylist": True,  # watch?v=...&list=... 에서도 해당 영상 하나만
            "windowsfilenames": True,
            "logger": _SilentLogger(),
        }
        if self.ffmpeg_location:
            opts["ffmpeg_location"] = self.ffmpeg_location
        return opts

    def fetch_info(self, url: str) -> VideoInfo:
        """다운로드 없이 영상 정보만 조회한다."""
        url = validate_url(url)
        try:
            with yt_dlp.YoutubeDL(self._base_opts()) as ydl:
                info = ydl.extract_info(url, download=False)
        except DownloadError as e:
            raise DownloaderError(_clean_error(e)) from e

        if info.get("_type") == "playlist":
            raise DownloaderError("재생목록 주소입니다. 지금은 영상 하나씩만 받을 수 있습니다.")

        return VideoInfo(
            id=info["id"],
            title=info.get("title") or info["id"],
            uploader=info.get("uploader"),
            duration=info.get("duration"),
            thumbnail=info.get("thumbnail"),
            webpage_url=info.get("webpage_url") or url,
            heights=available_heights(info),
            is_live=bool(info.get("is_live")),
        )

    def download(
        self,
        url: str,
        max_height: int | None = None,
        audio_only: bool = False,
        audio_format: str = "mp3",
        progress_callback: ProgressCallback | None = None,
        cancel_event: threading.Event | None = None,
    ) -> Path:
        """영상(또는 음원)을 받아 저장하고 최종 파일 경로를 돌려준다."""
        url = validate_url(url)
        if audio_only and audio_format not in AUDIO_FORMATS:
            raise DownloaderError(f"지원하지 않는 음원 형식입니다: {audio_format}")
        if audio_only and not self.has_ffmpeg:
            raise DownloaderError("음원 변환에는 ffmpeg이 필요합니다. ffmpeg을 설치해 주세요.")

        self.output_dir.mkdir(parents=True, exist_ok=True)
        opts = self._base_opts()
        opts["outtmpl"] = str(self.output_dir / "%(title)s [%(id)s].%(ext)s")

        if audio_only:
            opts["format"] = build_audio_selector()
            opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": audio_format,
                "preferredquality": "192",
            }]
        else:
            opts["format"] = build_video_selector(max_height, self.has_ffmpeg)
            if self.has_ffmpeg:
                opts["merge_output_format"] = "mp4"

        temp_files: set[str] = set()  # 취소 시 지울 임시(.part) 파일

        def on_progress(d: dict) -> None:
            if d.get("tmpfilename"):
                temp_files.add(d["tmpfilename"])
            if cancel_event is not None and cancel_event.is_set():
                raise DownloadCancelled("다운로드를 취소했습니다.")
            if progress_callback is None:
                return
            if d["status"] == "downloading":
                progress_callback(DownloadProgress(
                    status="downloading",
                    filename=d.get("filename"),
                    downloaded_bytes=d.get("downloaded_bytes") or 0,
                    total_bytes=d.get("total_bytes") or d.get("total_bytes_estimate"),
                    speed=d.get("speed"),
                    eta=d.get("eta"),
                ))

        def on_postprocess(d: dict) -> None:
            if progress_callback is not None and d["status"] == "started":
                progress_callback(DownloadProgress(status="processing", filename=d.get("info_dict", {}).get("filepath")))

        opts["progress_hooks"] = [on_progress]
        opts["postprocessor_hooks"] = [on_postprocess]

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
        except DownloadCancelled:
            _remove_temp_files(temp_files)
            raise
        except DownloadError as e:
            # progress hook에서 던진 취소 예외는 DownloadError로 감싸져 올라올 수 있다
            if isinstance(e.exc_info[1] if e.exc_info else None, DownloadCancelled):
                _remove_temp_files(temp_files)
                raise DownloadCancelled("다운로드를 취소했습니다.") from e
            raise DownloaderError(_clean_error(e)) from e

        path = _final_path(info)
        if progress_callback is not None:
            progress_callback(DownloadProgress(status="finished", filename=str(path)))
        return path


def _remove_temp_files(paths: set[str]) -> None:
    for p in paths:
        for candidate in (Path(p), Path(p + ".ytdl")):
            try:
                candidate.unlink(missing_ok=True)
            except OSError:
                pass


def _final_path(info: dict) -> Path:
    downloads = info.get("requested_downloads") or []
    if downloads and downloads[0].get("filepath"):
        return Path(downloads[0]["filepath"])
    if info.get("filepath"):
        return Path(info["filepath"])
    raise DownloaderError("다운로드는 끝났지만 저장된 파일 경로를 찾지 못했습니다.")


def _clean_error(e: DownloadError) -> str:
    msg = str(e).removeprefix("ERROR: ").strip()
    lower = msg.lower()
    if "private video" in lower:
        return "비공개 영상이라 받을 수 없습니다."
    if "sign in to confirm your age" in lower or "age-restricted" in lower:
        return "연령 제한 영상이라 로그인 없이는 받을 수 없습니다."
    if "video unavailable" in lower:
        return "영상을 찾을 수 없습니다. 삭제되었거나 지역 제한일 수 있습니다."
    if "unable to download webpage" in lower or "getaddrinfo" in lower:
        return "네트워크에 연결할 수 없습니다. 인터넷 연결을 확인해 주세요."
    return msg
