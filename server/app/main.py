from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.assets.routes import router as assets_router
from app.calibration.routes import router as calibration_router
from app.config import get_settings
from app.export.routes import router as export_router
from app.fonts.routes import router as fonts_router
from app.layout.routes import router as layout_router
from app.shared.errors import AppError
from app.shared.logging import configure_logging, get_logger
from app.templates.routes import router as templates_router
from app.text.routes import router as text_router


settings = get_settings()
settings.ensure_directories()
configure_logging(settings.log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_directories()
    logger.info("paperhand.startup", extra={"data_dir": str(settings.data_dir)})
    yield
    logger.info("paperhand.shutdown")


app = FastAPI(title="PaperHand API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/assets", StaticFiles(directory=settings.assets_dir), name="assets")
app.mount("/fonts", StaticFiles(directory=settings.fonts_dir), name="fonts")
app.mount("/outputs", StaticFiles(directory=settings.output_dir), name="outputs")


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or settings.new_request_id()
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["x-request-id"] = request_id
    response.headers["x-content-type-options"] = "nosniff"
    response.headers["referrer-policy"] = "no-referrer"
    return response


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "title": exc.code,
            "status": exc.status_code,
            "detail": exc.message,
            "request_id": getattr(request.state, "request_id", None),
        },
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    logger.exception("paperhand.unexpected_error")
    return JSONResponse(
        status_code=500,
        content={
            "title": "INTERNAL_ERROR",
            "status": 500,
            "detail": "Unexpected server error.",
            "request_id": getattr(request.state, "request_id", None),
        },
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": "paperhand"}


@app.get("/ready")
def ready():
    settings.ensure_directories()
    return {
        "status": "ok",
        "checks": {
            "data_dir": settings.data_dir.exists(),
            "output_dir": settings.output_dir.exists(),
            "assets_dir": settings.assets_dir.exists(),
            "fonts_dir": settings.fonts_dir.exists(),
        },
    }


app.include_router(assets_router)
app.include_router(templates_router)
app.include_router(text_router)
app.include_router(layout_router)
app.include_router(calibration_router)
app.include_router(export_router)
app.include_router(fonts_router)
