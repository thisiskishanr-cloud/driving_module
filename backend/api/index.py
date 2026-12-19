"""Vercel serverless entrypoint (Vercel preview; local/Docker uses uvicorn directly).
Runs idempotent migrate+seed once per instance, dispatches outbox after
each request (no continuous worker on serverless), then serves FastAPI.
"""
import logging, os, sys, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
log = logging.getLogger("firstgear.vercel")
_boot_lock = threading.Lock()
_booted = False

def _bootstrap():
    global _booted
    if _booted:
        return
    with _boot_lock:
        if _booted:
            return
        from app.manage import migrate
        migrate()
        from app.seed import run as seed
        seed()
        _booted = True
        log.info("bootstrap migrate+seed done")

from app.main import app as _fastapi

async def app(scope, receive, send):
    if scope.get("type") == "http":
        try:
            _bootstrap()
        except Exception:
            log.exception("bootstrap failed")
            raise
    await _fastapi(scope, receive, send)
    if scope.get("type") == "http":
        try:
            from app.core.db import SessionLocal
            from app.core.events import dispatch_pending
            dispatch_pending(SessionLocal, limit=20)
        except Exception:
            log.exception("outbox dispatch failed (non-fatal)")
