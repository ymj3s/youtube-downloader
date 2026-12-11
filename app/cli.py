"""터미널에서 core 다운로더를 써 보는 실행 스크립트.

예)
  python -m app.cli URL --info
  python -m app.cli URL -q 720p
  python -m app.cli URL --audio
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import Downloader, DownloaderError, DownloadProgress, parse_quality


def _human_size(n: float | None) -> str:
    if not n:
        return "?"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}TB"


def _print_progress(p: DownloadProgress) -> None:
    if p.status == "downloading":
        pct = f"{p.percent:5.1f}%" if p.percent is not None else "  ?  "
        speed = f"{_human_size(p.speed)}/s" if p.speed else "-"
        eta = f"{round(p.eta)}초" if p.eta is not None else "-"
        line = f"\r  받는 중 {pct}  {_human_size(p.downloaded_bytes)}/{_human_size(p.total_bytes)}  {speed}  남은 시간 {eta}"
        print(line.ljust(78), end="", flush=True)
    elif p.status == "processing":
        print("\r  변환/합치는 중...".ljust(78), end="", flush=True)
    elif p.status == "finished":
        print()


def main(argv: list[str] | None = None) -> int:
    # 제목에 이모지 등이 있어도 콘솔 출력이 깨져 멈추지 않게 한다
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    parser = argparse.ArgumentParser(description="유튜브 영상/음원 다운로더 (터미널 버전)")
    parser.add_argument("url", help="유튜브 영상 주소")
    parser.add_argument("-o", "--output", default=str(Path.home() / "Downloads"), help="저장 폴더 (기본: 내 다운로드 폴더)")
    parser.add_argument("-q", "--quality", default="best", help="화질: best, 1080p, 720p, 480p ... (기본: best)")
    parser.add_argument("--audio", action="store_true", help="음원만 추출")
    parser.add_argument("--audio-format", default="mp3", choices=["mp3", "m4a"], help="음원 형식 (기본: mp3)")
    parser.add_argument("--info", action="store_true", help="다운로드하지 않고 정보만 보기")
    args = parser.parse_args(argv)

    try:
        max_height = parse_quality(args.quality)
    except ValueError as e:
        parser.error(str(e))

    dl = Downloader(args.output)
    if not dl.has_ffmpeg:
        print("주의: ffmpeg이 없어 720p 이하 합본 파일만 받을 수 있고, 음원 변환은 할 수 없습니다.")

    try:
        info = dl.fetch_info(args.url)
        print(f"제목  : {info.title}")
        print(f"채널  : {info.uploader or '-'}")
        print(f"길이  : {info.duration_text}")
        print(f"화질  : {', '.join(f'{h}p' for h in info.heights) or '-'}")
        if info.is_live:
            print("실시간 방송은 받을 수 없습니다.")
            return 1
        if args.info:
            return 0

        print(f"저장  : {dl.output_dir}")
        path = dl.download(
            args.url,
            max_height=max_height,
            audio_only=args.audio,
            audio_format=args.audio_format,
            progress_callback=_print_progress,
        )
    except KeyboardInterrupt:
        print("\n취소했습니다.")
        return 130
    except DownloaderError as e:
        print(f"\n오류: {e}")
        return 1

    print(f"완료  : {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
