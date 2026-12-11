"""Load the toy country and create demo users: ``python -m brigade.seed``.

The password for every demo user comes from ``SEED_PASSWORD``. The people are made up and the
addresses use the reserved ``example`` domain, so nothing here belongs to anyone.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from brigade import country
from brigade.config import Settings
from brigade.db import make_engine, make_sessionmaker, session_scope
from brigade.models import Region, Role, User
from brigade.security import hash_password


@dataclass(frozen=True)
class DemoUser:
    email: str
    name: str
    role: Role
    region: str | None


DEMO_USERS = (
    DemoUser("admin@brigade.example", "Avery Admin", Role.ADMIN, None),
    DemoUser("coordinator@brigade.example", "Casey Coordinator", Role.COORDINATOR, None),
    DemoUser("viewer@brigade.example", "Vic Viewer", Role.VIEWER, None),
    DemoUser("ard.commander@brigade.example", "Robin Ardmoor", Role.COMMANDER, "ARD"),
    DemoUser("ard.dispatcher@brigade.example", "Sam Ardmoor", Role.DISPATCHER, "ARD"),
    DemoUser("kel.commander@brigade.example", "Jordan Kelling", Role.COMMANDER, "KEL"),
    DemoUser("kel.dispatcher@brigade.example", "Alex Kelling", Role.DISPATCHER, "KEL"),
    DemoUser("wre.commander@brigade.example", "Morgan Wrenfield", Role.COMMANDER, "WRE"),
    DemoUser("wre.dispatcher@brigade.example", "Jamie Wrenfield", Role.DISPATCHER, "WRE"),
)


def seed(db: Session, settings: Settings, password: str, now: datetime) -> dict[str, int]:
    counts = country.load(db, country.read(settings.fixture_path))
    regions = {r.code: r.id for r in db.scalars(select(Region))}
    password_hash = hash_password(password)
    for demo in DEMO_USERS:
        db.add(
            User(
                email=demo.email,
                name=demo.name,
                role=demo.role,
                region_id=regions[demo.region] if demo.region else None,
                password_hash=password_hash,
                created_at=now,
            )
        )
    counts["users"] = len(DEMO_USERS)
    return counts


def main() -> int:
    password = os.environ.get("SEED_PASSWORD", "")
    if not password:
        print("set SEED_PASSWORD (see .env.example) before seeding", file=sys.stderr)
        return 2
    settings = Settings()
    factory = make_sessionmaker(make_engine(settings.database_url))
    try:
        with session_scope(factory) as db:
            counts = seed(db, settings, password, datetime.now(UTC).replace(tzinfo=None))
    except country.CountryError as exc:
        print("\n".join(exc.problems), file=sys.stderr)
        return 1
    print(", ".join(f"{n} {what}" for what, n in counts.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
