"""Reference data through the API: what admins may change, and what stays consistent."""

from __future__ import annotations

from typing import Any

from tests.conftest import Api, first


def test_the_toy_country_is_served(viewer: Api) -> None:
    assert len(viewer.get("/api/regions").json()) == 3
    assert len(viewer.get("/api/zones").json()) == 50
    assert len(viewer.get("/api/stations").json()) == 12
    assert len(viewer.get("/api/vehicles").json()) == 30
    assert len(viewer.get("/api/crews").json()) == 24


def test_lists_filter_by_region(viewer: Api, regions: dict[str, int]) -> None:
    zones = viewer.get("/api/zones", params={"region_id": regions["WRE"]}).json()
    stations = viewer.get("/api/stations", params={"region_id": regions["WRE"]}).json()

    assert zones
    assert {z["region_id"] for z in zones} == {regions["WRE"]}
    assert {s["region_id"] for s in stations} == {regions["WRE"]}


def test_call_types_come_most_urgent_first(viewer: Api) -> None:
    priorities = [c["priority"] for c in viewer.get("/api/call-types").json()]

    assert priorities == sorted(priorities)


def test_an_admin_edits_zone_demand_and_it_is_audited(admin: Api) -> None:
    zone = admin.get("/api/zones").json()[0]

    response = admin.patch(f"/api/zones/{zone['id']}", json={"demand": 999})

    assert response.json()["demand"] == 999
    entry = admin.get("/api/audit", params={"entity": "zone"}).json()[0]
    assert entry["before"]["demand"] == zone["demand"]
    assert entry["after"]["demand"] == 999


def test_negative_demand_is_refused(admin: Api) -> None:
    assert admin.patch("/api/zones/1", json={"demand": -1}).status_code == 422


def test_a_new_vehicle_gets_an_upper_case_unique_callsign(admin: Api) -> None:
    created = admin.post(
        "/api/vehicles", json={"callsign": "ard99p1", "type": "pump", "station_id": 1}
    )
    duplicate = admin.post(
        "/api/vehicles", json={"callsign": "ARD99P1", "type": "pump", "station_id": 2}
    )

    assert created.status_code == 201
    assert created.json()["callsign"] == "ARD99P1"
    assert duplicate.status_code == 409


def test_a_vehicle_on_a_call_cannot_be_moved_or_deleted(
    admin: Api, ard_dispatcher: Api, regions: dict[str, int]
) -> None:
    pump: dict[str, Any] = ard_dispatcher.get(
        "/api/vehicles", params={"region_id": regions["ARD"], "type": "pump"}
    ).json()[0]
    zone = ard_dispatcher.get("/api/zones", params={"region_id": regions["ARD"]}).json()[0]
    incident = ard_dispatcher.post(
        "/api/incidents", json={"call_type_id": 1, "zone_id": zone["id"]}
    ).json()
    ard_dispatcher.post(f"/api/incidents/{incident['id']}/assign", json={"vehicle_id": pump["id"]})

    move = admin.post(f"/api/vehicles/{pump['id']}/move", json={"station_id": 2})
    delete = admin.delete(f"/api/vehicles/{pump['id']}")

    assert move.status_code == 409
    assert delete.status_code == 409


def test_a_vehicle_with_history_is_kept_not_deleted(
    admin: Api, ard_dispatcher: Api, regions: dict[str, int]
) -> None:
    pump = ard_dispatcher.get(
        "/api/vehicles", params={"region_id": regions["ARD"], "type": "pump"}
    ).json()[0]
    zone = ard_dispatcher.get("/api/zones", params={"region_id": regions["ARD"]}).json()[0]
    incident = ard_dispatcher.post(
        "/api/incidents", json={"call_type_id": 1, "zone_id": zone["id"]}
    ).json()
    ard_dispatcher.post(f"/api/incidents/{incident['id']}/assign", json={"vehicle_id": pump["id"]})
    ard_dispatcher.post(f"/api/incidents/{incident['id']}/close")

    response = admin.delete(f"/api/vehicles/{pump['id']}")

    assert response.status_code == 409
    assert "out of service" in response.json()["detail"]


def test_a_fresh_vehicle_can_be_moved_and_deleted(admin: Api) -> None:
    vehicle = admin.post(
        "/api/vehicles", json={"callsign": "SPARE1", "type": "rescue", "station_id": 1}
    ).json()

    moved = admin.post(f"/api/vehicles/{vehicle['id']}/move", json={"station_id": 5})
    deleted = admin.delete(f"/api/vehicles/{vehicle['id']}")

    assert moved.json()["station_id"] == 5
    assert deleted.status_code == 204
    assert all(v["id"] != vehicle["id"] for v in admin.get("/api/vehicles").json())


def test_crews_are_created_updated_and_deleted(admin: Api) -> None:
    created = admin.post(
        "/api/crews",
        json={
            "station_id": 1,
            "name": "Green Watch",
            "size": 4,
            "shift_start_hour": 14,
            "shift_hours": 10,
        },
    )
    assert created.status_code == 201
    crew_id = created.json()["id"]

    updated = admin.put(
        f"/api/crews/{crew_id}",
        json={
            "station_id": 1,
            "name": "Green Watch",
            "size": 6,
            "shift_start_hour": 14,
            "shift_hours": 10,
        },
    )
    assert updated.json()["size"] == 6
    assert admin.delete(f"/api/crews/{crew_id}").status_code == 204


def test_two_crews_at_a_station_cannot_share_a_name(admin: Api) -> None:
    response = admin.post(
        "/api/crews",
        json={
            "station_id": 1,
            "name": "Red Watch",
            "size": 4,
            "shift_start_hour": 8,
            "shift_hours": 12,
        },
    )

    assert response.status_code == 409


def test_a_call_type_lists_known_vehicle_types(admin: Api) -> None:
    good = admin.post(
        "/api/call-types",
        json={"code": "CHIMNEY", "name": "Chimney fire", "priority": 3, "required": ["pump"]},
    )
    bad = admin.post(
        "/api/call-types",
        json={"code": "TANK", "name": "x", "priority": 3, "required": ["tank"]},
    )
    clash = admin.post(
        "/api/call-types",
        json={"code": "DWELL", "name": "again", "priority": 1, "required": ["pump"]},
    )

    assert good.status_code == 201
    assert bad.status_code == 422
    assert clash.status_code == 409


def test_a_call_type_update_keeps_its_id(admin: Api) -> None:
    bin_fire = first(admin.get("/api/call-types").json(), code="BIN")

    updated = admin.put(
        f"/api/call-types/{bin_fire['id']}",
        json={"code": "BIN", "name": "Refuse or bin fire", "priority": 5, "required": ["pump"]},
    )

    assert updated.json()["id"] == bin_fire["id"]
    assert updated.json()["priority"] == 5
