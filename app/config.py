"""설정 불러오기/저장. 마지막 저장 폴더와 선택했던 옵션을 기억한다."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path

CONFIG_PATH = Path.home() / ".youtube-downloader.json"


@dataclass
class Settings:
    output_dir: str = str(Path.home() / "Downloads")
    mode: str = "video"  # "video" | "audio"
    quality: str = "best"
    audio_format: str = "mp3"


def load_settings(path: Path = CONFIG_PATH) -> Settings:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Settings()
    if not isinstance(data, dict):
        return Settings()
    known = {f.name for f in fields(Settings)}
    return Settings(**{k: v for k, v in data.items() if k in known and isinstance(v, str)})


def save_settings(settings: Settings, path: Path = CONFIG_PATH) -> None:
    try:
        path.write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass  # 설정 저장 실패는 프로그램 사용에 지장이 없으므로 무시
