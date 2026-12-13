"""CLI entry point for starting the SENTINEL AI server."""

from __future__ import annotations

import argparse
import webbrowser
from threading import Timer

import uvicorn

from config import SentinelConfig


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run SENTINEL AI local CCTV server")
    parser.add_argument("--host", default=None, help="Bind host (default from config: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=None, help="Bind port (default from config: 8000)")
    parser.add_argument("--open-browser", action="store_true", help="Open dashboard URL after startup")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cfg = SentinelConfig.load()
    host = args.host or cfg.api_host
    port = args.port or cfg.api_port

    if args.open_browser:
        url = f"http://{host}:{port}"
        Timer(1.5, lambda: webbrowser.open(url)).start()

    uvicorn.run("app:app", host=host, port=port, reload=False, log_level=cfg.log_level.lower())


if __name__ == "__main__":
    main()
