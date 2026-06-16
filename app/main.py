"""FastAPI application entrypoint."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import WEB_DIR, ensure_dirs, settings
from .routes import auth as auth_routes
from .routes import items as items_routes
from .routes import models as models_routes
from .tts.registry import bootstrap_default_assets

logger = logging.getLogger("itts")


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_dirs()
    bootstrap_task = asyncio.create_task(bootstrap_default_assets())

    def _on_bootstrap_done(t: asyncio.Task) -> None:
        if t.cancelled():
            return
        exc = t.exception()
        if exc is not None:
            logger.warning("TTS bootstrap failed: %s", exc)

    bootstrap_task.add_done_callback(_on_bootstrap_done)
    try:
        yield
    finally:
        if not bootstrap_task.done():
            bootstrap_task.cancel()


app = FastAPI(title="itts", version="0.1.0", lifespan=lifespan)

app.include_router(auth_routes.router, prefix="/api/auth", tags=["auth"])
app.include_router(models_routes.router, prefix="/api/models", tags=["models"])
app.include_router(items_routes.router, prefix="/api/items", tags=["items"])


@app.get("/", include_in_schema=False)
async def root() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


app.mount("/web", StaticFiles(directory=WEB_DIR), name="web")


def run() -> None:
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=False,
    )
