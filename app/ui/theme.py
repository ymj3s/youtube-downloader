"""분홍색 테마.

CustomTkinter의 기본 'blue' 테마를 불러온 뒤 파란 계열 색을 분홍 계열로 바꾼다.
테마 파일(json)을 따로 두지 않아 exe 빌드에 데이터 파일을 추가할 필요가 없다.
색은 (라이트 모드, 다크 모드) 쌍으로 지정한다.
"""

from __future__ import annotations

import customtkinter as ctk

# 화면 곳곳에서 직접 쓰는 색
ACCENT = ("#E05297", "#C2185B")
ACCENT_HOVER = ("#C23B7E", "#9C1449")
WINDOW_BG = ("#FFF0F6", "gray14")
CARD_BG = ("#FCDDEB", "gray17")
THUMB_BG = ("#F9CFE2", "gray20")
FIELD_BG = ("#FFFFFF", "gray17")
MUTED_BTN = ("#D9A3BC", "gray30")
MUTED_BTN_HOVER = ("#C98FAA", "gray25")
TEXT = ("gray10", "gray90")
TEXT_MUTED = ("#7A4A60", "gray70")
ERROR_TEXT = ("#B00020", "#FF6B6B")
SEGMENT_UNSELECTED = ("#A8758D", "gray29")
SEGMENT_UNSELECTED_HOVER = ("#946079", "gray41")

# 기본 테마의 색 → 분홍 테마의 색 (라이트 모드 / 다크 모드 따로)
_LIGHT = {
    "#3B8ED0": ACCENT[0],         # 버튼·선택 강조색
    "#36719F": ACCENT_HOVER[0],   # 마우스를 올렸을 때
    "#27577D": "#A62D68",         # 옵션 메뉴 화살표 hover
    "#939BA2": "#F5C2D9",         # 진행 바 바탕
    "#979DA2": "#C77DA0",         # 세그먼트 버튼 바탕, 테두리
    "gray92": WINDOW_BG[0],       # 창 배경
    "gray86": CARD_BG[0],         # 프레임 배경
    "gray81": THUMB_BG[0],        # 프레임 안 프레임
}
_DARK = {
    "#1F6AA5": ACCENT[1],
    "#144870": ACCENT_HOVER[1],
    "#203A4F": "#7A0F39",
}


def apply_pink_theme() -> None:
    """위젯을 만들기 전에 한 번 호출한다."""
    ctk.set_default_color_theme("blue")
    for settings in ctk.ThemeManager.theme.values():
        if not isinstance(settings, dict):
            continue
        for key, value in settings.items():
            if isinstance(value, list) and len(value) == 2 and all(isinstance(v, str) for v in value):
                settings[key] = [_LIGHT.get(value[0], value[0]), _DARK.get(value[1], value[1])]

    # 라이트 모드에서 선택/비선택이 잘 구분되도록 세그먼트 버튼 바탕은 채도를 낮춘 색으로
    seg = ctk.ThemeManager.theme["CTkSegmentedButton"]
    for key in ("fg_color", "unselected_color"):
        seg[key] = [SEGMENT_UNSELECTED[0], seg[key][1]]
    seg["unselected_hover_color"] = [SEGMENT_UNSELECTED_HOVER[0], seg["unselected_hover_color"][1]]
