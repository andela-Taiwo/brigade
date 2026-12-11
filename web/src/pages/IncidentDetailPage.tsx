import { useState } from "react";
import { useParams } from "react-router-dom";

import { api } from "../api/client";
import { useAction, useResource } from "../api/hooks";
import type { Incident, Vehicle } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice, Field, Loading, PageHeader, StatusBadge } from "../components/ui";
import { clock, label, needs } from "../format";
import { useReference } from "../reference";

const LIVE = new Set(["open", "dispatched", "on_scene"]);

/** Engines a dispatcher may send: free, and serving the incident's region (home or on loan). */
export function eligibleVehicles(
  vehicles: Vehicle[],
  regionOfStation: (stationId: number) => number | undefined,
  incidentRegion: number,
): Vehicle[] {
  return vehicles.filter((vehicle) => {
    if (vehicle.status !== "available") return false;
    const serving = vehicle.on_loan_to_region_id ?? regionOfStation(vehicle.station_id);
    return serving === incidentRegion;
  });
}

export function IncidentDetailPage() {
  const { id } = useParams();
  const incidentId = Number(id);
  const { can, inScope } = useAuth();
  const { stations, stationName, regionName } = useReference();
  const action = useAction();
  const [vehicleId, setVehicleId] = useState<number | "">("");

  const incident = useResource(() => api.get<Incident>(`/api/incidents/${incidentId}`), `incident-${incidentId}`);
  const vehicles = useResource(() => api.get<Vehicle[]>("/api/vehicles", { status: "available" }), `free-${incidentId}`);

  if (incident.error) return <ErrorNotice message={incident.error} />;
  if (!incident.data) return <Loading />;
  const current = incident.data;
  const live = LIVE.has(current.status);
  const mayAct = can("incidents:dispatch") && inScope(current.region_id);
  const regionOf = (stationId: number) => stations.find((s) => s.id === stationId)?.region_id;
  const eligible = eligibleVehicles(vehicles.data ?? [], regionOf, current.region_id);
  const onCall = current.assignments.filter((a) => a.released_at === null);

  async function act(path: string, body?: unknown) {
    const ok = await action.run(() => api.post<Incident>(`/api/incidents/${incidentId}/${path}`, body));
    if (ok) {
      incident.reload();
      vehicles.reload();
      setVehicleId("");
    }
  }

  return (
    <section>
      <PageHeader title={current.reference}>
        <StatusBadge status={current.status} />
      </PageHeader>
      <dl className="facts">
        <dt>Call</dt>
        <dd>
          P{current.priority} · {current.call_type}
        </dd>
        <dt>Zone</dt>
        <dd>
          {current.zone} ({regionName(current.region_id)})
        </dd>
        <dt>Reported</dt>
        <dd>{clock(current.reported_at)}</dd>
        <dt>Closed</dt>
        <dd>{clock(current.closed_at)}</dd>
        <dt>Still needs</dt>
        <dd data-testid="shortfall">{live ? needs(current.shortfall) : "—"}</dd>
        {current.notes ? (
          <>
            <dt>Notes</dt>
            <dd>{current.notes}</dd>
          </>
        ) : null}
      </dl>

      <ErrorNotice message={action.error} />

      {live && mayAct ? (
        <div className="card">
          <h2>Dispatch</h2>
          <div className="row">
            <Field label="Engine">
              <select
                value={vehicleId}
                onChange={(event) => setVehicleId(event.target.value ? Number(event.target.value) : "")}
              >
                <option value="">Choose an engine</option>
                {eligible.map((vehicle) => (
                  <option key={vehicle.id} value={vehicle.id}>
                    {vehicle.callsign} · {label(vehicle.type)} · {stationName(vehicle.station_id)}
                    {vehicle.on_loan_to_region_id ? " (on loan)" : ""}
                  </option>
                ))}
              </select>
            </Field>
            <button
              type="button"
              disabled={vehicleId === "" || action.busy}
              onClick={() => void act("assign", { vehicle_id: vehicleId })}
            >
              Assign
            </button>
          </div>
          <p className="muted">
            Engines are chosen by hand. A nearest-engine suggestion arrives with the dispatch
            baseline.
          </p>
          <div className="row">
            {current.status === "dispatched" ? (
              <button type="button" onClick={() => void act("arrive")} disabled={action.busy}>
                Mark on scene
              </button>
            ) : null}
            {current.status !== "open" ? (
              <button type="button" onClick={() => void act("close")} disabled={action.busy}>
                Close incident
              </button>
            ) : null}
            {current.status !== "on_scene" ? (
              <button type="button" className="danger" onClick={() => void act("cancel")} disabled={action.busy}>
                Cancel incident
              </button>
            ) : null}
          </div>
        </div>
      ) : null}

      <h2>Engines</h2>
      {current.assignments.length === 0 ? <p className="muted">No engine assigned yet.</p> : null}
      {current.assignments.length > 0 ? (
        <table>
          <thead>
            <tr>
              <th>Callsign</th>
              <th>Type</th>
              <th>Assigned</th>
              <th>Released</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {current.assignments.map((assignment) => (
              <tr key={assignment.id}>
                <td>{assignment.callsign}</td>
                <td>{label(assignment.vehicle_type)}</td>
                <td>{clock(assignment.assigned_at)}</td>
                <td>{clock(assignment.released_at)}</td>
                <td>
                  {live && mayAct && assignment.released_at === null && onCall.length > 1 ? (
                    <button
                      type="button"
                      className="link"
                      onClick={() => void act("release", { vehicle_id: assignment.vehicle_id })}
                    >
                      Release
                    </button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </section>
  );
}
