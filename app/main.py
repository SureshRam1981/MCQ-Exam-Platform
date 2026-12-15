import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.assets import router as assets_router
from app.api.attempts import router as attempts_router
from app.api.auth import router as auth_router
from app.api.drafts import router as drafts_router
from app.api.exams_admin import router as exams_admin_router
from app.api.health import router as health_router
from app.api.imports import router as imports_router
from app.api.users import router as users_router
from app.core.config import get_settings, validate_for_startup
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware

settings = get_settings()
configure_logging(settings.log_level, settings.log_json or settings.is_production)
validate_for_startup(settings)
log = logging.getLogger("gmep")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.bootstrap_admin_email:
        from app.db.session import SessionLocal
        from app.services.auth import bootstrap_admin
        with SessionLocal() as db:
            try:
                bootstrap_admin(db, settings)
            except Exception:  # noqa: BLE001 - e.g. schema not migrated yet
                log.exception("bootstrap admin skipped")
    log.info("started", extra={"environment": settings.environment})
    yield


app = FastAPI(
    title=settings.app_name, version="0.2.0", lifespan=lifespan,
    docs_url="/docs" if settings.enable_docs and not settings.is_production else None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.enable_docs and not settings.is_production else None,
)
register_error_handlers(app)
app.add_middleware(RequestContextMiddleware)
if settings.host_list != ["*"]:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.host_list)


@app.exception_handler(Exception)
async def unhandled(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"error": {
        "code": "INTERNAL_ERROR", "message": "Something went wrong.", "details": {}}})


app.include_router(health_router)
for r in (auth_router, users_router, exams_admin_router, imports_router, drafts_router, attempts_router, assets_router):
    app.include_router(r, prefix="/api/v1")

STATIC = Path(__file__).parent / "static"


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/exam/")


@app.get("/ui", include_in_schema=False)
@app.get("/ui/", include_in_schema=False)
def legacy_ui() -> RedirectResponse:
    return RedirectResponse("/exam/")


app.mount("/shared", StaticFiles(directory=STATIC / "shared"), name="shared")
app.mount("/admin", StaticFiles(directory=STATIC / "admin", html=True), name="admin")
app.mount("/exam", StaticFiles(directory=STATIC / "exam", html=True), name="exam")
