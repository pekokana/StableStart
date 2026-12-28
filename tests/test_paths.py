import os
import sys
from pathlib import Path

from app.paths import data_dir, data_path, resource_path


def test_resource_path_points_at_repo_resources():
    assert resource_path("app", "web", "templates", "observe.html").exists()
    assert resource_path("app", "web", "static", "js", "app.js").exists()
    assert resource_path("app", "data", "horse_names", "classic.json").exists()


def test_data_dir_env_override(tmp_path, monkeypatch):
    monkeypatch.setenv("STABLESTART_DATA_DIR", str(tmp_path / "save"))
    assert data_dir() == tmp_path / "save"
    assert data_path("stablestart.db").parent == tmp_path / "save"


def test_data_dir_frozen_is_exe_dir(tmp_path, monkeypatch):
    monkeypatch.delenv("STABLESTART_DATA_DIR", raising=False)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "StableStart.exe"))
    assert data_dir() == tmp_path
