import { useState } from "react";
import type { FormEvent } from "react";

import { api } from "../api/client";
import { useAction } from "../api/hooks";
import type { CallType, VehicleType } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice, Field, PageHeader } from "../components/ui";
import { label, needs, VEHICLE_TYPES } from "../format";
import { useReference } from "../reference";

interface Draft {
  id: number | null;
  code: string;
  name: string;
  priority: number;
  required: VehicleType[];
}

const BLANK: Draft = { id: null, code: "", name: "", priority: 3, required: ["pump"] };

export function CallTypeForm({ draft, onSaved }: { draft: Draft; onSaved: () => void }) {
  const [value, setValue] = useState(draft);
  const action = useAction();

  function count(type: VehicleType): number {
    return value.required.filter((t) => t === type).length;
  }

  function setCount(type: VehicleType, n: number) {
    const others = value.required.filter((t) => t !== type);
    setValue({ ...value, required: [...others, ...Array<VehicleType>(Math.max(0, n)).fill(type)] });
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const body = { code: value.code, name: value.name, priority: value.priority, required: value.required };
    const ok = await action.run(() =>
      value.id === null ? api.post("/api/call-types", body) : api.put(`/api/call-types/${value.id}`, body),
    );
    if (ok) onSaved();
  }

  return (
    <form className="card form-grid" aria-label="Call type" onSubmit={(e) => void submit(e)}>
      <h2>{value.id === null ? "New call type" : `Edit ${value.code}`}</h2>
      <ErrorNotice message={action.error} />
      <Field label="Code">
        <input required value={value.code} onChange={(e) => setValue({ ...value, code: e.target.value.toUpperCase() })} />
      </Field>
      <Field label="Name">
        <input required value={value.name} onChange={(e) => setValue({ ...value, name: e.target.value })} />
      </Field>
      <Field label="Priority (1 is most urgent)">
        <input type="number" min={1} max={5} value={value.priority} onChange={(e) => setValue({ ...value, priority: Number(e.target.value) })} />
      </Field>
      {VEHICLE_TYPES.map((type) => (
        <Field key={type} label={`${label(type)}s needed`}>
          <input type="number" min={0} max={8} value={count(type)} onChange={(e) => setCount(type, Number(e.target.value))} />
        </Field>
      ))}
      <button type="submit" disabled={action.busy || value.required.length === 0}>
        Save
      </button>
    </form>
  );
}

export function CallTypesPage() {
  const { can } = useAuth();
  const { callTypes, reload } = useReference();
  const [editing, setEditing] = useState<Draft | null>(null);

  return (
    <section>
      <PageHeader title="Call types">
        {can("reference:write") ? (
          <button type="button" onClick={() => setEditing(BLANK)}>
            New call type
          </button>
        ) : null}
      </PageHeader>
      {editing ? (
        <CallTypeForm
          key={editing.id ?? "new"}
          draft={editing}
          onSaved={() => {
            setEditing(null);
            reload();
          }}
        />
      ) : null}
      <table>
        <thead>
          <tr>
            <th>Priority</th>
            <th>Code</th>
            <th>Name</th>
            <th>Sends</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {callTypes.map((callType: CallType) => (
            <tr key={callType.id}>
              <td>P{callType.priority}</td>
              <td>{callType.code}</td>
              <td>{callType.name}</td>
              <td>{needs(callType.required)}</td>
              <td>
                {can("reference:write") ? (
                  <button type="button" className="link" onClick={() => setEditing({ ...callType })}>
                    Edit
                  </button>
                ) : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
