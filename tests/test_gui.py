"""가짜 다운로더로 GUI 흐름(조회 → 다운로드 → 완료/취소/오류)을 검사한다."""

import threading
import time
from pathlib import Path

import pytest

ctk = pytest.importorskip("customtkinter")

from app.config import Settings
from app.core import DownloadCancelled, DownloaderError, DownloadProgress, VideoInfo
from app.ui import main_window as mw

URL = "https://www.youtube.com/watch?v=abc123"


class FakeDownloader:
    behavior = "ok"
    calls = []

    def __init__(self, output_dir):
        self.output_dir = Path(output_dir)

    def fetch_info(self, url):
        if FakeDownloader.behavior == "fetch_error":
            raise DownloaderError("비공개 영상이라 받을 수 없습니다.")
        return VideoInfo(id="abc123", title="테스트 영상", uploader="채널", duration=90,
                         thumbnail=None, webpage_url=url, heights=[1080, 720, 360])

    def download(self, url, max_height=None, audio_only=False, audio_format="mp3",
                 progress_callback=None, cancel_event=None):
        FakeDownloader.calls.append((max_height, audio_only, audio_format))
        for i in range(1, 6):
            if cancel_event is not None and cancel_event.is_set():
                raise DownloadCancelled("취소")
            progress_callback(DownloadProgress("downloading", "v.mp4", i * 20, 100, 1000.0, 1))
            time.sleep(0.05 if FakeDownloader.behavior != "slow" else 0.3)
        progress_callback(DownloadProgress("processing"))
        path = self.output_dir / "테스트 영상 [abc123].mp4"
        progress_callback(DownloadProgress("finished", str(path)))
        return path


def pump(win, until, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        win.update()
        if until():
            return
        time.sleep(0.02)
    raise AssertionError("시간 안에 원하는 상태가 되지 않았습니다")


@pytest.fixture(scope="module")
def _window(tmp_path_factory):
    # Windows에서 Tk 창을 테스트마다 새로 만들면 Tcl 초기화가 가끔 실패하므로 창 하나를 재사용한다
    original_save = mw.save_settings
    mw.save_settings = lambda *a, **k: None  # 실제 설정 파일은 건드리지 않음
    w = mw.MainWindow(settings=Settings(output_dir=str(tmp_path_factory.mktemp("dl"))), downloader_cls=FakeDownloader)
    w.update()
    yield w
    w.destroy()
    mw.save_settings = original_save


@pytest.fixture
def win(_window):
    FakeDownloader.behavior = "ok"
    FakeDownloader.calls = []
    pump(_window, lambda: not _window._busy)
    _window.url_entry.delete(0, "end")
    _window.mode_seg.set(mw.MODE_LABELS["video"])
    _window.quality_menu.set(mw.BEST_LABEL)
    _window.audio_menu.set("mp3")
    _window._update_mode_widgets()
    _window.update()
    return _window


def test_fetch_fills_info_and_quality(win):
    win.url_entry.insert(0, URL)
    win._on_fetch()
    pump(win, lambda: not win._busy)
    assert win.title_label.cget("text") == "테스트 영상"
    assert "1:30" in win.meta_label.cget("text")
    assert win.quality_menu.cget("values") == ["최고 화질", "1080p", "720p", "360p"]


def test_fetch_error_shows_message(win):
    FakeDownloader.behavior = "fetch_error"
    win.url_entry.insert(0, URL)
    win._on_fetch()
    pump(win, lambda: not win._busy)
    assert "비공개" in win.status_label.cget("text")


def test_empty_url(win):
    win._on_download()
    assert not win._busy
    assert "주소" in win.status_label.cget("text")


def test_download_video_720(win):
    win.url_entry.insert(0, URL)
    win.quality_menu.set("720p")
    win._on_download()
    assert win.cancel_btn.cget("state") == "normal"
    pump(win, lambda: not win._busy)
    assert FakeDownloader.calls == [(720, False, "mp3")]
    assert win.status_label.cget("text").startswith("완료")
    assert win.progress.get() == 1
    assert win.open_btn.cget("state") == "normal"
    assert win.open_btn.winfo_ismapped()


def test_download_audio(win):
    win.url_entry.insert(0, URL)
    win.mode_seg.set(mw.MODE_LABELS["audio"])
    win._update_mode_widgets()
    assert win.quality_menu.cget("state") == "disabled"
    win.audio_menu.set("m4a")
    win._on_download()
    pump(win, lambda: not win._busy)
    assert FakeDownloader.calls == [(None, True, "m4a")]


def test_cancel(win):
    FakeDownloader.behavior = "slow"
    win.url_entry.insert(0, URL)
    win._on_download()
    pump(win, lambda: "받는 중" in win.status_label.cget("text"))
    win._on_cancel()
    pump(win, lambda: not win._busy)
    assert "취소" in win.status_label.cget("text")
    assert win.open_btn.cget("state") == "disabled"
    assert not win.open_btn.winfo_ismapped()


def test_progress_text():
    p = DownloadProgress("downloading", "x", 512 * 1024, 1024 * 1024, 2048.0, 3.7)
    text = mw.progress_text(p, 2)
    assert text.startswith("[2단계] 받는 중 50.0%")
    assert "남은 시간 4초" in text
