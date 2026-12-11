import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { AidRequest, AuditEntry, Incident, Vehicle, ZoneCover } from "../api/types";
import { authAs, fakeApi, renderPage, userWith } from "../test/render";
import { AidPage } from "./AidPage";
import { AuditPage, changedFields } from "./AuditPage";
import { CoverageMap, projection, zoneTone } from "./CoveragePage";
import { ErlangPage } from "./ErlangPage";
import { eligibleVehicles, IncidentDetailPage } from "./IncidentDetailPage";
import { LoginPage } from "./LoginPage";

const vehicle = (over: Partial<Vehicle>): Vehicle => ({
  id: 1,
  callsign: "ARD01P1",
  type: "pump",
  station_id: 1,
  status: "available",
  on_loan_to_region_id: null,
  ...over,
});

const incident: Incident = {
  id: 4,
  reference: "INC-20260302-0001",
  call_type_id: 1,
  call_type: "Dwelling fire",
  priority: 1,
  zone_id: 1,
  zone: "Ashby Cross",
  region_id: 1,
  status: "dispatched",
  reported_at: "2026-03-02T09:00:00",
  closed_at: null,
  notes: "",
  assignments: [
    {
      id: 1,
      vehicle_id: 1,
      callsign: "ARD01P1",
      vehicle_type: "pump",
      assigned_at: "2026-03-02T09:01:00",
      released_at: null,
    },
  ],
  shortfall: ["pump"],
};

describe("eligibleVehicles", () => {
  const regionOf = (stationId: number) => (stationId === 1 ? 1 : 2);

  it("offers free engines that serve the incident's region", () => {
    const list = [
      vehicle({ id: 1 }),
      vehicle({ id: 2, status: "dispatched" }),
      vehicle({ id: 3, station_id: 2 }),
      vehicle({ id: 4, station_id: 2, on_loan_to_region_id: 1 }),
      vehicle({ id: 5, station_id: 1, on_loan_to_region_id: 2 }),
    ];

    expect(eligibleVehicles(list, regionOf, 1).map((v) => v.id)).toEqual([1, 4]);
  });
});

describe("IncidentDetailPage", () => {
  it("shows what the call still needs and lets a dispatcher in the region act", async () => {
    fakeApi({ "GET /api/incidents/4": incident, "GET /api/vehicles": [vehicle({ id: 9, callsign: "ARD01P2" })] });

    renderPage(<IncidentDetailPage />, { user: userWith("dispatcher", 1), path: "/incidents/4", route: "/incidents/:id" });

    expect(await screen.findByTestId("shortfall")).toHaveTextContent("1 × Pump");
    expect(await screen.findByRole("option", { name: /ARD01P2/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Mark on scene" })).toBeInTheDocument();
  });

  it("hides dispatch from a dispatcher in another region", async () => {
    fakeApi({ "GET /api/incidents/4": incident, "GET /api/vehicles": [] });

    renderPage(<IncidentDetailPage />, { user: userWith("dispatcher", 2), path: "/incidents/4", route: "/incidents/:id" });

    expect(await screen.findByText("INC-20260302-0001")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Assign" })).not.toBeInTheDocument();
  });

  it("assigns the chosen engine and reloads", async () => {
    let assigned: unknown = null;
    fakeApi({
      "GET /api/incidents/4": incident,
      "GET /api/vehicles": [vehicle({ id: 9, callsign: "ARD01P2" })],
      "POST /api/incidents/4/assign": (init: RequestInit | undefined) => {
        assigned = JSON.parse(String(init?.body));
        return { body: incident };
      },
    });
    renderPage(<IncidentDetailPage />, { user: userWith("dispatcher", 1), path: "/incidents/4", route: "/incidents/:id" });

    await userEvent.selectOptions(await screen.findByRole("combobox"), "9");
    await userEvent.click(screen.getByRole("button", { name: "Assign" }));

    await waitFor(() => expect(assigned).toEqual({ vehicle_id: 9 }));
  });
});

describe("LoginPage", () => {
  it("signs in with what was typed", async () => {
    const auth = authAs(null);
    renderPage(<LoginPage />, { user: null, path: "/login", route: "/login", auth });

    await userEvent.type(screen.getByLabelText("Email"), "viewer@brigade.example");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(auth.signIn).toHaveBeenCalledWith("viewer@brigade.example", "correct-horse-battery");
  });

  it("shows the server's reason when sign-in fails", async () => {
    const auth = authAs(null);
    vi.mocked(auth.signIn).mockRejectedValueOnce(new Error("email or password is wrong"));
    renderPage(<LoginPage />, { user: null, path: "/login", route: "/login", auth });

    await userEvent.type(screen.getByLabelText("Email"), "viewer@brigade.example");
    await userEvent.type(screen.getByLabelText("Password"), "nope");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("email or password is wrong");
  });
});

describe("Coverage map", () => {
  const zone = (over: Partial<ZoneCover>): ZoneCover => ({
    id: 1,
    code: "Z01",
    name: "Ashby",
    region_id: 1,
    x_km: 0,
    y_km: 0,
    demand: 100,
    stations_in_reach: 1,
    ...over,
  });

  it("puts north at the top and keeps the aspect ratio", () => {
    const project = projection([
      { x_km: 0, y_km: 0 },
      { x_km: 10, y_km: 20 },
    ]);

    const low = project({ x_km: 0, y_km: 0 });
    const high = project({ x_km: 0, y_km: 20 });
    const right = project({ x_km: 10, y_km: 0 });
    expect(high.y).toBeLessThan(low.y);
    expect(right.x - low.x).toBeCloseTo((low.y - high.y) / 2);
  });

  it("colours zones by how many stations reach them", () => {
    expect(zoneTone(zone({ stations_in_reach: 0 }))).toBe("uncovered");
    expect(zoneTone(zone({ stations_in_reach: 1 }))).toBe("single");
    expect(zoneTone(zone({ stations_in_reach: 3 }))).toBe("backup");
  });

  it("draws one circle per zone and one square per station", () => {
    const { container } = renderPage(
      <CoverageMap
        zones={[zone({ id: 1 }), zone({ id: 2, code: "Z02", x_km: 5, stations_in_reach: 0 })]}
        stations={[{ id: 1, code: "S01", name: "A", region_id: 1, x_km: 1, y_km: 1, free_pumps: 0 }]}
      />,
      { user: userWith("viewer") },
    );

    expect(container.querySelectorAll("circle")).toHaveLength(2);
    expect(container.querySelectorAll("circle.zone-uncovered")).toHaveLength(1);
    expect(container.querySelectorAll("rect.station-empty")).toHaveLength(1);
  });
});

describe("ErlangPage", () => {
  it("shows Erlang B and C from the server", async () => {
    fakeApi({
      "POST /api/erlang": {
        load_erlangs: 1.5,
        loss_probability: 0.1343,
        wait_probability: 0.2368,
        mean_wait_min: 7.1,
        engines_for_target: 4,
        stable: true,
      },
    });
    renderPage(<ErlangPage />, { user: userWith("viewer") });

    await userEvent.click(screen.getByRole("button", { name: "Calculate" }));

    const results = await screen.findByLabelText("Erlang results");
    expect(within(results).getByText("13.4%")).toBeInTheDocument();
    expect(within(results).getByText("23.7%")).toBeInTheDocument();
    expect(within(results).getByText("1.50 erlangs")).toBeInTheDocument();
  });

  it("says when the load cannot be served", async () => {
    fakeApi({
      "POST /api/erlang": {
        load_erlangs: 10,
        loss_probability: 0.7,
        wait_probability: null,
        mean_wait_min: null,
        engines_for_target: 14,
        stable: false,
      },
    });
    renderPage(<ErlangPage />, { user: userWith("viewer") });

    await userEvent.click(screen.getByRole("button", { name: "Calculate" }));

    expect(await screen.findByText(/grows without limit/)).toBeInTheDocument();
  });
});

describe("AidPage", () => {
  const request: AidRequest = {
    id: 3,
    requesting_region_id: 1,
    lending_region_id: 2,
    vehicle_type: "pump",
    count: 1,
    reason: "flooding",
    status: "pending",
    requested_by_id: 11,
    requested_at: "2026-03-02T09:00:00",
    decided_by_id: null,
    decided_at: null,
    decision_note: "",
    vehicle_ids: [],
  };

  it("lets the lending region's commander decide", async () => {
    fakeApi({ "GET /api/aid": [request] });
    renderPage(<AidPage />, { user: userWith("commander", 2, 12) });

    expect(await screen.findByRole("button", { name: "Decide" })).toBeInTheDocument();
  });

  it("does not let the requester decide their own request", async () => {
    fakeApi({ "GET /api/aid": [request] });
    renderPage(<AidPage />, { user: userWith("coordinator", null, 11) });

    expect(await screen.findByText(/flooding/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Decide" })).not.toBeInTheDocument();
  });

  it("lets the requesting region withdraw a pending request", async () => {
    fakeApi({ "GET /api/aid": [request] });
    renderPage(<AidPage />, { user: userWith("commander", 1, 11) });

    expect(await screen.findByRole("button", { name: "Withdraw" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Decide" })).not.toBeInTheDocument();
  });
});

describe("AuditPage", () => {
  const entry: AuditEntry = {
    id: 1,
    at: "2026-03-02T09:00:00",
    actor_id: 1,
    action: "zone.update",
    entity: "zone",
    entity_id: "1",
    before: { demand: 100, name: "Ashby" },
    after: { demand: 250, name: "Ashby" },
  };

  it("names only the fields that changed", () => {
    expect(changedFields(entry)).toEqual(["demand"]);
    expect(changedFields({ ...entry, before: null })).toEqual([]);
  });

  it("lists entries newest first from the server", async () => {
    fakeApi({ "GET /api/audit": [entry] });
    renderPage(<AuditPage />, { user: userWith("admin") });

    expect(await screen.findByText("zone.update")).toBeInTheDocument();
    expect(screen.getByText("demand")).toBeInTheDocument();
  });
});
