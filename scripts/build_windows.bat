@echo off
rem StableStart Windows EXE build (run on Windows, from repo root)
rem Requires: uv (https://docs.astral.sh/uv/)
uv sync || exit /b 1
uv run --with pyinstaller pyinstaller --noconfirm StableStart.spec || exit /b 1
echo Built: dist\StableStart\StableStart.exe
echo Zip the dist\StableStart folder to distribute it.
