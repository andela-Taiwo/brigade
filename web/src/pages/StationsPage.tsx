import { useState } from "react";
import type { FormEvent } from "react";

import { api } from "../api/client";
import { useAction, useResource } from "../api/hooks";
import type { Crew, Vehicle, VehicleType } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice, Field, Loading, PageHeader, StatusBadge } from "../components/ui";
import { label, VEHICLE_TYPES } from "../format";
import { useReference } from "../reference";

function AddVehicle({ stationId, onAdded }: { stationId: number; onAdded: () => void }) {
  const [callsign, setCallsign] = useState("");
  const [type, setType] = useState<VehicleType>("pump");
  const action = useAction();

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (await action.run(() => api.post("/api/vehicles", { callsign, type, station_id: stationId }))) {
      setCallsign("");
      onAdded();
    }
  }

  return (
    <form className="row" aria-label="Add a vehicle" onSubmit={(e) => void submit(e)}>
      <Field label="Callsign">
        <input required pattern="[A-Za-z0-9-]{2,16}" value={callsign} onChange={(e) => setCallsign(e.target.value)} />
      </Field>
      <Field label="Type">
        <select value={type} onChange={(e) => setType(e.target.value as VehicleType)}>
          {VEHICLE_TYPES.map((value) => (
            <option key={value} value={value}>
              {label(value)}
            </option>
          ))}
        </select>
      </Field>
      <button type="submit" disabled={action.busy}>
        Add vehicle
      </button>
      <ErrorNotice message={action.error} />
    </form>
  );
}

export function StationsPage() {
  const { can } = useAuth();
  const { stations, regionName, loaded, error } = useReference();
  const [selected, setSelected] = useState<number | null>(null);
  const vehicles = useResource(() => api.get<Vehicle[]>("/api/vehicles"), "station-vehicles");
  const crews = useResource(() => api.get<Crew[]>("/api/crews"), "station-crews");
  const action = useAction();

  async function retire(vehicle: Vehicle) {
    if (await action.run(() => api.delete(`/api/vehicles/${vehicle.id}`))) vehicles.reload();
  }

  if (!loaded) return <Loading />;
  const station = stations.find((s) => s.id === selected);

  return (
    <section>
      <PageHeader title="Stations" />
      <ErrorNotice message={error ?? vehicles.error ?? crews.error ?? action.error} />
      <div className="split">
        <table>
          <thead>
            <tr>
              <th>Code</th>
              <th>Name</th>
              <th>Region</th>
              <th>Vehicles</th>
            </tr>
          </thead>
          <tbody>
            {stations.map((s) => (
              <tr key={s.id} className={s.id === selected ? "selected" : undefined}>
                <td>{s.code}</td>
                <td>
                  <button type="button" className="link" onClick={() => setSelected(s.id)}>
                    {s.name}
                  </button>
                </td>
                <td>{regionName(s.region_id)}</td>
                <td>{(vehicles.data ?? []).filter((v) => v.station_id === s.id).length}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {station ? (
          <div className="card">
            <h2>{station.name}</h2>
            <h3>Vehicles</h3>
            <ul className="plain">
              {(vehicles.data ?? [])
                .filter((v) => v.station_id === station.id)
                .map((v) => (
                  <li key={v.id}>
                    {v.callsign} · {label(v.type)} <StatusBadge status={v.status} />
                    {can("reference:write") && v.status === "available" && !v.on_loan_to_region_id ? (
                      <button type="button" className="link" onClick={() => void retire(v)}>
                        Retire
                      </button>
                    ) : null}
                  </li>
                ))}
            </ul>
            {can("reference:write") ? <AddVehicle stationId={station.id} onAdded={vehicles.reload} /> : null}
            <h3>Crews</h3>
            <ul className="plain">
              {(crews.data ?? [])
                .filter((c) => c.station_id === station.id)
                .map((c) => (
                  <li key={c.id}>
                    {c.name}: {c.size} people, {String(c.shift_start_hour).padStart(2, "0")}:00 for{" "}
                    {c.shift_hours} hours
                  </li>
                ))}
            </ul>
          </div>
        ) : (
          <p className="muted">Choose a station to see its vehicles and crews.</p>
        )}
      </div>
    </section>
  );
}
