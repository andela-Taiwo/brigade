import type { ReactNode } from "react";

import type { AidStatus, IncidentStatus, VehicleStatus } from "../api/types";
import { label } from "../format";

type Tone = "good" | "busy" | "warn" | "muted" | "bad";

const TONES: Record<IncidentStatus | VehicleStatus | AidStatus, Tone> = {
  available: "good",
  dispatched: "busy",
  on_scene: "warn",
  out_of_service: "muted",
  open: "bad",
  closed: "muted",
  cancelled: "muted",
  pending: "warn",
  approved: "good",
  refused: "bad",
  returned: "muted",
};

export function StatusBadge({ status }: { status: IncidentStatus | VehicleStatus | AidStatus }) {
  return <span className={`badge badge-${TONES[status]}`}>{label(status)}</span>;
}

export function ErrorNotice({ message }: { message: string | null | undefined }) {
  if (!message) return null;
  return (
    <p className="notice notice-error" role="alert">
      {message}
    </p>
  );
}

export function Loading({ what = "Loading" }: { what?: string }) {
  return (
    <p className="muted" aria-busy="true">
      {what}…
    </p>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="muted empty">{children}</p>;
}

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="page-header">
      <h1>{title}</h1>
      {children ? <div className="page-actions">{children}</div> : null}
    </header>
  );
}

export function Stat({ label: name, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="stat">
      <span className="stat-label">{name}</span>
      <strong className="stat-value">{value}</strong>
      {hint ? <span className="stat-hint">{hint}</span> : null}
    </div>
  );
}

export function Field({ label: name, children }: { label: string; children: ReactNode }) {
  return (
    <label className="field">
      <span>{name}</span>
      {children}
    </label>
  );
}
