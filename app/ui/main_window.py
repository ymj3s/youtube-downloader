"""메인 창 (CustomTkinter).

tkinter 위젯은 메인 스레드에서만 건드려야 하므로, 조회/다운로드는 작업 스레드에서 돌리고
결과는 큐에 넣는다. 메인 스레드는 100ms마다 큐를 확인해 화면을 갱신한다.
"""

from __future__ import annotations

import queue
import subprocess
import sys
import threading
import urllib.request
from io import BytesIO
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image, ImageOps

from ..config import Settings, load_settings, save_settings
from ..core import (
    QUALITY_PRESETS,
    DownloadCancelled,
    Downloader,
    DownloaderError,
    DownloadProgress,
    VideoInfo,
    parse_quality,
)

BEST_LABEL = "최고 화질"
MODE_LABELS = {"video": "영상 (mp4)", "audio": "음원만"}
THUMB_SIZE = (256, 144)
FONT_FAMILY = "Malgun Gothic"


def _human_size(n: float | None) -> str:
    if not n:
        return "?"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}TB"


def _load_thumbnail(url: str | None) -> Image.Image | None:
    if not url or not url.startswith("https://"):
        return None
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            img = Image.open(BytesIO(resp.read()))
            img.load()
        return ImageOps.contain(img.convert("RGB"), THUMB_SIZE)
    except Exception:
        return None  # 썸네일은 없어도 다운로드에는 지장 없음


def quality_choices(heights: list[int]) -> list[str]:
    if heights:
        return [BEST_LABEL] + [f"{h}p" for h in heights]
    return [BEST_LABEL] + [k for k in QUALITY_PRESETS if k != "best"]


def progress_text(p: DownloadProgress, part: int) -> str:
    stage = f"[{part}단계] " if part > 1 else ""
    pct = f"{p.percent:.1f}%" if p.percent is not None else ""
    parts = [f"{stage}받는 중 {pct}".strip()]
    parts.append(f"{_human_size(p.downloaded_bytes)} / {_human_size(p.total_bytes)}")
    if p.speed:
        parts.append(f"{_human_size(p.speed)}/s")
    if p.eta is not None:
        parts.append(f"남은 시간 {round(p.eta)}초")
    return "  ·  ".join(parts)


class MainWindow(ctk.CTk):
    def __init__(self, settings: Settings | None = None, downloader_cls=Downloader):
        super().__init__()
        self.settings = settings or load_settings()
        self.downloader_cls = downloader_cls

        self._queue: queue.Queue = queue.Queue()
        self._info: VideoInfo | None = None
        self._cancel_event: threading.Event | None = None
        self._busy = False
        self._last_file: Path | None = None
        self._parts: list[str] = []
        self._thumb_image = None  # CTkImage가 GC되지 않게 참조 유지

        self.title("유튜브 다운로더")
        self.geometry("680x470")
        self.minsize(600, 450)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.font = ctk.CTkFont(family=FONT_FAMILY, size=13)
        self.font_bold = ctk.CTkFont(family=FONT_FAMILY, size=15, weight="bold")
        self.font_small = ctk.CTkFont(family=FONT_FAMILY, size=12)

        self._build()
        self._apply_settings()
        self.after(100, self._poll_queue)

    # ---------- 화면 구성 ----------
    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        pad = {"padx": 16, "pady": (12, 0)}

        # 주소 입력
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 0))
        row.grid_columnconfigure(0, weight=1)
        self.url_entry = ctk.CTkEntry(row, placeholder_text="유튜브 주소를 붙여넣으세요", font=self.font, height=36)
        self.url_entry.grid(row=0, column=0, sticky="ew")
        self.url_entry.bind("<Return>", lambda _e: self._on_fetch())
        self.fetch_btn = ctk.CTkButton(row, text="조회", width=80, height=36, font=self.font, command=self._on_fetch)
        self.fetch_btn.grid(row=0, column=1, padx=(8, 0))

        # 영상 정보
        info = ctk.CTkFrame(self)
        info.grid(row=1, column=0, sticky="ew", **pad)
        info.grid_columnconfigure(1, weight=1)
        self.thumb_label = ctk.CTkLabel(
            info, text="미리보기", width=THUMB_SIZE[0], height=THUMB_SIZE[1],
            fg_color=("gray85", "gray20"), corner_radius=6, font=self.font_small,
        )
        self.thumb_label.grid(row=0, column=0, rowspan=2, padx=12, pady=12)
        self.title_label = ctk.CTkLabel(
            info, text="주소를 입력하고 [조회]를 누르세요", font=self.font_bold,
            anchor="nw", justify="left", wraplength=320,
        )
        self.title_label.grid(row=0, column=1, sticky="nsew", padx=(0, 12), pady=(12, 4))
        self.meta_label = ctk.CTkLabel(info, text="", font=self.font_small, anchor="nw", justify="left", text_color=("gray30", "gray70"))
        self.meta_label.grid(row=1, column=1, sticky="nsew", padx=(0, 12), pady=(0, 12))

        # 옵션
        opts = ctk.CTkFrame(self, fg_color="transparent")
        opts.grid(row=2, column=0, sticky="ew", **pad)
        self.mode_seg = ctk.CTkSegmentedButton(
            opts, values=list(MODE_LABELS.values()), font=self.font, command=lambda _v: self._update_mode_widgets(),
        )
        self.mode_seg.grid(row=0, column=0)
        ctk.CTkLabel(opts, text="화질", font=self.font).grid(row=0, column=1, padx=(20, 6))
        self.quality_menu = ctk.CTkOptionMenu(opts, values=quality_choices([]), width=120, font=self.font, dropdown_font=self.font)
        self.quality_menu.grid(row=0, column=2)
        ctk.CTkLabel(opts, text="형식", font=self.font).grid(row=0, column=3, padx=(20, 6))
        self.audio_menu = ctk.CTkOptionMenu(opts, values=["mp3", "m4a"], width=90, font=self.font, dropdown_font=self.font)
        self.audio_menu.grid(row=0, column=4)

        # 저장 폴더
        folder = ctk.CTkFrame(self, fg_color="transparent")
        folder.grid(row=3, column=0, sticky="ew", **pad)
        folder.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(folder, text="저장 폴더", font=self.font).grid(row=0, column=0, padx=(0, 8))
        self.folder_label = ctk.CTkLabel(folder, text="", font=self.font_small, anchor="w", fg_color=("gray90", "gray17"), corner_radius=6, height=32)
        self.folder_label.grid(row=0, column=1, sticky="ew")
        self.folder_btn = ctk.CTkButton(folder, text="변경", width=70, height=32, font=self.font, command=self._on_choose_folder)
        self.folder_btn.grid(row=0, column=2, padx=(8, 0))

        # 다운로드/취소
        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.grid(row=4, column=0, sticky="ew", padx=16, pady=(16, 0))
        actions.grid_columnconfigure(0, weight=1)
        self.download_btn = ctk.CTkButton(actions, text="다운로드", height=40, font=self.font_bold, command=self._on_download)
        self.download_btn.grid(row=0, column=0, sticky="ew")
        self.cancel_btn = ctk.CTkButton(
            actions, text="취소", width=90, height=40, font=self.font, state="disabled",
            fg_color=("gray70", "gray30"), hover_color=("gray60", "gray25"), command=self._on_cancel,
        )
        self.cancel_btn.grid(row=0, column=1, padx=(8, 0))

        # 진행률
        self.progress = ctk.CTkProgressBar(self, height=12)
        self.progress.grid(row=5, column=0, sticky="ew", padx=16, pady=(16, 0))
        self.progress.set(0)
        status = ctk.CTkFrame(self, fg_color="transparent")
        status.grid(row=6, column=0, sticky="ew", padx=16, pady=(8, 16))
        status.grid_columnconfigure(0, weight=1)
        self.status_label = ctk.CTkLabel(status, text="대기 중", font=self.font_small, anchor="w", justify="left", wraplength=500)
        self.status_label.grid(row=0, column=0, sticky="ew")
        self.open_btn = ctk.CTkButton(status, text="폴더 열기", width=90, font=self.font, state="disabled", command=self._on_open_folder)
        self.open_btn.grid(row=0, column=1, padx=(8, 0))
        self.open_btn.grid_remove()  # 다운로드가 끝난 뒤에만 보인다

    def _apply_settings(self) -> None:
        s = self.settings
        self.mode_seg.set(MODE_LABELS.get(s.mode, MODE_LABELS["video"]))
        self.quality_menu.set(BEST_LABEL if s.quality == "best" else s.quality)
        self.audio_menu.set(s.audio_format if s.audio_format in ("mp3", "m4a") else "mp3")
        self.folder_label.configure(text=f"  {s.output_dir}")
        self._update_mode_widgets()

    def _collect_settings(self) -> None:
        q = self.quality_menu.get()
        self.settings.mode = self._mode()
        self.settings.quality = "best" if q == BEST_LABEL else q
        self.settings.audio_format = self.audio_menu.get()

    def _mode(self) -> str:
        return "audio" if self.mode_seg.get() == MODE_LABELS["audio"] else "video"

    def _update_mode_widgets(self) -> None:
        if self._busy:
            return
        audio = self._mode() == "audio"
        self.quality_menu.configure(state="disabled" if audio else "normal")
        self.audio_menu.configure(state="normal" if audio else "disabled")

    def _set_busy(self, busy: bool, downloading: bool = False) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        for w in (self.fetch_btn, self.download_btn, self.folder_btn, self.mode_seg, self.url_entry):
            w.configure(state=state)
        if busy:
            self.quality_menu.configure(state="disabled")
            self.audio_menu.configure(state="disabled")
        else:
            self._update_mode_widgets()
        self.cancel_btn.configure(state="normal" if downloading else "disabled")

    def _set_status(self, text: str, error: bool = False) -> None:
        color = ("#c0392b", "#ff6b6b") if error else ("gray10", "gray90")
        self.status_label.configure(text=text, text_color=color)

    # ---------- 이벤트 ----------
    def _on_fetch(self) -> None:
        if self._busy:
            return
        url = self.url_entry.get().strip()
        if not url:
            self._set_status("유튜브 주소를 입력해 주세요.", error=True)
            return
        self._set_busy(True)
        self._set_status("영상 정보를 가져오는 중...")
        self.progress.set(0)
        threading.Thread(target=self._fetch_worker, args=(url, self.settings.output_dir), daemon=True).start()

    def _on_download(self) -> None:
        if self._busy:
            return
        url = self.url_entry.get().strip()
        if not url:
            self._set_status("유튜브 주소를 입력해 주세요.", error=True)
            return
        self._collect_settings()
        save_settings(self.settings)

        audio = self.settings.mode == "audio"
        max_height = None if audio else parse_quality(self.settings.quality)
        self._cancel_event = threading.Event()
        self._parts = []
        self._last_file = None
        self.open_btn.configure(state="disabled")
        self.open_btn.grid_remove()
        self.progress.set(0)
        self._set_busy(True, downloading=True)
        self._set_status("다운로드를 준비하는 중...")
        threading.Thread(
            target=self._download_worker,
            args=(url, self.settings.output_dir, max_height, audio, self.settings.audio_format, self._cancel_event),
            daemon=True,
        ).start()

    def _on_cancel(self) -> None:
        if self._cancel_event is not None:
            self._cancel_event.set()
            self.cancel_btn.configure(state="disabled")
            self._set_status("취소하는 중...")

    def _on_choose_folder(self) -> None:
        path = filedialog.askdirectory(initialdir=self.settings.output_dir, title="저장 폴더 선택")
        if path:
            self.settings.output_dir = str(Path(path))
            self.folder_label.configure(text=f"  {self.settings.output_dir}")
            save_settings(self.settings)

    def _on_open_folder(self) -> None:
        if self._last_file and self._last_file.exists():
            if sys.platform == "win32":
                subprocess.Popen(["explorer", "/select,", str(self._last_file)])
            else:
                subprocess.Popen(["xdg-open", str(self._last_file.parent)])

    def _on_close(self) -> None:
        if self._busy and self._cancel_event is not None:
            if not messagebox.askyesno("유튜브 다운로더", "다운로드 중입니다. 취소하고 종료할까요?"):
                return
            self._cancel_event.set()
        self._collect_settings()
        save_settings(self.settings)
        self.destroy()

    # ---------- 작업 스레드 ----------
    def _fetch_worker(self, url: str, output_dir: str) -> None:
        try:
            info = self.downloader_cls(output_dir).fetch_info(url)
            thumb = _load_thumbnail(info.thumbnail)
            self._queue.put(("info", info, thumb))
        except DownloaderError as e:
            self._queue.put(("error", str(e)))
        except Exception as e:  # 예상치 못한 오류도 창이 멈추지 않게 표시
            self._queue.put(("error", f"예상치 못한 오류: {e}"))

    def _download_worker(self, url, output_dir, max_height, audio, audio_format, cancel_event) -> None:
        try:
            path = self.downloader_cls(output_dir).download(
                url,
                max_height=max_height,
                audio_only=audio,
                audio_format=audio_format,
                progress_callback=lambda p: self._queue.put(("progress", p)),
                cancel_event=cancel_event,
            )
            self._queue.put(("done", path))
        except DownloadCancelled:
            self._queue.put(("cancelled",))
        except DownloaderError as e:
            self._queue.put(("error", str(e)))
        except Exception as e:
            self._queue.put(("error", f"예상치 못한 오류: {e}"))

    # ---------- 큐 처리 (메인 스레드) ----------
    def _poll_queue(self) -> None:
        last_progress = None
        try:
            while True:
                msg = self._queue.get_nowait()
                if msg[0] == "progress":
                    last_progress = msg[1]  # 진행률은 마지막 것만 그리면 충분
                    self._track_part(msg[1])
                else:
                    if last_progress is not None:
                        self._show_progress(last_progress)
                        last_progress = None
                    self._handle(msg)
        except queue.Empty:
            pass
        if last_progress is not None:
            self._show_progress(last_progress)
        self.after(100, self._poll_queue)

    def _track_part(self, p: DownloadProgress) -> None:
        if p.status == "downloading" and p.filename and p.filename not in self._parts:
            self._parts.append(p.filename)

    def _show_progress(self, p: DownloadProgress) -> None:
        if p.status == "downloading":
            if self.progress.cget("mode") != "determinate":
                self.progress.stop()
                self.progress.configure(mode="determinate")
            if p.percent is not None:
                self.progress.set(p.percent / 100)
            self._set_status(progress_text(p, len(self._parts)))
        elif p.status == "processing":
            self.progress.configure(mode="indeterminate")
            self.progress.start()
            self._set_status("영상과 음성을 합치거나 변환하는 중...")

    def _handle(self, msg: tuple) -> None:
        kind = msg[0]
        if kind == "info":
            self._show_info(msg[1], msg[2])
            self._set_busy(False)
            self._set_status("조회 완료. 옵션을 고르고 [다운로드]를 누르세요.")
        elif kind == "done":
            self._finish_progress(1)
            self._last_file = msg[1]
            self._set_busy(False)
            self.open_btn.configure(state="normal")
            self.open_btn.grid()
            self._set_status(f"완료: {msg[1].name}")
        elif kind == "cancelled":
            self._finish_progress(0)
            self._set_busy(False)
            self._set_status("다운로드를 취소했습니다.")
        elif kind == "error":
            self._finish_progress(0)
            self._set_busy(False)
            self._set_status(f"오류: {msg[1]}", error=True)

    def _finish_progress(self, value: float) -> None:
        self.progress.stop()
        self.progress.configure(mode="determinate")
        self.progress.set(value)

    def _show_info(self, info: VideoInfo, thumb: Image.Image | None) -> None:
        self._info = info
        self.title_label.configure(text=info.title)
        meta = [info.uploader or "채널 정보 없음", f"길이 {info.duration_text}"]
        if info.heights:
            meta.append(f"최대 {info.heights[0]}p")
        if info.is_live:
            meta.append("실시간 방송 (다운로드 불가)")
        self.meta_label.configure(text="  ·  ".join(meta))

        choices = quality_choices(info.heights)
        current = self.quality_menu.get()
        self.quality_menu.configure(values=choices)
        self.quality_menu.set(current if current in choices else BEST_LABEL)

        if thumb is not None:
            self._thumb_image = ctk.CTkImage(light_image=thumb, dark_image=thumb, size=thumb.size)
            self.thumb_label.configure(image=self._thumb_image, text="")
        else:
            self._thumb_image = None
            self.thumb_label.configure(image=None, text="미리보기 없음")


def run() -> None:
    ctk.set_appearance_mode("system")
    ctk.set_default_color_theme("blue")
    MainWindow().mainloop()
