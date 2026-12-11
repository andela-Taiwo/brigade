"""The FastAPI application. ``create_app`` takes its collaborators so tests can replace them."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import Engine

from brigade.api.routes import aid, auth, incidents, insight, reference, users
from brigade.config import Settings
from brigade.country import CountryError
from brigade.db import make_engine, make_sessionmaker
from brigade.errors import Conflict, Forbidden, Invalid, NotFound


def utc_now() -> datetime:
    """Naive UTC, which is what the database stores."""
    return datetime.now(UTC).replace(tzinfo=None)


def _error(code: int) -> Callable[[Request, Exception], JSONResponse]:
    def handler(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=code, content={"detail": str(exc)})

    return handler


def create_app(
    settings: Settings | None = None,
    *,
    engine: Engine | None = None,
    clock: Callable[[], datetime] = utc_now,
) -> FastAPI:
    settings = settings or Settings()
    engine = engine or make_engine(settings.database_url)

    app = FastAPI(title="Brigade", version="0.2.0")
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessions = make_sessionmaker(engine)
    app.state.clock = clock

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )

    app.add_exception_handler(NotFound, _error(status.HTTP_404_NOT_FOUND))
    app.add_exception_handler(Conflict, _error(status.HTTP_409_CONFLICT))
    app.add_exception_handler(Invalid, _error(status.HTTP_422_UNPROCESSABLE_CONTENT))
    app.add_exception_handler(Forbidden, _error(status.HTTP_403_FORBIDDEN))

    @app.exception_handler(CountryError)
    def _country(_: Request, exc: CountryError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": str(exc), "problems": exc.problems},
        )

    @app.get("/api/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    for module in (auth, users, reference, incidents, aid, insight):
        app.include_router(module.router)
    return app


def app_from_env() -> FastAPI:
    """Entry point for ``uvicorn --factory``."""
    return create_app()
