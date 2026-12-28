"""Resource and writable-data paths for dev and PyInstaller-frozen runs.

Resources (templates/static/horse-name dictionaries) live in the repo in dev
and under sys._MEIPASS when frozen. Writable data (DB, idle state) goes to
STABLESTART_DATA_DIR if set, else next to the EXE when frozen (so players can
find/delete their save), else the current directory (previous behaviour).
"""
import os
import sys
from pathlib import Path


def resource_path(*parts: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base.joinpath(*parts)


def data_dir() -> Path:
    env = os.environ.get("STABLESTART_DATA_DIR")
    if env:
        path = Path(env)
    elif getattr(sys, "frozen", False):
        path = Path(sys.executable).resolve().parent
    else:
        path = Path.cwd()
    path.mkdir(parents=True, exist_ok=True)
    return path


def data_path(name: str) -> Path:
    return data_dir() / name
