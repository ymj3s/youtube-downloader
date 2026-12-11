# exe 빌드 스크립트
# 사용법 (youtube-downloader 폴더에서):  .\build.ps1
# 결과:  dist\YouTubeDownloader\YouTubeDownloader.exe  와  dist\YouTubeDownloader.zip

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$python = '.\.venv\Scripts\python.exe'

# PATH에서 ffmpeg.exe를 찾아 exe에 같이 넣는다
$ffmpeg = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
if (-not $ffmpeg) { throw 'ffmpeg을 찾을 수 없습니다. ffmpeg을 설치하고 PATH에 등록해 주세요.' }
Write-Host "ffmpeg: $ffmpeg"

& $python -m PyInstaller run_app.py `
    --name YouTubeDownloader `
    --onedir `
    --windowed `
    --noconfirm `
    --clean `
    --collect-data customtkinter `
    --add-binary "$ffmpeg;ffmpeg"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 빌드 실패 (코드 $LASTEXITCODE)" }

$zip = 'dist\YouTubeDownloader.zip'
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path 'dist\YouTubeDownloader' -DestinationPath $zip
Write-Host "완료: dist\YouTubeDownloader\YouTubeDownloader.exe"
Write-Host "배포용: $zip"
