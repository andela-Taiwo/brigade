"""Incidents from logging to close, and the rules a dispatcher cannot break."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import Api, Clock, first


def _zone(api: Api, region_id: int) -> dict[str, Any]:
    zones: list[dict[str, Any]] = api.get("/api/zones", params={"region_id": region_id}).json()
    return zones[0]


def _call_type(api: Api, code: str) -> dict[str, Any]:
    return first(api.get("/api/call-types").json(), code=code)


def _free(api: Api, region_id: int, kind: str = "pump") -> list[dict[str, Any]]:
    vehicles: list[dict[str, Any]] = api.get(
        "/api/vehicles", params={"region_id": region_id, "status": "available", "type": kind}
    ).json()
    return vehicles


def _log(api: Api, region_id: int, code: str = "DWELL") -> dict[str, Any]:
    response = api.post(
        "/api/incidents",
        json={
            "call_type_id": _call_type(api, code)["id"],
            "zone_id": _zone(api, region_id)["id"],
            "notes": "smoke seen from the road",
        },
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def test_a_logged_incident_is_open_with_a_dated_reference_and_its_needs(
    ard_dispatcher: Api, regions: dict[str, int]
) -> None:
    incident = _log(ard_dispatcher, regions["ARD"])

    assert incident["status"] == "open"
    assert incident["reference"] == "INC-20260302-0001"
    assert incident["region_id"] == regions["ARD"]
    assert incident["shortfall"] == ["pump", "pump"]


def test_references_count_up_within_a_day_and_restart_the_next(
    ard_dispatcher: Api, login: Callable[[str], Api], regions: dict[str, int], clock: Clock
) -> None:
    _log(ard_dispatcher, regions["ARD"])
    second = _log(ard_dispatcher, regions["ARD"])
    clock.advance(days=1)
    next_shift = login("ard.dispatcher@brigade.example")  # the old session has expired
    next_day = _log(next_shift, regions["ARD"])

    assert second["reference"].endswith("-0002")
    assert next_day["reference"] == "INC-20260303-0001"


def test_assigning_an_engine_dispatches_the_call_and_commits_the_engine(
    ard_dispatcher: Api, regions: dict[str, int]
) -> None:
    incident = _log(ard_dispatcher, regions["ARD"])
    pump = _free(ard_dispatcher, regions["ARD"])[0]

    response = ard_dispatcher.post(
        f"/api/incidents/{incident['id']}/assign", json={"vehicle_id": pump["id"]}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "dispatched"
    assert response.json()["shortfall"] == ["pump"]
    vehicle = first(ard_dispatcher.get("/api/vehicles").json(), id=pump["id"])
    assert vehicle["status"] == "dispatched"


def test_an_engine_cannot_be_on_two_calls(ard_dispatcher: Api, regions: dict[str, int]) -> None:
    one = _log(ard_dispatcher, regions["ARD"])
    two = _log(ard_dispatcher, regions["ARD"])
    pump = _free(ard_dispatcher, regions["ARD"])[0]
    ard_dispatcher.post(f"/api/incidents/{one['id']}/assign", json={"vehicle_id": pump["id"]})

    again = ard_dispatcher.post(
        f"/api/incidents/{two['id']}/assign", json={"vehicle_id": pump["id"]}
    )

    assert again.status_code == 409
    assert "dispatched" in again.json()["detail"]


def test_an_engine_from_another_region_needs_mutual_aid(
    ard_dispatcher: Api, regions: dict[str, int]
) -> None:
    incident = _log(ard_dispatcher, regions["ARD"])
    kelling_pump = _free(ard_dispatcher, regions["KEL"])[0]

    response = ard_dispatcher.post(
        f"/api/incidents/{incident['id']}/assign", json={"vehicle_id": kelling_pump["id"]}
    )

    assert response.status_code == 409
    assert "mutual aid" in response.json()["detail"]


def test_a_dispatcher_cannot_log_or_dispatch_in_another_region(
    ard_dispatcher: Api, kel_dispatcher: Api, regions: dict[str, int]
) -> None:
    kelling_call = _log(kel_dispatcher, regions["KEL"])
    kelling_zone = _zone(ard_dispatcher, regions["KEL"])

    log = ard_dispatcher.post(
        "/api/incidents", json={"call_type_id": 1, "zone_id": kelling_zone["id"]}
    )
    close = ard_dispatcher.post(f"/api/incidents/{kelling_call['id']}/cancel")

    assert log.status_code == 403
    assert close.status_code == 403


def test_the_coordinator_can_dispatch_anywhere(coordinator: Api, regions: dict[str, int]) -> None:
    incident = _log(coordinator, regions["WRE"])
    pump = _free(coordinator, regions["WRE"])[0]

    response = coordinator.post(
        f"/api/incidents/{incident['id']}/assign", json={"vehicle_id": pump["id"]}
    )

    assert response.status_code == 200


def test_on_scene_moves_every_engine_on_scene(ard_dispatcher: Api, regions: dict[str, int]) -> None:
    incident = _log(ard_dispatcher, regions["ARD"])
    for pump in _free(ard_dispatcher, regions["ARD"])[:2]:
        ard_dispatcher.post(
            f"/api/incidents/{incident['id']}/assign", json={"vehicle_id": pump["id"]}
        )

    response = ard_dispatcher.post(f"/api/incidents/{incident['id']}/arrive")

    assert response.json()["status"] == "on_scene"
    statuses = {
        v["status"]
        for v in ard_dispatcher.get("/api/vehicles").json()
        if v["id"] in {a["vehicle_id"] for a in response.json()["assignments"]}
    }
    assert statuses == {"on_scene"}


def test_an_open_call_cannot_be_marked_on_scene(
    ard_dispatcher: Api, regions: dict[str, int]
) -> None:
    incident = _log(ard_dispatcher, regions["ARD"])

    assert ard_dispatcher.post(f"/api/incidents/{incident['id']}/arrive").status_code == 409


def test_closing_frees_every_engine_and_stamps_the_time(
    ard_dispatcher: Api, regions: dict[str, int], clock: Clock
) -> None:
    incident = _log(ard_dispatcher, regions["ARD"])
    pumps = _free(ard_dispatcher, regions["ARD"])[:2]
    for pump in pumps:
        ard_dispatcher.post(
            f"/api/incidents/{incident['id']}/assign", json={"vehicle_id": pump["id"]}
        )
    clock.advance(minutes=42)

    closed = ard_dispatcher.post(f"/api/incidents/{incident['id']}/close").json()

    assert closed["status"] == "closed"
    assert closed["closed_at"] == "2026-03-02T09:42:00"
    assert all(a["released_at"] is not None for a in closed["assignments"])
    free_ids = {v["id"] for v in _free(ard_dispatcher, regions["ARD"])}
    assert {p["id"] for p in pumps} <= free_ids


def test_a_closed_call_takes_no_more_engines(ard_dispatcher: Api, regions: dict[str, int]) -> None:
    incident = _log(ard_dispatcher, regions["ARD"])
    pump = _free(ard_dispatcher, regions["ARD"])[0]
    ard_dispatcher.post(f"/api/incidents/{incident['id']}/assign", json={"vehicle_id": pump["id"]})
    ard_dispatcher.post(f"/api/incidents/{incident['id']}/close")

    again = ard_dispatcher.post(
        f"/api/incidents/{incident['id']}/assign", json={"vehicle_id": pump["id"]}
    )

    assert again.status_code == 409


def test_an_open_call_can_be_cancelled_but_not_closed(
    ard_dispatcher: Api, regions: dict[str, int]
) -> None:
    incident = _log(ard_dispatcher, regions["ARD"])

    assert ard_dispatcher.post(f"/api/incidents/{incident['id']}/close").status_code == 409
    cancelled = ard_dispatcher.post(f"/api/incidents/{incident['id']}/cancel")
    assert cancelled.json()["status"] == "cancelled"


def test_one_engine_can_be_released_but_not_the_last(
    ard_dispatcher: Api, regions: dict[str, int]
) -> None:
    incident = _log(ard_dispatcher, regions["ARD"])
    pumps = _free(ard_dispatcher, regions["ARD"])[:2]
    for pump in pumps:
        ard_dispatcher.post(
            f"/api/incidents/{incident['id']}/assign", json={"vehicle_id": pump["id"]}
        )

    first_release = ard_dispatcher.post(
        f"/api/incidents/{incident['id']}/release", json={"vehicle_id": pumps[0]["id"]}
    )
    last_release = ard_dispatcher.post(
        f"/api/incidents/{incident['id']}/release", json={"vehicle_id": pumps[1]["id"]}
    )

    assert first_release.status_code == 200
    assert first_release.json()["shortfall"] == ["pump"]
    assert last_release.status_code == 409


def test_the_active_filter_hides_finished_calls(
    ard_dispatcher: Api, regions: dict[str, int]
) -> None:
    live = _log(ard_dispatcher, regions["ARD"])
    done = _log(ard_dispatcher, regions["ARD"])
    ard_dispatcher.post(f"/api/incidents/{done['id']}/cancel")

    active = ard_dispatcher.get("/api/incidents", params={"active": True}).json()

    assert [i["id"] for i in active] == [live["id"]]


def test_commanders_take_free_engines_off_the_run_and_back(
    ard_commander: Api, regions: dict[str, int]
) -> None:
    pump = _free(ard_commander, regions["ARD"])[0]

    off = ard_commander.post(
        f"/api/vehicles/{pump['id']}/status", json={"status": "out_of_service"}
    )
    on = ard_commander.post(f"/api/vehicles/{pump['id']}/status", json={"status": "available"})

    assert off.json()["status"] == "out_of_service"
    assert on.json()["status"] == "available"


def test_an_engine_on_a_call_cannot_be_taken_off_the_run_by_hand(
    ard_commander: Api, regions: dict[str, int]
) -> None:
    incident = _log(ard_commander, regions["ARD"])
    pump = _free(ard_commander, regions["ARD"])[0]
    ard_commander.post(f"/api/incidents/{incident['id']}/assign", json={"vehicle_id": pump["id"]})

    response = ard_commander.post(
        f"/api/vehicles/{pump['id']}/status", json={"status": "out_of_service"}
    )
    on_scene = ard_commander.post(f"/api/vehicles/{pump['id']}/status", json={"status": "on_scene"})

    assert response.status_code == 409
    assert on_scene.status_code in (409, 422)


def test_a_commander_cannot_change_another_regions_engines(
    ard_commander: Api, regions: dict[str, int]
) -> None:
    kelling_pump = _free(ard_commander, regions["KEL"])[0]

    response = ard_commander.post(
        f"/api/vehicles/{kelling_pump['id']}/status", json={"status": "out_of_service"}
    )

    assert response.status_code == 403


def test_every_step_of_an_incident_is_audited(
    ard_dispatcher: Api, coordinator: Api, regions: dict[str, int]
) -> None:
    incident = _log(ard_dispatcher, regions["ARD"])
    pump = _free(ard_dispatcher, regions["ARD"])[0]
    ard_dispatcher.post(f"/api/incidents/{incident['id']}/assign", json={"vehicle_id": pump["id"]})
    ard_dispatcher.post(f"/api/incidents/{incident['id']}/close")

    entries = coordinator.get(
        "/api/audit", params={"entity": "incident", "entity_id": str(incident["id"])}
    ).json()

    actions = [e["action"] for e in reversed(entries)]
    assert actions == [
        "incident.log",
        "incident.assign",
        "incident.dispatched",
        "incident.release",
        "incident.closed",
    ]
