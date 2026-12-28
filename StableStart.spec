# PyInstaller spec for the Windows distribution build.
# Build on Windows:  uv run --with pyinstaller pyinstaller StableStart.spec
# Output: dist/StableStart/StableStart.exe (one-folder; zip the folder to ship)
from PyInstaller.utils.hooks import collect_submodules

datas = [
    ("app/web/templates", "app/web/templates"),
    ("app/web/static", "app/web/static"),
    ("app/data/horse_names", "app/data/horse_names"),
    ("app/data/races.json", "app/data"),
]
hiddenimports = (
    collect_submodules("uvicorn")
    + collect_submodules("sqlalchemy.dialects.sqlite")
    + ["app.main"]
)

a = Analysis(
    ["run_stablestart.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="StableStart",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,  # keep console so players can see URL / errors and close to quit
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="StableStart",
)
