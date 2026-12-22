"""
SMSC Simulator — entry point.

Starts:
  1. SMPP server (asyncio TCP) on port 2775
  2. FastAPI web UI on port 8080
"""

import asyncio
import os
import sys

import uvicorn

# Ensure the package root is on sys.path so relative imports work when
# running `python main.py` from any working directory.
sys.path.insert(0, os.path.dirname(__file__))

from config import load_config
from logger import setup_logger, get_logger
from smpp_server import start_smpp_server
from web_ui import app as fastapi_app, init_credentials


async def main():
    cfg = load_config()
    setup_logger(cfg.logging.level)
    log = get_logger("main")

    init_credentials(cfg.users)
    log.info("Starting SMSC Simulator")
    log.info("SMPP  -> %s:%d", cfg.smpp.host, cfg.smpp.port)
    log.info("Web   -> http://%s:%d", cfg.web.host if cfg.web.host != "0.0.0.0" else "localhost", cfg.web.port)

    # Start SMPP server
    smpp_server = await start_smpp_server(cfg)

    # Configure uvicorn programmatically so we can run it in the same event loop
    uv_config = uvicorn.Config(
        app=fastapi_app,
        host=cfg.web.host,
        port=cfg.web.port,
        log_level="warning",   # suppress uvicorn access noise; our logger handles it
        loop="none",           # use the already-running asyncio loop
    )
    uv_server = uvicorn.Server(uv_config)

    log.info("Both servers running. Press Ctrl+C to stop.")

    async with smpp_server:
        await uv_server.serve()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nShutting down.")
