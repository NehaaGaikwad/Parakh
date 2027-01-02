"""Parakh FastAPI application."""

from __future__ import annotations

from decimal import Decimal

import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from dataclasses import replace
from fastapi import Depends, FastAPI, File, Path, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import Settings
from .bundled_catalogue import load_bundled_catalogue
from .catalogue import CatalogueProvider, CatalogueUnavailableError, DiscoveryProduct, IndiaFirstCatalogueProvider, OpenFoodFactsProvider
from .errors import ApiError, ErrorResponse, error_response
from .diet.api import router as diet_router
from .diet.reminders import run_scheduler
from .privacy.retention import run_maintenance
from .news import NewsService
from .swaps import SwapContext, find_swaps, food_detail
from .intelligence.additive_codes import consolidate
from .intelligence.health import assess, record_basis
from .label_checks import label_check
from .nutrition import MeasurementBasis, parse_amount
from .nutrition_ocr import NutritionOcrError, extract_ingredient_text, extract_nutrition_candidates
from .barcodes import BarcodeValidationError, normalize_barcode
from .persistence.database import session_factory_for
from .review_api import reviewer_router, router as review_router
from .scans_api import router as scans_router
from .storage import build_store
from .auth.deps import AuthContext, require_auth
from .auth.ratelimit import RateLimiter
from .auth.router import router as auth_router

logger = logging.getLogger("parakh.api")
API_VERSION = "0.1.0"
PRIVATE_PATH_PREFIXES = ("/auth", "/admin", "/reviewer", "/extraction-runs", "/extractions", "/scans", "/me", "/media", "/account", "/diet")


async def run_cleanup(factory, store, settings, every_seconds: int = 3600) -> None:
    """Expire old images and finish pending deletions, once at start and then hourly."""
    while True:
        try:
            report = await asyncio.to_thread(run_maintenance, factory, store, settings)
            if report["failures"]:
                logger.warning("maintenance.incomplete failures=%s", report["failures"])
        except Exception:  # one bad run must not stop the next
            logger.exception("maintenance.failed")
        await asyncio.sleep(every_seconds)


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("api.starting version=%s", API_VERSION)
    if settings.database_url:
        app.state.session_factory = session_factory_for(settings.database_url)
    app.state.object_store = build_store(settings, getattr(app.state, "session_factory", None))
    scheduler = None
    if settings.database_url and os.getenv("PARAKH_DIET_SCHEDULER", "1") != "0":
        scheduler = asyncio.create_task(run_scheduler(app.state.session_factory))
    # A host's cron job cannot reach this service's disk, so photo clean-up runs here.
    cleaner = None
    if settings.database_url and settings.environment == "production":
        cleaner = asyncio.create_task(run_cleanup(app.state.session_factory, app.state.object_store, settings))
    yield
    for task in (scheduler, cleaner):
        if task:
            task.cancel()
    logger.info("api.stopping")


app = FastAPI(
    title="Parakh API",
    version=API_VERSION,
    description="Evidence-backed food-label intelligence API for Indian packaged foods.",
    lifespan=lifespan,
)
settings = Settings.from_environment()
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.web_origins),
    allow_credentials=True,  # the session cookie; origins above are an explicit allow-list, never "*"
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Accept", "Content-Type", "X-Request-ID", "X-CSRF-Token"],
    expose_headers=["X-Request-ID"],
)
app.state.settings = settings
app.state.rate_limiter = RateLimiter()
app.state.catalogue_provider = IndiaFirstCatalogueProvider(load_bundled_catalogue(), OpenFoodFactsProvider(base_url=settings.off_base_url, username=settings.off_username, password=settings.off_password, user_agent=settings.off_user_agent, timeout=settings.off_timeout))
app.state.news = NewsService()
app.include_router(auth_router)
app.include_router(review_router)
app.include_router(reviewer_router)
app.include_router(scans_router)
app.include_router(diet_router)


def catalogue_provider(request: Request) -> CatalogueProvider:
    return request.app.state.catalogue_provider


def _size(amount: tuple[Decimal, str] | None) -> dict[str, object] | None:
    return None if amount is None else {"value": float(amount[0]), "unit": amount[1]}


def _valid_barcode(barcode: str | None) -> bool:
    if not barcode or not barcode.isdigit() or len(barcode) not in (8, 12, 13):
        return False
    try:
        normalize_barcode(barcode)
    except BarcodeValidationError:
        return False
    return True


def discovery_payload(product: DiscoveryProduct) -> dict[str, object]:
    """Keep provider provenance attached to every discovery result."""
    basis = record_basis(product.name, product.source_category, product.quantity, product.aisle, product.nutrition)
    unit = "ml" if basis is MeasurementBasis.PER_100_ML else "g"
    confirmed = basis is not MeasurementBasis.UNKNOWN
    observations = tuple(replace(observation, basis=basis) for observation in product.nutrition)
    serving, pack = parse_amount(product.serving_size), parse_amount(product.quantity)
    # A size in the other unit cannot be used: converting g to ml would need the density.
    serving = serving if serving and confirmed and serving[1] == unit else None
    pack = pack if pack and confirmed and pack[1] == unit else None
    return {
        "nutrition_unit": unit,
        "basis_confirmed": confirmed,
        "serving_amount": _size(serving),
        "pack_amount": _size(pack),
        "name": product.name,
        "barcode": product.barcode,
        "brand": product.brand,
        "source_category": product.source_category,
        "review_state": "not_evaluated",
        "catalogue_tier": product.catalogue_tier,
        "ingredients": list(product.ingredients),
        "allergens": list(product.allergens),
        "image_url": product.image_url,
        "thumbnail_url": product.thumbnail_url,
        "ingredients_image_url": product.ingredients_image_url,
        "nutrition_image_url": product.nutrition_image_url,
        "quantity": product.quantity,
        "serving_size": product.serving_size,
        "additives": list(consolidate(product.additives)),
        "additives_listed": list(product.additives),
        "barcode_valid": _valid_barcode(product.barcode),
        "label_check": label_check(product.barcode),
        "aisle": product.aisle,
        "health": assess(
            name=product.name, category=product.source_category, quantity=product.quantity,
            ingredients=product.ingredients, additives=product.additives,
            nutrients={observation.nutrient_id: observation.value for observation in product.nutrition if observation.usable},
            unit=unit, serving=serving[0] if serving else None, basis_confirmed=confirmed,
        ),
        "nutrition": {observation.original_field: float(observation.value) for observation in product.nutrition if observation.original_field and observation.value is not None},
        "nutrition_observations": [observation.payload() for observation in observations],
        "source": {
            "kind": "catalogue_provider",
            "provider": "open_food_facts",
            "provider_product_id": product.provider_product_id,
            "locator": product.source_locator,
            "title": product.source_title,
            "retrieved_at": product.retrieved_at.isoformat(),
        },
    }


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid4())
    request.state.request_id = request_id[:128]
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith(PRIVATE_PATH_PREFIXES):
        response.headers["Cache-Control"] = "no-store"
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
        # Drop the submitted value ("input") so passwords and other secrets are never echoed back.
        details=[{key: value for key, value in error.items() if key not in {"input", "ctx"}} for error in exc.errors()],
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


@app.get("/insights/news", tags=["insights"])
def latest_news(request: Request) -> dict[str, object]:
    """Publisher headlines about food and labelling; refreshed every few hours."""
    return request.app.state.news.latest()


@app.get("/products/search", tags=["products"])
async def search_products(
    request: Request,
    q: str = Query(min_length=2, max_length=120, description="Product name or brand query."),
    limit: int = Query(default=8, ge=1, le=48),
) -> dict[str, object]:
    """Discover catalogue records; results are not verified food-label facts."""
    try:
        products = await catalogue_provider(request).search(q.strip(), limit=limit)
    except CatalogueUnavailableError as exc:
        raise ApiError(status_code=503, code="catalogue_unavailable", message=str(exc)) from exc
    return {"query": q.strip(), "results": [discovery_payload(product) for product in products]}


@app.get("/products", tags=["products"])
async def browse_products(
    q: str = Query(default="", max_length=120),
    aisle: str = Query(default="", max_length=40),
    sort: str = Query(default="popular", pattern="^(popular|relevance|name|name_desc|(energy|protein|sugars|sodium)_(asc|desc))$"),
    basis: str = Query(default="", pattern="^(g|ml)?$", description="For nutrient sorts: rank values per 100 g or per 100 ml."),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=24, ge=1, le=48),
) -> dict[str, object]:
    """Page through the bundled India catalogue; no network calls."""
    catalogue = load_bundled_catalogue()
    basis = basis or ("ml" if aisle == "beverages" else "g")
    offset = (page - 1) * page_size
    total, products = catalogue.browse(q.strip(), aisle=aisle or None, sort=sort, basis=basis, offset=offset, limit=page_size)
    return {
        "total": total, "page": page, "page_size": page_size,
        "results": [discovery_payload(product) for product in products],
        "sort_basis": basis,
        # For a nutrient sort: how many matches had a comparable value. The rest follow them.
        "ranked": catalogue.ranked(q.strip(), aisle=aisle or None, sort=sort, basis=basis),
        "aisle_counts": catalogue.aisle_counts(q.strip()),
    }


@app.get("/products/aisles", tags=["products"])
async def list_aisles() -> dict[str, object]:
    catalogue = load_bundled_catalogue()
    return {
        "total": len(catalogue.products),
        "with_image": sum(1 for product in catalogue.products if product.image_url),
        "uncategorised": sum(1 for product in catalogue.products if not product.aisle),
        "aisles": catalogue.aisles(),
    }


@app.get("/products/barcode/{barcode}", tags=["products"])
async def find_product_by_barcode(
    request: Request,
    barcode: str = Path(min_length=3, max_length=64, pattern=r"^[0-9A-Za-z-]+$"),
) -> dict[str, object]:
    """Find a provider record by barcode without claiming label verification."""
    try:
        normalized = normalize_barcode(barcode)
    except BarcodeValidationError as exc:
        raise ApiError(status_code=422, code="invalid_barcode", message=str(exc)) from exc
    try:
        product = await catalogue_provider(request).find_by_barcode(normalized)
    except CatalogueUnavailableError as exc:
        raise ApiError(status_code=503, code="catalogue_unavailable", message=str(exc)) from exc
    if product is None:
        raise ApiError(status_code=404, code="product_not_found", message="No catalogue product was found for this barcode.")
    return discovery_payload(product)


@app.get("/products/barcode/{barcode}/swaps", tags=["products"])
async def smart_swaps(
    request: Request,
    barcode: str = Path(min_length=3, max_length=64, pattern=r"^[0-9A-Za-z-]+$"),
    avoid: str | None = Query(default=None, max_length=120, pattern=r"^[a-z,]*$"),
    diet: str | None = Query(default=None, pattern=r"^(vegan|vegetarian|eggetarian|nonvegetarian)$"),
    occasion: str | None = Query(default=None, pattern=r"^[a-z]{0,20}$"),
    seen: str | None = Query(default=None, max_length=1500, pattern=r"^[0-9A-Za-z,-]*$"),
) -> dict[str, object]:
    """Substitutes for a product: packaged ones and simple foods, without any it should avoid."""
    try:
        product = await catalogue_provider(request).find_by_barcode(normalize_barcode(barcode))
    except BarcodeValidationError as exc:
        raise ApiError(status_code=422, code="invalid_barcode", message=str(exc)) from exc
    except CatalogueUnavailableError as exc:
        raise ApiError(status_code=503, code="catalogue_unavailable", message=str(exc)) from exc
    if product is None:
        raise ApiError(status_code=404, code="product_not_found", message="No catalogue product was found for this barcode.")
    context = SwapContext(avoid=frozenset((avoid or "").split(",")), diet=diet, occasion=occasion, seen=frozenset(filter(None, (seen or "").split(","))))
    result = find_swaps(load_bundled_catalogue(), product, context=context)
    for group in result["groups"]:
        group["cards"] = [{**card, "product": discovery_payload(card["product"])} if card["kind"] == "product" else card for card in group["cards"]]
    return result


@app.get("/foods/{food_id}", tags=["products"])
async def food(food_id: str = Path(max_length=60, pattern=r"^[a-z0-9-]+$")) -> dict[str, object]:
    """One food from the alternatives library, with its ingredients and sources."""
    found = food_detail(food_id)
    if not found:
        raise ApiError(status_code=404, code="food_not_found", message="That food is not in our library.")
    return found


def enforce_ocr_limit(request: Request, context: AuthContext) -> None:
    """OCR is the most expensive operation; bound it per signed-in user."""
    if not request.app.state.rate_limiter.allow(f"ocr:{context.user.id}", limit=request.app.state.settings.ocr_rate_limit):
        raise ApiError(status_code=429, code="rate_limited", message="Too many label scans. Wait a minute and try again.")


@app.post("/extractions/nutrition", tags=["extractions"])
async def extract_nutrition(request: Request, image: UploadFile = File(...), context: AuthContext = Depends(require_auth)) -> dict[str, object]:
    """Return OCR candidates only; clients must present them for review."""
    enforce_ocr_limit(request, context)
    try:
        return await extract_nutrition_candidates(image)
    except NutritionOcrError as exc:
        raise ApiError(status_code=exc.status_code, code=exc.code, message=str(exc)) from exc


@app.post("/extractions/ingredients", tags=["extractions"])
async def extract_ingredients(request: Request, image: UploadFile = File(...), context: AuthContext = Depends(require_auth)) -> dict[str, object]:
    """Return unreviewed OCR text/tokens from a label image."""
    enforce_ocr_limit(request, context)
    try:
        return await extract_ingredient_text(image)
    except NutritionOcrError as exc:
        raise ApiError(status_code=exc.status_code, code=exc.code, message=str(exc)) from exc
