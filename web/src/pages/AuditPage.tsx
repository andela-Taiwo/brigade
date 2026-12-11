import { useState } from "react";

import { api } from "../api/client";
import { useResource } from "../api/hooks";
import type { AuditEntry } from "../api/types";
import { Empty, ErrorNotice, Field, Loading, PageHeader } from "../components/ui";
import { clock } from "../format";

const ENTITIES = ["", "incident", "vehicle", "mutual_aid", "user", "zone", "station", "crew", "call_type"];

/** The fields that differ between two snapshots, for a one-line summary. */
export function changedFields(entry: AuditEntry): string[] {
  if (!entry.before || !entry.after) return [];
  const keys = new Set([...Object.keys(entry.before), ...Object.keys(entry.after)]);
  return [...keys]
    .filter((key) => JSON.stringify(entry.before?.[key]) !== JSON.stringify(entry.after?.[key]))
    .sort();
}

export function AuditPage() {
  const [entity, setEntity] = useState("");
  const [beforeId, setBeforeId] = useState<number | undefined>(undefined);
  const page = useResource(
    () => api.get<AuditEntry[]>("/api/audit", { entity: entity || undefined, before_id: beforeId, limit: 50 }),
    `audit-${entity}-${beforeId ?? "top"}`,
  );

  const last = page.data?.[page.data.length - 1];

  return (
    <section>
      <PageHeader title="Audit log" />
      <div className="filters">
        <Field label="What changed">
          <select
            value={entity}
            onChange={(e) => {
              setEntity(e.target.value);
              setBeforeId(undefined);
            }}
          >
            {ENTITIES.map((value) => (
              <option key={value} value={value}>
                {value ? value.replace("_", " ") : "Everything"}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <ErrorNotice message={page.error} />
      {!page.data ? <Loading /> : null}
      {page.data && page.data.length === 0 ? <Empty>Nothing recorded.</Empty> : null}
      {page.data && page.data.length > 0 ? (
        <table>
          <thead>
            <tr>
              <th>When (UTC)</th>
              <th>Who</th>
              <th>Action</th>
              <th>Subject</th>
              <th>Changed</th>
            </tr>
          </thead>
          <tbody>
            {page.data.map((entry) => (
              <tr key={entry.id}>
                <td>{clock(entry.at)}</td>
                <td>{entry.actor_id ?? "system"}</td>
                <td>{entry.action}</td>
                <td>
                  {entry.entity} {entry.entity_id}
                </td>
                <td>{changedFields(entry).join(", ") || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
      <div className="row">
        {beforeId !== undefined ? (
          <button type="button" onClick={() => setBeforeId(undefined)}>
            Newest
          </button>
        ) : null}
        {last && page.data?.length === 50 ? (
          <button type="button" onClick={() => setBeforeId(last.id)}>
            Older
          </button>
        ) : null}
      </div>
    </section>
  );
}
