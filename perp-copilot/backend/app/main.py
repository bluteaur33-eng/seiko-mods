"""FastAPI application (API process). Market collection runs in the separate worker process."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import db as dbm
from app.api import auth, market, records, ws
from app.cache import RedisCache, set_cache
from app.config import get_settings
from app.logging_setup import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    setup_logging(settings)
    dbm.init_engine(settings.database_url)
    await dbm.create_all()
    cache = RedisCache(settings.redis_url)
    set_cache(cache)
    yield
    await cache.close()


def create_app(lifespan_=lifespan) -> FastAPI:
    settings = get_settings()
    prod = settings.env == "production"
    app = FastAPI(
        title="Perp Copilot (private)",
        lifespan=lifespan_,
        docs_url=None if prod else "/docs",  # no public API explorer in production
        redoc_url=None,
        openapi_url=None if prod else "/openapi.json",
    )
    if settings.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/healthz")
    async def healthz():
        return {"ok": True}

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        return JSONResponse({"detail": "internal error"}, status_code=500)

    for r in (auth.router, market.router, records.router, ws.router):
        app.include_router(r)
    return app


app = create_app()
