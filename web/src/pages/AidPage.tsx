import { useState } from "react";
import type { FormEvent } from "react";

import { api } from "../api/client";
import { useAction, useResource } from "../api/hooks";
import type { AidRequest, AidStatus, Vehicle, VehicleType } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Empty, ErrorNotice, Field, Loading, PageHeader, StatusBadge } from "../components/ui";
import { clock, label, VEHICLE_TYPES } from "../format";
import { useReference } from "../reference";

export function RequestAidForm({ onSent }: { onSent: () => void }) {
  const { user } = useAuth();
  const { regions } = useReference();
  const [requesting, setRequesting] = useState<number | "">(user?.region_id ?? "");
  const [lending, setLending] = useState<number | "">("");
  const [type, setType] = useState<VehicleType>("pump");
  const [count, setCount] = useState(1);
  const [reason, setReason] = useState("");
  const action = useAction();

  async function submit(event: FormEvent) {
    event.preventDefault();
    const ok = await action.run(() =>
      api.post("/api/aid", {
        lending_region_id: lending,
        requesting_region_id: requesting === "" ? null : requesting,
        vehicle_type: type,
        count,
        reason,
      }),
    );
    if (ok) {
      setReason("");
      onSent();
    }
  }

  return (
    <form className="card form-grid" aria-label="Ask for mutual aid" onSubmit={(e) => void submit(e)}>
      <h2>Ask for help</h2>
      <ErrorNotice message={action.error} />
      {user?.region_id == null ? (
        <Field label="Region needing help">
          <select required value={requesting} onChange={(e) => setRequesting(e.target.value ? Number(e.target.value) : "")}>
            <option value="">Choose</option>
            {regions.map((region) => (
              <option key={region.id} value={region.id}>
                {region.name}
              </option>
            ))}
          </select>
        </Field>
      ) : null}
      <Field label="Ask">
        <select required value={lending} onChange={(e) => setLending(e.target.value ? Number(e.target.value) : "")}>
          <option value="">Choose a region</option>
          {regions
            .filter((region) => region.id !== requesting)
            .map((region) => (
              <option key={region.id} value={region.id}>
                {region.name}
              </option>
            ))}
        </select>
      </Field>
      <Field label="Vehicle type">
        <select value={type} onChange={(e) => setType(e.target.value as VehicleType)}>
          {VEHICLE_TYPES.map((value) => (
            <option key={value} value={value}>
              {label(value)}
            </option>
          ))}
        </select>
      </Field>
      <Field label="How many">
        <input type="number" min={1} max={5} value={count} onChange={(e) => setCount(Number(e.target.value))} />
      </Field>
      <Field label="Reason">
        <textarea required maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />
      </Field>
      <button type="submit" disabled={action.busy}>
        Send request
      </button>
    </form>
  );
}

function Decide({ request, onDone }: { request: AidRequest; onDone: () => void }) {
  const lendable = useResource(
    () => api.get<Vehicle[]>(`/api/aid/${request.id}/lendable`),
    `lendable-${request.id}`,
  );
  const [chosen, setChosen] = useState<number[]>([]);
  const [note, setNote] = useState("");
  const action = useAction();

  function toggle(id: number) {
    setChosen((current) => (current.includes(id) ? current.filter((x) => x !== id) : [...current, id]));
  }

  async function decide(kind: "approve" | "refuse") {
    const body = kind === "approve" ? { vehicle_ids: chosen, note } : { note };
    if (await action.run(() => api.post(`/api/aid/${request.id}/${kind}`, body))) onDone();
  }

  return (
    <div className="decide">
      <ErrorNotice message={action.error ?? lendable.error} />
      {lendable.data && lendable.data.length === 0 ? (
        <p className="muted">Nothing can be lent without leaving the region with none of this type.</p>
      ) : null}
      <fieldset>
        <legend>
          Choose {request.count} {label(request.vehicle_type).toLowerCase()}(s)
        </legend>
        {(lendable.data ?? []).map((vehicle) => (
          <label key={vehicle.id} className="check">
            <input type="checkbox" checked={chosen.includes(vehicle.id)} onChange={() => toggle(vehicle.id)} />
            {vehicle.callsign}
          </label>
        ))}
      </fieldset>
      <Field label="Note">
        <input value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} />
      </Field>
      <div className="row">
        <button type="button" disabled={chosen.length !== request.count || action.busy} onClick={() => void decide("approve")}>
          Approve
        </button>
        <button type="button" className="danger" disabled={!note.trim() || action.busy} onClick={() => void decide("refuse")}>
          Refuse
        </button>
      </div>
    </div>
  );
}

export function AidPage() {
  const { user, can, inScope } = useAuth();
  const { regionName } = useReference();
  const [status, setStatus] = useState<AidStatus | "">("");
  const [asking, setAsking] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  const action = useAction();

  const list = useResource(
    () => api.get<AidRequest[]>("/api/aid", { status: status || undefined }),
    `aid-${status}`,
  );

  function mayDecide(request: AidRequest): boolean {
    if (!can("aid:decide") || !user || user.id === request.requested_by_id) return false;
    return user.region_id === null || user.region_id === request.lending_region_id;
  }

  async function follow(request: AidRequest, step: "cancel" | "return") {
    if (await action.run(() => api.post(`/api/aid/${request.id}/${step}`))) list.reload();
  }

  return (
    <section>
      <PageHeader title="Mutual aid">
        {can("aid:request") ? (
          <button type="button" onClick={() => setAsking((v) => !v)}>
            {asking ? "Close form" : "Ask for help"}
          </button>
        ) : null}
      </PageHeader>
      {asking ? (
        <RequestAidForm
          onSent={() => {
            setAsking(false);
            list.reload();
          }}
        />
      ) : null}
      <div className="filters">
        <Field label="Status">
          <select value={status} onChange={(e) => setStatus(e.target.value as AidStatus | "")}>
            <option value="">All</option>
            {(["pending", "approved", "refused", "cancelled", "returned"] as const).map((value) => (
              <option key={value} value={value}>
                {label(value)}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <ErrorNotice message={list.error ?? action.error} />
      {list.loading && !list.data ? <Loading /> : null}
      {list.data && list.data.length === 0 ? <Empty>No requests.</Empty> : null}
      {(list.data ?? []).map((request) => (
        <article key={request.id} className="card aid">
          <header className="row">
            <strong>
              {regionName(request.requesting_region_id)} asks {regionName(request.lending_region_id)} for{" "}
              {request.count} × {label(request.vehicle_type).toLowerCase()}
            </strong>
            <StatusBadge status={request.status} />
          </header>
          <p>{request.reason}</p>
          <p className="muted">
            Asked {clock(request.requested_at)}
            {request.decided_at ? ` · decided ${clock(request.decided_at)}` : ""}
            {request.decision_note ? ` · “${request.decision_note}”` : ""}
          </p>
          <div className="row">
            {request.status === "pending" && mayDecide(request) ? (
              <button type="button" onClick={() => setOpen(open === request.id ? null : request.id)}>
                {open === request.id ? "Close" : "Decide"}
              </button>
            ) : null}
            {request.status === "pending" && can("aid:request") && inScope(request.requesting_region_id) ? (
              <button type="button" className="link" onClick={() => void follow(request, "cancel")}>
                Withdraw
              </button>
            ) : null}
            {request.status === "approved" && can("aid:request") && inScope(request.requesting_region_id) ? (
              <button type="button" className="link" onClick={() => void follow(request, "return")}>
                Send the engines home
              </button>
            ) : null}
          </div>
          {open === request.id ? (
            <Decide
              request={request}
              onDone={() => {
                setOpen(null);
                list.reload();
              }}
            />
          ) : null}
        </article>
      ))}
    </section>
  );
}
