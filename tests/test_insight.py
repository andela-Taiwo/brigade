"""Coverage from the live board, the Erlang calculator, the dashboard and the audit log."""

from __future__ import annotations

from typing import Any

import pytest

from brigade.queueing import erlang_b, erlang_c
from tests.conftest import Api


def _take_off_the_run(commander: Api, region_id: int) -> None:
    for vehicle in commander.get(
        "/api/vehicles", params={"region_id": region_id, "type": "pump"}
    ).json():
        commander.post(f"/api/vehicles/{vehicle['id']}/status", json={"status": "out_of_service"})


def test_coverage_reports_shares_and_gaps(viewer: Api) -> None:
    report = viewer.get("/api/coverage", params={"target_min": 8}).json()

    assert 0 < report["covered_share"] <= 1
    assert report["backup_share"] <= report["covered_share"]
    assert len(report["zones"]) == 50
    assert len(report["stations"]) == 12
    demands = [z["demand"] for z in report["uncovered"]]
    assert demands == sorted(demands, reverse=True), "the busiest gap comes first"


def test_a_longer_target_never_covers_less(viewer: Api) -> None:
    shares = [
        viewer.get("/api/coverage", params={"target_min": t}).json()["covered_share"]
        for t in (4, 8, 15, 30)
    ]

    assert shares == sorted(shares)
    assert shares[-1] == pytest.approx(1.0)


def test_taking_a_regions_pumps_off_the_run_opens_gaps_there(
    viewer: Api, ard_commander: Api, regions: dict[str, int]
) -> None:
    before = viewer.get(
        "/api/coverage", params={"target_min": 30, "region_id": regions["ARD"]}
    ).json()

    _take_off_the_run(ard_commander, regions["ARD"])
    after = viewer.get(
        "/api/coverage", params={"target_min": 30, "region_id": regions["ARD"]}
    ).json()

    assert after["covered_share"] < before["covered_share"]
    assert all(s["free_pumps"] == 0 for s in after["stations"] if s["region_id"] == regions["ARD"])


def test_engines_on_loan_are_not_counted_for_either_region(
    viewer: Api, ard_commander: Api, kel_commander: Api, regions: dict[str, int]
) -> None:
    request = ard_commander.post(
        "/api/aid",
        json={
            "lending_region_id": regions["KEL"],
            "vehicle_type": "pump",
            "count": 1,
            "reason": "storm",
        },
    ).json()
    lent = kel_commander.get(f"/api/aid/{request['id']}/lendable").json()[0]
    before = {s["id"]: s["free_pumps"] for s in viewer.get("/api/coverage").json()["stations"]}

    kel_commander.post(f"/api/aid/{request['id']}/approve", json={"vehicle_ids": [lent["id"]]})

    after = {s["id"]: s["free_pumps"] for s in viewer.get("/api/coverage").json()["stations"]}
    assert after[lent["station_id"]] == before[lent["station_id"]] - 1


@pytest.mark.parametrize(
    ("calls", "minutes", "engines"), [(2.0, 45.0, 3), (6.0, 30.0, 4), (0.5, 60.0, 1)]
)
def test_the_calculator_agrees_with_the_formulas(
    viewer: Api, calls: float, minutes: float, engines: int
) -> None:
    body: dict[str, Any] = viewer.post(
        "/api/erlang",
        json={"calls_per_hour": calls, "mean_service_min": minutes, "engines": engines},
    ).json()

    load = calls * minutes / 60
    assert body["load_erlangs"] == pytest.approx(load)
    assert body["loss_probability"] == pytest.approx(erlang_b(load, engines))
    assert body["wait_probability"] == pytest.approx(erlang_c(load, engines))
    assert body["stable"] is True


def test_an_overloaded_station_has_no_steady_wait(viewer: Api) -> None:
    body = viewer.post(
        "/api/erlang", json={"calls_per_hour": 10, "mean_service_min": 60, "engines": 3}
    ).json()

    assert body["stable"] is False
    assert body["wait_probability"] is None
    assert body["mean_wait_min"] is None
    assert body["engines_for_target"] > 10


def test_the_dashboard_counts_the_live_picture(
    viewer: Api, ard_dispatcher: Api, regions: dict[str, int]
) -> None:
    zone = ard_dispatcher.get("/api/zones", params={"region_id": regions["ARD"]}).json()[0]
    ard_dispatcher.post("/api/incidents", json={"call_type_id": 1, "zone_id": zone["id"]})

    board = viewer.get("/api/dashboard").json()

    assert board["active_incidents"] == 1
    assert sum(board["vehicles_by_status"].values()) == 30
    assert board["pending_aid"] == 0
    assert board["target_min"] == 8


def test_the_audit_log_pages_newest_first(admin: Api) -> None:
    for demand in (10, 20, 30):
        admin.patch("/api/zones/1", json={"demand": demand})

    page = admin.get("/api/audit", params={"entity": "zone", "limit": 2}).json()
    rest = admin.get(
        "/api/audit", params={"entity": "zone", "limit": 2, "before_id": page[-1]["id"]}
    ).json()

    assert [e["after"]["demand"] for e in page] == [30, 20]
    assert [e["after"]["demand"] for e in rest] == [10]
