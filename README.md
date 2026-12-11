# 유튜브 다운로더

유튜브 영상을 mp4로, 음원을 mp3/m4a로 저장하는 Windows용 데스크톱 프로그램입니다.
다운로드 엔진은 [yt-dlp](https://github.com/yt-dlp/yt-dlp), 영상/음성 합치기와 변환은 [FFmpeg](https://ffmpeg.org)을 사용합니다.

## 기능

- 주소를 넣고 조회하면 썸네일, 제목, 채널, 길이, 받을 수 있는 화질 표시
- 영상(mp4) 화질 선택, 음원(mp3/m4a)만 추출
- 진행률, 속도, 남은 시간 표시와 다운로드 취소
- 마지막 저장 폴더와 옵션 기억
- 터미널 버전도 제공

## 바로 쓰기 (exe)

[Releases](../../releases)에서 `YouTubeDownloader.zip`을 받아 압축을 풀고 `YouTubeDownloader.exe`를 실행합니다.
Python과 FFmpeg이 함께 들어 있어 따로 설치할 필요가 없습니다.

> 서명이 없는 exe라 처음 실행할 때 Windows SmartScreen 경고가 뜰 수 있습니다. [추가 정보] → [실행]을 누르세요.

## 소스로 실행하기

필요한 것: Python 3.11 이상, FFmpeg (PATH에 등록)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.main
```

터미널 버전:

```powershell
.\.venv\Scripts\python.exe -m app.cli "영상주소" --info        # 정보만 보기
.\.venv\Scripts\python.exe -m app.cli "영상주소" -q 1080p      # 1080p 이하 최고 화질
.\.venv\Scripts\python.exe -m app.cli "영상주소" --audio       # mp3 추출
```

## 테스트

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## exe 빌드

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

PowerShell 스크립트 실행이 허용된 PC라면 `.\build.ps1`로 바로 실행해도 됩니다.

`dist\YouTubeDownloader\`와 배포용 `dist\YouTubeDownloader.zip`이 만들어집니다. PATH에 있는 FFmpeg이 함께 들어갑니다.

## 구조

```
app/
├─ core/
│  ├─ downloader.py   # yt-dlp 래퍼: 정보 조회, 다운로드, 진행률, 취소
│  └─ formats.py      # 화질 선택 문자열, 화질 목록
├─ ui/main_window.py  # CustomTkinter GUI
├─ cli.py             # 터미널 버전
├─ config.py          # 설정 저장 (~/.youtube-downloader.json)
└─ main.py            # 시작점 (인자 없으면 GUI, 있으면 터미널 버전)
tests/                # pytest
build.ps1             # exe 빌드 스크립트
```

## 주의

본인이 올린 영상, 사용이 허락된 영상(CC 라이선스 등), 개인 학습 범위에서만 사용하세요.
유튜브 이용약관은 공식 기능 외의 다운로드를 제한하며, 받은 콘텐츠의 저작권은 원저작자에게 있습니다.
