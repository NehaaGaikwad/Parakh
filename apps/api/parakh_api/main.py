"""Day 4 FastAPI application skeleton."""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import Settings
from .errors import ApiError, ErrorResponse, error_response

logger = logging.getLogger("parakh.api")
API_VERSION = "0.1.0"


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("api.starting version=%s", API_VERSION)
    yield
    logger.info("api.stopping")


app = FastAPI(
    title="Parakh API",
    version=API_VERSION,
    description="Evidence-backed food-label intelligence API for Indian packaged foods.",
    lifespan=lifespan,
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid4())
    request.state.request_id = request_id[:128]
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    logger.info(
        "request.complete id=%s method=%s path=%s status=%s duration_ms=%.2f",
        request.state.request_id,
        request.method,
        request.url.path,
        response.status_code,
        (time.perf_counter() - started) * 1000,
    )
    return response


@app.exception_handler(ApiError)
async def handle_api_error(request: Request, exc: ApiError) -> JSONResponse:
    return error_response(
        request,
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        details=exc.details,
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    return error_response(
        request,
        status_code=422,
        code="validation_error",
        message="The request contains invalid input.",
        details=exc.errors(),
    )


@app.exception_handler(StarletteHTTPException)
async def handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    if exc.status_code == 404:
        return error_response(request, status_code=404, code="not_found", message="The requested resource was not found.")
    return error_response(request, status_code=exc.status_code, code="http_error", message="The request could not be completed.")


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, _: Exception) -> JSONResponse:
    logger.exception("request.failed id=%s", getattr(request.state, "request_id", "unknown"))
    return error_response(
        request,
        status_code=500,
        code="internal_error",
        message="An unexpected error occurred.",
    )


@app.get("/health", tags=["health"])
async def liveness(verbose: bool = Query(default=False)) -> dict[str, object]:
    """Process-only health check; it does not claim database readiness."""
    payload: dict[str, object] = {"status": "ok", "service": "parakh-api", "version": API_VERSION}
    if verbose:
        payload["checks"] = {"process": "ok"}
    return payload


@app.get(
    "/health/ready",
    tags=["health"],
    responses={503: {"model": ErrorResponse, "description": "A required dependency is unavailable."}},
)
async def readiness() -> dict[str, object]:
    """Check configured dependencies without exposing connection details."""
    settings = Settings.from_environment()
    if settings.database_url is None:
        raise ApiError(
            status_code=503,
            code="database_not_configured",
            message="The service is not ready because its database is not configured.",
        )
    try:
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        engine.dispose()
    except (SQLAlchemyError, ModuleNotFoundError):
        raise ApiError(
            status_code=503,
            code="database_unavailable",
            message="The service is not ready because its database is unavailable.",
        ) from None
    return {"status": "ready", "service": "parakh-api", "checks": {"database": "ok"}}
