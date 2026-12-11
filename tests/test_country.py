"""The country loader reports every problem, with a path to each."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy.orm import Session

from brigade.config import Settings
from brigade.country import CountryError, TravelModel, load, read, validate
from brigade.db import Base, make_engine, make_sessionmaker

FIXTURE = Settings().fixture_path


@pytest.fixture
def toy() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(FIXTURE.read_text())
    return data


@pytest.fixture
def empty_db(tmp_path: Path) -> Session:
    engine = make_engine(f"sqlite:///{tmp_path / 'c.db'}")
    Base.metadata.create_all(engine)
    return make_sessionmaker(engine)()


def test_the_toy_country_is_valid(toy: dict[str, Any]) -> None:
    assert validate(toy) == []


def test_every_problem_is_reported_at_once(toy: dict[str, Any]) -> None:
    broken = copy.deepcopy(toy)
    broken["zones"][3]["region"] = "XXX"
    broken["zones"][4]["demand"] = -5
    broken["stations"][0]["vehicles"][0]["type"] = "tank"
    broken["stations"][1]["code"] = broken["stations"][0]["code"]
    broken["call_types"][0]["required"] = []

    problems = validate(broken)

    assert "zones[3].region: unknown region 'XXX'" in problems
    assert "zones[4].demand: must be at least 0" in problems
    assert "stations[0].vehicles[0].type: unknown vehicle type 'tank'" in problems
    assert any(p.startswith("stations[1].code: duplicate code") for p in problems)
    assert "call_types[0].required: must list at least one vehicle type" in problems
    assert len(problems) == 5


def test_callsigns_are_unique_across_stations(toy: dict[str, Any]) -> None:
    broken = copy.deepcopy(toy)
    broken["stations"][5]["vehicles"][0]["callsign"] = broken["stations"][0]["vehicles"][0][
        "callsign"
    ]

    problems = validate(broken)

    assert any("callsign: duplicate code" in p for p in problems)


def test_a_region_without_stations_or_zones_is_reported(toy: dict[str, Any]) -> None:
    broken = copy.deepcopy(toy)
    broken["regions"].append({"code": "EMPTY", "name": "Nowhere"})

    problems = validate(broken)

    assert "regions[EMPTY]: has no zones" in problems
    assert "regions[EMPTY]: has no stations" in problems


def test_non_numbers_and_booleans_are_not_coordinates(toy: dict[str, Any]) -> None:
    broken = copy.deepcopy(toy)
    broken["zones"][0]["x_km"] = "12"
    broken["zones"][1]["y_km"] = True

    problems = validate(broken)

    assert "zones[0].x_km: must be a finite number" in problems
    assert "zones[1].y_km: must be a finite number" in problems


def test_a_file_that_is_not_json_says_where(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text('{"regions": [\n  {"code": "A",}\n]}')

    with pytest.raises(CountryError) as caught:
        read(path)

    assert "line 2" in caught.value.problems[0]


def test_the_root_must_be_an_object() -> None:
    assert validate([1, 2]) == ["(root): must be an object"]


def test_loading_creates_the_full_travel_matrix(empty_db: Session, toy: dict[str, Any]) -> None:
    counts = load(empty_db, toy)

    assert counts == {
        "regions": 3,
        "zones": 50,
        "stations": 12,
        "vehicles": 30,
        "crews": 24,
        "call_types": 7,
    }
    rows = empty_db.execute(Base.metadata.tables["travel_times"].select()).all()
    assert len(rows) == 12 * 50


def test_a_country_cannot_be_loaded_twice(empty_db: Session, toy: dict[str, Any]) -> None:
    load(empty_db, toy)

    with pytest.raises(CountryError, match="problem"):
        load(empty_db, toy)


def test_travel_time_is_turnout_plus_distance_at_road_speed() -> None:
    model = TravelModel(turnout_min=1.5, speed_kmh=48)

    assert model.minutes(0, 0, 0, 0) == 1.5
    assert model.minutes(0, 0, 3, 4) == round(1.5 + 5 / 48 * 60, 1), "rounded to 0.1 minute"


@settings(max_examples=50, deadline=None)
@given(
    a=st.tuples(st.floats(-100, 100), st.floats(-100, 100)),
    b=st.tuples(st.floats(-100, 100), st.floats(-100, 100)),
)
def test_travel_time_is_symmetric_and_never_below_turnout(
    a: tuple[float, float], b: tuple[float, float]
) -> None:
    model = TravelModel(turnout_min=1.5, speed_kmh=48)

    there = model.minutes(*a, *b)

    assert there == model.minutes(*b, *a)
    assert there >= 1.5
