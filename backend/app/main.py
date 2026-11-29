import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlmodel import Session

from app.api.routes.api import router
from app.core.config import settings
from app.database.session import engine
from app.integrations.woocommerce import credentials as credstore
from app.integrations.woocommerce.client import WooClient
from app.services import sync_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("pulse")


def _reconcile_once():
    with Session(engine) as s:
        c = credstore.get(s)
        if c:
            sync_service.reconcile(s, WooClient(c.url, c.key, c.secret, verify_ssl=c.verify_ssl), c.url)


async def _auto_sync():
    """Sync shortly after startup, then every 15 minutes (webhooks can be missed or unreachable locally)."""
    await asyncio.sleep(3)
    while True:
        try:
            await asyncio.to_thread(_reconcile_once)
        except Exception:
            log.exception("auto-sync failed")
        await asyncio.sleep(15 * 60)


@asynccontextmanager
async def lifespan(_):
    task = asyncio.create_task(_auto_sync())
    yield
    task.cancel()


app = FastAPI(title="Pulse CRM API", version="0.3.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])
app.include_router(router)


@app.get("/api/health")
def health():
    """Reports real DB connectivity; returns 503 instead of faking success."""
    try:
        with Session(engine) as s:
            s.exec(text("SELECT 1"))
        return {"status": "ok", "database": "up"}
    except Exception:
        return JSONResponse({"status": "degraded", "database": "down"}, status_code=503)
