# StableStart Windows EXE build (run on Windows, from repo root)
# Requires: uv (https://docs.astral.sh/uv/) - Python itself is fetched by uv.
$ErrorActionPreference = "Stop"
uv sync
uv run --with pyinstaller pyinstaller --noconfirm StableStart.spec
Write-Host "Built: dist\StableStart\StableStart.exe"
Write-Host "Zip the dist\StableStart folder to distribute it."
