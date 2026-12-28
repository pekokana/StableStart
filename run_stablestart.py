"""Distribution launcher (PyInstaller entry point).

Double-clicking StableStart.exe starts the server and opens the observation
page in the default browser. Dev runs can use this too:
    uv run python run_stablestart.py [--port 8000] [--no-browser]
"""
import argparse
import threading
import webbrowser

import uvicorn

from app.main import app


def main() -> None:
    parser = argparse.ArgumentParser(description="StableStart 放置観賞")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true",
                        help="ブラウザを自動で開かない")
    args = parser.parse_args()
    url = f"http://{args.host}:{args.port}/observe"
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    print(f"StableStart: {url} （終了は Ctrl+C、またはこのウィンドウを閉じる）")
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
