"""네트워크 없이 yt_dlp.YoutubeDL을 가짜로 바꿔서 다운로더 로직을 검사한다."""

import threading

import pytest

from app.core import downloader as dl_mod
from app.core import DownloadCancelled, Downloader, DownloaderError

URL = "https://www.youtube.com/watch?v=abc123"


class FakeYDL:
    """extract_info 호출 시 progress hook을 몇 번 부르고 결과를 돌려주는 가짜."""

    last_opts = None
    result = None

    def __init__(self, opts):
        FakeYDL.last_opts = opts
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download):
        if download:
            for hook in self.opts.get("progress_hooks", []):
                hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100, "filename": "x"})
                hook({"status": "downloading", "downloaded_bytes": 100, "total_bytes": 100, "filename": "x"})
        return FakeYDL.result


@pytest.fixture
def fake_ydl(monkeypatch):
    monkeypatch.setattr(dl_mod.yt_dlp, "YoutubeDL", FakeYDL)
    FakeYDL.result = None
    return FakeYDL


@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=abc",
    "https://youtu.be/abc",
    "https://m.youtube.com/watch?v=abc",
])
def test_validate_url_ok(url):
    assert dl_mod.validate_url(f"  {url} ") == url


@pytest.mark.parametrize("url", ["", "abc", "ftp://youtube.com/x", "https://evil.com/watch?v=abc", "https://youtube.com.evil.com/"])
def test_validate_url_rejects(url):
    with pytest.raises(DownloaderError):
        dl_mod.validate_url(url)


def test_fetch_info(fake_ydl):
    fake_ydl.result = {
        "id": "abc123", "title": "제목", "uploader": "채널", "duration": 3725,
        "formats": [{"height": 720, "vcodec": "avc1"}, {"height": 1080, "vcodec": "avc1"}],
    }
    info = Downloader("out", ffmpeg_location="ffmpeg").fetch_info(URL)
    assert info.title == "제목"
    assert info.heights == [1080, 720]
    assert info.duration_text == "1:02:05"


def test_fetch_info_rejects_playlist(fake_ydl):
    fake_ydl.result = {"_type": "playlist", "id": "PL1"}
    with pytest.raises(DownloaderError, match="재생목록"):
        Downloader("out", ffmpeg_location="ffmpeg").fetch_info(URL)


def test_download_video_reports_progress_and_path(fake_ydl, tmp_path):
    fake_ydl.result = {"requested_downloads": [{"filepath": str(tmp_path / "a.mp4")}]}
    events = []
    path = Downloader(tmp_path, ffmpeg_location="ffmpeg").download(URL, max_height=720, progress_callback=events.append)

    assert path == tmp_path / "a.mp4"
    assert [e.status for e in events] == ["downloading", "downloading", "finished"]
    assert events[0].percent == 50
    assert fake_ydl.last_opts["merge_output_format"] == "mp4"
    assert "height<=720" in fake_ydl.last_opts["format"]


def test_download_audio_sets_postprocessor(fake_ydl, tmp_path):
    fake_ydl.result = {"requested_downloads": [{"filepath": str(tmp_path / "a.mp3")}]}
    Downloader(tmp_path, ffmpeg_location="ffmpeg").download(URL, audio_only=True)
    pp = fake_ydl.last_opts["postprocessors"][0]
    assert pp["key"] == "FFmpegExtractAudio" and pp["preferredcodec"] == "mp3"


def test_download_audio_without_ffmpeg_fails_early(fake_ydl, tmp_path):
    d = Downloader(tmp_path)
    d.ffmpeg_location = None
    with pytest.raises(DownloaderError, match="ffmpeg"):
        d.download(URL, audio_only=True)


def test_download_cancel(fake_ydl, tmp_path):
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(DownloadCancelled):
        Downloader(tmp_path, ffmpeg_location="ffmpeg").download(URL, cancel_event=cancel)


def test_download_cancel_removes_part_files(monkeypatch, tmp_path):
    part = tmp_path / "video.mp4.part"

    class CancelMidway(FakeYDL):
        def extract_info(self, url, download):
            part.write_bytes(b"partial")
            (tmp_path / "video.mp4.part.ytdl").write_bytes(b"x")
            for hook in self.opts["progress_hooks"]:
                hook({"status": "downloading", "downloaded_bytes": 1, "total_bytes": 10,
                      "filename": str(tmp_path / "video.mp4"), "tmpfilename": str(part)})
                cancel.set()
                hook({"status": "downloading", "downloaded_bytes": 2, "total_bytes": 10,
                      "filename": str(tmp_path / "video.mp4"), "tmpfilename": str(part)})

    monkeypatch.setattr(dl_mod.yt_dlp, "YoutubeDL", CancelMidway)
    cancel = threading.Event()
    with pytest.raises(DownloadCancelled):
        Downloader(tmp_path, ffmpeg_location="ffmpeg").download(URL, cancel_event=cancel)
    assert list(tmp_path.iterdir()) == []


def test_clean_error_messages():
    err = dl_mod.DownloadError("ERROR: [youtube] abc: Private video. Sign in if you've been granted access")
    assert "비공개" in dl_mod._clean_error(err)
