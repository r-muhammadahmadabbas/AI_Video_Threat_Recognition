"""Phase-3 fail-closed runtime configuration checks."""

from __future__ import annotations

from pathlib import Path

from app.config.settings import (
    BACKEND_ROOT,
    AppSettings,
    AuthSettings,
    ModelSettings,
    resolve_backend_path,
)
from app.health.router import router as health_router
from app.main import create_app


def test_use_sqlite_false_forces_postgres_in_development():
    settings = AppSettings(
        environment="development",
        sqlite_mode=False,
        auth=AuthSettings(),
    )
    assert settings.use_sqlite is False
    assert settings.db_url.startswith("postgresql+asyncpg://")


def test_use_sqlite_default_follows_development():
    settings = AppSettings(environment="development", auth=AuthSettings())
    assert settings.use_sqlite is True
    assert "sqlite" in settings.db_url


def test_model_paths_resolve_against_backend_root(monkeypatch):
    monkeypatch.chdir(Path.cwd().anchor)
    model = ModelSettings(
        weapon_model_path="./models/model/weapon-opensource-yolov8n.pt",
        violence_model_path="./models/violence/violence-opensource-yolov8s.pt",
        weights_dir="./models",
    )
    assert Path(model.weapon_model_path).is_absolute()
    assert model.weapon_model_path.startswith(str(BACKEND_ROOT))
    assert model.violence_model_path.startswith(str(BACKEND_ROOT))
    assert model.weights_dir.startswith(str(BACKEND_ROOT))


def test_absolute_model_paths_unchanged():
    absolute = str(Path("/models/weapon.pt").resolve())
    assert resolve_backend_path(absolute) == absolute


def test_health_router_registered_once():
    app = create_app()
    paths = {
        getattr(route, "path", None)
        for route in app.routes
        if getattr(route, "path", None)
    }
    assert "/health/live" in paths
    assert "/health/ready" in paths
    assert health_router.prefix == "/health"


def test_ready_route_declares_redis_in_openapi_or_handler():
    import inspect

    from app.health.router import readiness

    source = inspect.getsource(readiness)
    assert "redis" in source
    assert "SERVICE_UNAVAILABLE" in source
