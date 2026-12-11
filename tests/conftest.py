"""Shared fixtures: a seeded database per test, a controllable clock, and signed-in clients."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from brigade.api.app import create_app
from brigade.config import Settings
from brigade.db import Base, make_engine, make_sessionmaker
from brigade.models import Region, User
from brigade.seed import seed

PASSWORD = "correct-horse-battery"
START = datetime(2026, 3, 2, 9, 0, 0)


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


@dataclass
class Api:
    """A browser for one user: keeps their cookie and sends their CSRF token on writes."""

    client: TestClient
    csrf: str = ""

    def get(self, url: str, **kwargs: Any) -> Any:
        return self.client.get(url, **kwargs)

    def _write(self, method: str, url: str, **kwargs: Any) -> Any:
        headers = {"X-CSRF-Token": self.csrf, **kwargs.pop("headers", {})}
        return self.client.request(method, url, headers=headers, **kwargs)

    def post(self, url: str, **kwargs: Any) -> Any:
        return self._write("POST", url, **kwargs)

    def put(self, url: str, **kwargs: Any) -> Any:
        return self._write("PUT", url, **kwargs)

    def patch(self, url: str, **kwargs: Any) -> Any:
        return self._write("PATCH", url, **kwargs)

    def delete(self, url: str, **kwargs: Any) -> Any:
        return self._write("DELETE", url, **kwargs)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(database_url=f"sqlite:///{tmp_path / 'brigade.db'}")


@pytest.fixture
def app(settings: Settings, clock: Clock) -> FastAPI:
    engine = make_engine(settings.database_url)
    Base.metadata.create_all(engine)
    factory = make_sessionmaker(engine)
    with factory() as db:
        seed(db, settings, PASSWORD, clock())
        db.commit()
    return create_app(settings, engine=engine, clock=clock)


@pytest.fixture
def db(app: FastAPI) -> Iterator[Session]:
    session: Session = app.state.sessions()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def anon(app: FastAPI) -> Api:
    return Api(TestClient(app))


@pytest.fixture
def login(app: FastAPI) -> Callable[[str], Api]:
    def sign_in(email: str, password: str = PASSWORD) -> Api:
        client = TestClient(app)
        response = client.post("/api/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        return Api(client, response.json()["csrf_token"])

    return sign_in


@pytest.fixture
def admin(login: Callable[[str], Api]) -> Api:
    return login("admin@brigade.example")


@pytest.fixture
def coordinator(login: Callable[[str], Api]) -> Api:
    return login("coordinator@brigade.example")


@pytest.fixture
def viewer(login: Callable[[str], Api]) -> Api:
    return login("viewer@brigade.example")


@pytest.fixture
def ard_dispatcher(login: Callable[[str], Api]) -> Api:
    return login("ard.dispatcher@brigade.example")


@pytest.fixture
def ard_commander(login: Callable[[str], Api]) -> Api:
    return login("ard.commander@brigade.example")


@pytest.fixture
def kel_commander(login: Callable[[str], Api]) -> Api:
    return login("kel.commander@brigade.example")


@pytest.fixture
def kel_dispatcher(login: Callable[[str], Api]) -> Api:
    return login("kel.dispatcher@brigade.example")


@pytest.fixture
def regions(db: Session) -> dict[str, int]:
    return {r.code: r.id for r in db.scalars(select(Region))}


def user_id(db: Session, email: str) -> int:
    user = db.scalar(select(User).where(User.email == email))
    assert user is not None
    return user.id


def first(items: list[dict[str, Any]], **match: Any) -> dict[str, Any]:
    for item in items:
        if all(item.get(key) == value for key, value in match.items()):
            return item
    raise AssertionError(f"nothing matches {match}")
