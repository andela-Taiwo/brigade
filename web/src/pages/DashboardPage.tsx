import { Link } from "react-router-dom";

import { api } from "../api/client";
import { useResource } from "../api/hooks";
import type { Dashboard, Incident } from "../api/types";
import { ErrorNotice, Loading, PageHeader, Stat, StatusBadge } from "../components/ui";
import { clock, label, percent, VEHICLE_STATUSES } from "../format";
import { useReference } from "../reference";

export function DashboardPage() {
  const board = useResource(() => api.get<Dashboard>("/api/dashboard"), "dashboard");
  const live = useResource(
    () => api.get<Incident[]>("/api/incidents", { active: true }),
    "dashboard-incidents",
  );
  const { regionName } = useReference();

  return (
    <section>
      <PageHeader title="Dashboard">
        <button
          type="button"
          onClick={() => {
            board.reload();
            live.reload();
          }}
        >
          Refresh
        </button>
      </PageHeader>
      <ErrorNotice message={board.error ?? live.error} />
      {board.data ? (
        <div className="stats">
          <Stat label="Active incidents" value={board.data.active_incidents} />
          <Stat
            label="Demand covered"
            value={percent(board.data.covered_share)}
            hint={`within ${board.data.target_min} minutes`}
          />
          <Stat label="Mutual aid waiting" value={board.data.pending_aid} />
          {VEHICLE_STATUSES.map((status) => (
            <Stat
              key={status}
              label={`Vehicles ${label(status).toLowerCase()}`}
              value={board.data?.vehicles_by_status[status] ?? 0}
            />
          ))}
        </div>
      ) : (
        <Loading />
      )}

      <h2>Live incidents</h2>
      {live.data && live.data.length === 0 ? <p className="muted">No live incidents.</p> : null}
      {live.data && live.data.length > 0 ? (
        <table>
          <thead>
            <tr>
              <th>Reference</th>
              <th>Call</th>
              <th>Zone</th>
              <th>Region</th>
              <th>Reported</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {live.data.map((incident) => (
              <tr key={incident.id}>
                <td>
                  <Link to={`/incidents/${incident.id}`}>{incident.reference}</Link>
                </td>
                <td>{incident.call_type}</td>
                <td>{incident.zone}</td>
                <td>{regionName(incident.region_id)}</td>
                <td>{clock(incident.reported_at)}</td>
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
