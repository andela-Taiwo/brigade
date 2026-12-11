import { useMemo, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import { useAction, useResource } from "../api/hooks";
import type { Incident, IncidentStatus } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Empty, ErrorNotice, Field, Loading, PageHeader, StatusBadge } from "../components/ui";
import { clock, INCIDENT_STATUSES, label, needs } from "../format";
import { useReference } from "../reference";

export function NewIncidentForm({ onLogged }: { onLogged: (incident: Incident) => void }) {
  const { user } = useAuth();
  const { zones, callTypes, regions } = useReference();
  const [regionId, setRegionId] = useState<number | "">(user?.region_id ?? "");
  const [zoneId, setZoneId] = useState<number | "">("");
  const [callTypeId, setCallTypeId] = useState<number | "">("");
  const [notes, setNotes] = useState("");
  const action = useAction();

  const choosableZones = useMemo(
    () => zones.filter((zone) => regionId === "" || zone.region_id === regionId),
    [zones, regionId],
  );

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (zoneId === "" || callTypeId === "") return;
    let logged: Incident | undefined;
    const ok = await action.run(async () => {
      logged = await api.post<Incident>("/api/incidents", {
        zone_id: zoneId,
        call_type_id: callTypeId,
        notes,
      });
    });
    if (ok && logged) onLogged(logged);
  }

  return (
    <form className="card form-grid" onSubmit={(event) => void submit(event)} aria-label="Log an incident">
      <h2>Log an incident</h2>
      <ErrorNotice message={action.error} />
      {user?.region_id == null ? (
        <Field label="Region">
          <select
            value={regionId}
            onChange={(event) => {
              setRegionId(event.target.value ? Number(event.target.value) : "");
              setZoneId("");
            }}
          >
            <option value="">Any region</option>
            {regions.map((region) => (
              <option key={region.id} value={region.id}>
                {region.name}
              </option>
            ))}
          </select>
        </Field>
      ) : null}
      <Field label="Zone">
        <select
          required
          value={zoneId}
          onChange={(event) => setZoneId(event.target.value ? Number(event.target.value) : "")}
        >
          <option value="">Choose a zone</option>
          {choosableZones.map((zone) => (
            <option key={zone.id} value={zone.id}>
              {zone.code} · {zone.name}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Call type">
        <select
          required
          value={callTypeId}
          onChange={(event) => setCallTypeId(event.target.value ? Number(event.target.value) : "")}
        >
          <option value="">Choose a call type</option>
          {callTypes.map((callType) => (
            <option key={callType.id} value={callType.id}>
              P{callType.priority} · {callType.name} ({needs(callType.required)})
            </option>
          ))}
        </select>
      </Field>
      <Field label="Notes">
        <textarea value={notes} maxLength={500} onChange={(event) => setNotes(event.target.value)} />
      </Field>
      <button type="submit" disabled={action.busy}>
        Log incident
      </button>
    </form>
  );
}

export function IncidentsPage() {
  const { can } = useAuth();
  const { regions, regionName } = useReference();
  const navigate = useNavigate();
  const [status, setStatus] = useState<IncidentStatus | "">("");
  const [regionId, setRegionId] = useState<number | "">("");
  const [showForm, setShowForm] = useState(false);

  const list = useResource(
    () =>
      api.get<Incident[]>("/api/incidents", {
        status: status || undefined,
        region_id: regionId === "" ? undefined : regionId,
      }),
    `incidents-${status}-${regionId}`,
  );

  return (
    <section>
      <PageHeader title="Incidents">
        {can("incidents:log") ? (
          <button type="button" onClick={() => setShowForm((open) => !open)}>
            {showForm ? "Close form" : "Log an incident"}
          </button>
        ) : null}
      </PageHeader>

      {showForm ? (
        <NewIncidentForm onLogged={(incident) => navigate(`/incidents/${incident.id}`)} />
      ) : null}

      <div className="filters">
        <Field label="Status">
          <select
            value={status}
            onChange={(event) => setStatus(event.target.value as IncidentStatus | "")}
          >
            <option value="">All</option>
            {INCIDENT_STATUSES.map((value) => (
              <option key={value} value={value}>
                {label(value)}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Region">
          <select
            value={regionId}
            onChange={(event) => setRegionId(event.target.value ? Number(event.target.value) : "")}
          >
            <option value="">All</option>
            {regions.map((region) => (
              <option key={region.id} value={region.id}>
                {region.name}
              </option>
            ))}
          </select>
        </Field>
      </div>

      <ErrorNotice message={list.error} />
      {list.loading && !list.data ? <Loading /> : null}
      {list.data && list.data.length === 0 ? <Empty>No incidents match.</Empty> : null}
      {list.data && list.data.length > 0 ? (
        <table>
          <thead>
            <tr>
              <th>Reference</th>
              <th>Priority</th>
              <th>Call</th>
              <th>Zone</th>
              <th>Region</th>
              <th>Reported</th>
              <th>Still needs</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {list.data.map((incident) => (
              <tr key={incident.id}>
                <td>
                  <Link to={`/incidents/${incident.id}`}>{incident.reference}</Link>
                </td>
                <td>P{incident.priority}</td>
                <td>{incident.call_type}</td>
                <td>{incident.zone}</td>
                <td>{regionName(incident.region_id)}</td>
                <td>{clock(incident.reported_at)}</td>
                <td>{incident.status === "closed" || incident.status === "cancelled" ? "—" : needs(incident.shortfall)}</td>
                <td>
                  <StatusBadge status={incident.status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </section>
  );
}
