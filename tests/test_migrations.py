"""The migrations build the same schema as the models, so neither can drift silently."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext

from brigade.db import Base, make_engine

ROOT = Path(__file__).resolve().parent.parent


def test_upgrading_from_empty_matches_the_models(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", url)

    command.upgrade(config, "head")

    engine = make_engine(url)
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        differences = compare_metadata(context, Base.metadata)
    assert differences == []


def test_downgrading_to_empty_removes_every_table(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'down.db'}"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    command.downgrade(config, "base")

    engine = make_engine(url)
    with engine.connect() as connection:
        tables = connection.exec_driver_sql(
            "select name from sqlite_master where type='table' and name != 'alembic_version'"
        ).all()
    assert tables == []
