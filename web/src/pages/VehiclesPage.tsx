import { useState } from "react";

import { api } from "../api/client";
import { useAction, useResource } from "../api/hooks";
import type { Vehicle, VehicleStatus, VehicleType } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Empty, ErrorNotice, Field, Loading, PageHeader, StatusBadge } from "../components/ui";
import { label, VEHICLE_STATUSES, VEHICLE_TYPES } from "../format";
import { useReference } from "../reference";

export function VehiclesPage() {
  const { can, inScope } = useAuth();
  const { regions, stations, stationName, regionName } = useReference();
  const [regionId, setRegionId] = useState<number | "">("");
  const [status, setStatus] = useState<VehicleStatus | "">("");
  const [type, setType] = useState<VehicleType | "">("");
  const action = useAction();

  const list = useResource(
    () =>
      api.get<Vehicle[]>("/api/vehicles", {
        region_id: regionId === "" ? undefined : regionId,
        status: status || undefined,
        type: type || undefined,
      }),
    `vehicles-${regionId}-${status}-${type}`,
  );

  const regionOf = (stationId: number) => stations.find((s) => s.id === stationId)?.region_id ?? -1;

  async function setVehicleStatus(vehicle: Vehicle, next: VehicleStatus) {
    const ok = await action.run(() => api.post(`/api/vehicles/${vehicle.id}/status`, { status: next }));
    if (ok) list.reload();
  }

  return (
    <section>
      <PageHeader title="Vehicles">
        <button type="button" onClick={list.reload}>
          Refresh
        </button>
      </PageHeader>
      <div className="filters">
        <Field label="Region">
          <select value={regionId} onChange={(e) => setRegionId(e.target.value ? Number(e.target.value) : "")}>
            <option value="">All</option>
            {regions.map((region) => (
              <option key={region.id} value={region.id}>
                {region.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Status">
          <select value={status} onChange={(e) => setStatus(e.target.value as VehicleStatus | "")}>
            <option value="">All</option>
            {VEHICLE_STATUSES.map((value) => (
              <option key={value} value={value}>
                {label(value)}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Type">
          <select value={type} onChange={(e) => setType(e.target.value as VehicleType | "")}>
            <option value="">All</option>
            {VEHICLE_TYPES.map((value) => (
              <option key={value} value={value}>
                {label(value)}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <ErrorNotice message={list.error ?? action.error} />
      {list.loading && !list.data ? <Loading /> : null}
      {list.data && list.data.length === 0 ? <Empty>No vehicles match.</Empty> : null}
      {list.data && list.data.length > 0 ? (
        <table>
          <thead>
            <tr>
              <th>Callsign</th>
              <th>Type</th>
              <th>Station</th>
              <th>Serving</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {list.data.map((vehicle) => {
              const serving = vehicle.on_loan_to_region_id ?? regionOf(vehicle.station_id);
              const mayChange = can("vehicles:set_status") && inScope(serving);
              const free = vehicle.status === "available" || vehicle.status === "out_of_service";
              return (
                <tr key={vehicle.id}>
                  <td>{vehicle.callsign}</td>
                  <td>{label(vehicle.type)}</td>
                  <td>{stationName(vehicle.station_id)}</td>
                  <td>
                    {regionName(serving)}
                    {vehicle.on_loan_to_region_id ? " (on loan)" : ""}
                  </td>
                  <td>
                    <StatusBadge status={vehicle.status} />
                  </td>
                  <td>
                    {mayChange && free ? (
                      <button
                        type="button"
                        className="link"
                        disabled={action.busy}
                        onClick={() =>
                          void setVehicleStatus(
                            vehicle,
                            vehicle.status === "available" ? "out_of_service" : "available",
                          )
                        }
                      >
                        {vehicle.status === "available" ? "Take off the run" : "Return to service"}
                      </button>
                    ) : null}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      ) : null}
    </section>
  );
}
