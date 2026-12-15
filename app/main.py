from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.assets import router as assets_router
from app.api.attempts import router as attempts_router
from app.api.drafts import router as drafts_router
from app.api.health import router as health_router
from app.api.imports import router as imports_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0")
register_error_handlers(app)
app.include_router(health_router)
app.include_router(imports_router, prefix="/api/v1")
app.include_router(drafts_router, prefix="/api/v1")
app.include_router(attempts_router, prefix="/api/v1")
app.include_router(assets_router, prefix="/api/v1")


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {"name": settings.app_name, "status": "running"}


@app.get("/ui", include_in_schema=False)
def ui_redirect() -> RedirectResponse:
    return RedirectResponse("/ui/")


app.mount("/ui", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="ui")
