"""Loopback-only standalone LiteIDP masking service used by the local ToolBox."""
import asyncio
from contextlib import asynccontextmanager
import os
import secrets

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.formparsers import MultiPartParser

from app.routes.image_masking import router
from app.services.image_masking import MAX_BYTES, MaskingEngine
from app.services.masking_providers import OpenAICompatibleProvider, PaddleProvider


def create_app():
    key = os.environ["MASKING_API_KEY"]
    if not key:
        raise RuntimeError("MASKING_API_KEY is required")
    llm = None
    if os.getenv("MASKING_LLM_BASE_URL"):
        llm = OpenAICompatibleProvider(os.environ["MASKING_LLM_BASE_URL"], os.getenv("MASKING_LLM_KEY", ""),
                                       os.getenv("MASKING_TEXT_MODEL"), os.getenv("MASKING_VISION_MODEL"))
    ocr = PaddleProvider()
    shared = None
    if os.getenv("MASKING_USE_SHARED_CORE") == "1":
        from app.services.shared_image_core import analyze_image_blocks
        shared = analyze_image_blocks
    max_body = MAX_BYTES + 2 * 1024 * 1024

    @asynccontextmanager
    async def lifespan(app):
        # This process serves only authenticated masking requests with bounded Content-Length.
        previous = MultiPartParser.spool_max_size
        MultiPartParser.spool_max_size = max_body
        app.state.masking_engine = MaskingEngine(ocr, llm, shared=shared)
        app.state.masking_slots = asyncio.Semaphore(max(1, int(os.getenv("MASKING_UPSTREAM_CONCURRENCY", "2"))))
        app.state.ocr_status = "warming" if os.getenv("MASKING_WARMUP") == "1" else "lazy"

        async def warmup():
            try:
                await ocr.warmup()
            except Exception:
                app.state.ocr_status = "failed"
            else:
                app.state.ocr_status = "ready"

        task = asyncio.create_task(warmup()) if app.state.ocr_status == "warming" else None
        try:
            yield
        finally:
            if task:
                await task
            MultiPartParser.spool_max_size = previous
            ocr.executor.shutdown(wait=True, cancel_futures=True)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/ready")
    async def ready():
        state = app.state.ocr_status
        if state == "lazy" and ocr.init_ms is not None:
            state = "ready"
        return JSONResponse({"state": state, "init_ms": ocr.init_ms, "warmup_ms": ocr.warmup_ms},
                            200 if state in {"lazy", "ready"} else 503)

    admission = asyncio.Semaphore(max(1, int(os.getenv("MASKING_UPSTREAM_CONCURRENCY", "2"))))

    @app.middleware("http")
    async def authenticate(request: Request, call_next):
        supplied = request.headers.get("authorization", "").encode()
        if not secrets.compare_digest(supplied, ("Bearer " + key).encode()):
            return JSONResponse({"detail": "unauthorized"}, 401)
        if request.method == "POST":
            size = request.headers.get("content-length", "")
            if not size.isascii() or not size.isdigit() or "transfer-encoding" in request.headers:
                return JSONResponse({"detail": "content length required"}, 411)
            if len(size) > 10 or int(size) > max_body:
                return JSONResponse({"detail": "upload too large"}, 413)
        if request.method != "POST":
            return await call_next(request)
        if app.state.ocr_status in {"warming", "failed"}:
            return JSONResponse({"detail": "OCR is not ready"}, 503, headers={"Retry-After": "2"})
        try:
            await asyncio.wait_for(admission.acquire(), timeout=1)
        except TimeoutError:
            return JSONResponse({"detail": "retry later"}, 429, headers={"Retry-After": "2"})
        try:
            return await call_next(request)
        finally:
            admission.release()

    app.include_router(router)
    return app
