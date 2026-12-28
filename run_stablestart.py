"""Distribution launcher (PyInstaller entry point).

Double-clicking StableStart.exe starts the server and opens the observation
page in the default browser. Dev runs can use this too:
    uv run python run_stablestart.py [--host 127.0.0.1] [--port 8000]
                                     [--no-browser]

Port/host resolution order: command-line argument > environment variable
(STABLESTART_PORT / STABLESTART_HOST) > default (8000 / 127.0.0.1).
The same environment variables work for the EXE build, e.g. on Windows:
    set STABLESTART_PORT=9000 && StableStart.exe
Direct uvicorn runs take uvicorn's own flag instead:
    uv run uvicorn app.main:app --port 9000
"""
import argparse
import os
import threading
import webbrowser

import uvicorn

from app.main import app

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000


def resolve_host(cli_value=None, env=None):
    env = os.environ if env is None else env
    return cli_value or env.get("STABLESTART_HOST") or DEFAULT_HOST


def resolve_port(cli_value=None, env=None):
    env = os.environ if env is None else env
    raw = cli_value if cli_value is not None else env.get("STABLESTART_PORT")
    if raw is None or raw == "":
        return DEFAULT_PORT
    try:
        port = int(raw)
    except (TypeError, ValueError):
        raise SystemExit(f"ポート番号が不正です: {raw!r}（1〜65535の整数）")
    if not 1 <= port <= 65535:
        raise SystemExit(f"ポート番号が範囲外です: {port}（1〜65535）")
    return port


def main() -> None:
    parser = argparse.ArgumentParser(description="StableStart 放置観賞")
    parser.add_argument("--host", default=None,
                        help="待ち受けホスト（既定: 環境変数 "
                             "STABLESTART_HOST、なければ 127.0.0.1）")
    parser.add_argument("--port", type=int, default=None,
                        help="ポート番号（既定: 環境変数 "
                             "STABLESTART_PORT、なければ 8000）")
    parser.add_argument("--no-browser", action="store_true",
                        help="ブラウザを自動で開かない")
    args = parser.parse_args()
    host = resolve_host(args.host)
    port = resolve_port(args.port)
    url = f"http://{host}:{port}/observe"
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    print(f"StableStart: {url} （終了は Ctrl+C、またはこのウィンドウを閉じる）")
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
