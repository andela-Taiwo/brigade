"""Mutual aid: who may ask, who may decide, and what may be lent."""

from __future__ import annotations

from typing import Any

from tests.conftest import Api


def _ask(api: Api, lending: int, kind: str = "pump", count: int = 1) -> Any:
    return api.post(
        "/api/aid",
        json={
            "lending_region_id": lending,
            "vehicle_type": kind,
            "count": count,
            "reason": "flooding across the north of the region",
        },
    )


def _lendable(api: Api, request_id: int) -> list[dict[str, Any]]:
    vehicles: list[dict[str, Any]] = api.get(f"/api/aid/{request_id}/lendable").json()
    return vehicles


def test_a_commander_asks_for_help_for_their_own_region(
    ard_commander: Api, regions: dict[str, int]
) -> None:
    response = _ask(ard_commander, regions["KEL"])

    assert response.status_code == 201
    assert response.json()["requesting_region_id"] == regions["ARD"]
    assert response.json()["status"] == "pending"


def test_a_commander_cannot_ask_on_behalf_of_another_region(
    ard_commander: Api, regions: dict[str, int]
) -> None:
    response = ard_commander.post(
        "/api/aid",
        json={
            "lending_region_id": regions["KEL"],
            "requesting_region_id": regions["WRE"],
            "vehicle_type": "pump",
            "count": 1,
            "reason": "x",
        },
    )

    assert response.status_code == 403


def test_a_region_cannot_lend_to_itself(ard_commander: Api, regions: dict[str, int]) -> None:
    assert _ask(ard_commander, regions["ARD"]).status_code == 422


def test_the_requester_cannot_approve_their_own_request(
    coordinator: Api, regions: dict[str, int]
) -> None:
    request = coordinator.post(
        "/api/aid",
        json={
            "lending_region_id": regions["KEL"],
            "requesting_region_id": regions["ARD"],
            "vehicle_type": "pump",
            "count": 1,
            "reason": "storm damage",
        },
    ).json()
    vehicles = _lendable(coordinator, request["id"])

    response = coordinator.post(
        f"/api/aid/{request['id']}/approve", json={"vehicle_ids": [vehicles[0]["id"]]}
    )

    assert response.status_code == 403


def test_only_the_lending_regions_commander_decides(
    ard_commander: Api, kel_commander: Api, login: Any, regions: dict[str, int]
) -> None:
    request = _ask(ard_commander, regions["KEL"]).json()
    wrenfield = login("wre.commander@brigade.example")

    by_wrenfield = wrenfield.post(f"/api/aid/{request['id']}/refuse", json={"note": "no"})
    by_kelling = kel_commander.post(
        f"/api/aid/{request['id']}/refuse", json={"note": "our own calls are heavy"}
    )

    assert by_wrenfield.status_code == 403
    assert by_kelling.status_code == 200
    assert by_kelling.json()["status"] == "refused"


def test_approval_lends_the_chosen_engines_to_the_requesting_region(
    ard_commander: Api, kel_commander: Api, ard_dispatcher: Api, regions: dict[str, int]
) -> None:
    request = _ask(ard_commander, regions["KEL"]).json()
    chosen = _lendable(kel_commander, request["id"])[0]

    approved = kel_commander.post(
        f"/api/aid/{request['id']}/approve", json={"vehicle_ids": [chosen["id"]], "note": "go"}
    )

    assert approved.status_code == 200
    assert approved.json()["vehicle_ids"] == [chosen["id"]]
    loaned = next(v for v in ard_dispatcher.get("/api/vehicles").json() if v["id"] == chosen["id"])
    assert loaned["on_loan_to_region_id"] == regions["ARD"]

    zone = ard_dispatcher.get("/api/zones", params={"region_id": regions["ARD"]}).json()[0]
    incident = ard_dispatcher.post(
        "/api/incidents", json={"call_type_id": 1, "zone_id": zone["id"]}
    ).json()
    assign = ard_dispatcher.post(
        f"/api/incidents/{incident['id']}/assign", json={"vehicle_id": chosen["id"]}
    )
    assert assign.status_code == 200, "a loaned engine serves the region it is lent to"


def test_a_region_always_keeps_one_engine_of_the_type_back(
    ard_commander: Api, kel_commander: Api, regions: dict[str, int]
) -> None:
    kelling_free = kel_commander.get(
        "/api/vehicles",
        params={"region_id": regions["KEL"], "type": "pump", "status": "available"},
    ).json()
    request = _ask(ard_commander, regions["KEL"], count=1).json()

    lendable = _lendable(kel_commander, request["id"])

    assert len(lendable) == len(kelling_free) - 1


def test_the_last_engine_of_a_type_cannot_be_lent(
    ard_commander: Api, kel_commander: Api, regions: dict[str, int]
) -> None:
    aerial = kel_commander.get(
        "/api/vehicles", params={"region_id": regions["KEL"], "type": "aerial"}
    ).json()
    assert len(aerial) == 1, "the toy country gives each region one aerial"
    request = _ask(ard_commander, regions["KEL"], kind="aerial").json()

    response = kel_commander.post(
        f"/api/aid/{request['id']}/approve", json={"vehicle_ids": [aerial[0]["id"]]}
    )

    assert response.status_code == 409
    assert "keeps one back" in response.json()["detail"]


def test_approval_needs_exactly_the_requested_number(
    ard_commander: Api, kel_commander: Api, regions: dict[str, int]
) -> None:
    request = _ask(ard_commander, regions["KEL"], count=2).json()
    one = _lendable(kel_commander, request["id"])[0]

    response = kel_commander.post(
        f"/api/aid/{request['id']}/approve", json={"vehicle_ids": [one["id"]]}
    )

    assert response.status_code == 422


def test_a_decided_request_cannot_be_decided_again(
    ard_commander: Api, kel_commander: Api, regions: dict[str, int]
) -> None:
    request = _ask(ard_commander, regions["KEL"]).json()
    kel_commander.post(f"/api/aid/{request['id']}/refuse", json={"note": "busy"})

    again = kel_commander.post(f"/api/aid/{request['id']}/refuse", json={"note": "still busy"})

    assert again.status_code == 409


def test_returning_aid_sends_the_engines_home_once_they_are_free(
    ard_commander: Api, kel_commander: Api, regions: dict[str, int]
) -> None:
    request = _ask(ard_commander, regions["KEL"]).json()
    chosen = _lendable(kel_commander, request["id"])[0]
    kel_commander.post(f"/api/aid/{request['id']}/approve", json={"vehicle_ids": [chosen["id"]]})

    zone = ard_commander.get("/api/zones", params={"region_id": regions["ARD"]}).json()[0]
    incident = ard_commander.post(
        "/api/incidents", json={"call_type_id": 1, "zone_id": zone["id"]}
    ).json()
    ard_commander.post(f"/api/incidents/{incident['id']}/assign", json={"vehicle_id": chosen["id"]})

    busy = ard_commander.post(f"/api/aid/{request['id']}/return")
    assert busy.status_code == 409

    ard_commander.post(f"/api/incidents/{incident['id']}/close")
    done = ard_commander.post(f"/api/aid/{request['id']}/return")
    assert done.json()["status"] == "returned"
    vehicle = next(v for v in ard_commander.get("/api/vehicles").json() if v["id"] == chosen["id"])
    assert vehicle["on_loan_to_region_id"] is None


def test_only_the_requesting_region_cancels_a_pending_request(
    ard_commander: Api, kel_commander: Api, regions: dict[str, int]
) -> None:
    request = _ask(ard_commander, regions["KEL"]).json()

    assert kel_commander.post(f"/api/aid/{request['id']}/cancel").status_code == 403
    assert ard_commander.post(f"/api/aid/{request['id']}/cancel").json()["status"] == "cancelled"


def test_a_refusal_needs_a_reason(
    ard_commander: Api, kel_commander: Api, regions: dict[str, int]
) -> None:
    request = _ask(ard_commander, regions["KEL"]).json()

    response = kel_commander.post(f"/api/aid/{request['id']}/refuse", json={"note": "   "})

    assert response.status_code == 422


def test_the_list_can_be_limited_to_a_region(
    ard_commander: Api, coordinator: Api, regions: dict[str, int]
) -> None:
    _ask(ard_commander, regions["KEL"])

    wrenfield = coordinator.get("/api/aid", params={"region_id": regions["WRE"]}).json()
    kelling = coordinator.get("/api/aid", params={"region_id": regions["KEL"]}).json()

    assert wrenfield == []
    assert len(kelling) == 1
