import { useState } from "react";
import type { FormEvent } from "react";

import { api } from "../api/client";
import { useAction } from "../api/hooks";
import { useAuth } from "../auth/AuthContext";
import { ErrorNotice, Field, PageHeader } from "../components/ui";
import { label } from "../format";
import { useReference } from "../reference";

export function AccountPage() {
  const { user, permissions, signOut } = useAuth();
  const { regionName } = useReference();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const action = useAction();
  const mismatch = repeat.length > 0 && repeat !== next;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (mismatch) return;
    const ok = await action.run(() => api.post("/api/auth/password", { current, new: next }));
    // The server ends every session after a password change, this one included.
    if (ok) await signOut();
  }

  if (!user) return null;
  return (
    <section>
      <PageHeader title="Your account" />
      <dl className="facts">
        <dt>Name</dt>
        <dd>{user.name}</dd>
        <dt>Email</dt>
        <dd>{user.email}</dd>
        <dt>Role</dt>
        <dd>{label(user.role)}</dd>
        <dt>Region</dt>
        <dd>{regionName(user.region_id)}</dd>
        <dt>You may</dt>
        <dd>{[...permissions].sort().join(", ")}</dd>
      </dl>
      <form className="card form-grid" aria-label="Change password" onSubmit={(e) => void submit(e)}>
        <h2>Change password</h2>
        <ErrorNotice message={action.error ?? (mismatch ? "The new passwords do not match." : null)} />
        <Field label="Current password">
          <input type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} />
        </Field>
        <Field label="New password (12+ characters)">
          <input type="password" autoComplete="new-password" minLength={12} required value={next} onChange={(e) => setNext(e.target.value)} />
        </Field>
        <Field label="New password again">
          <input type="password" autoComplete="new-password" required value={repeat} onChange={(e) => setRepeat(e.target.value)} />
        </Field>
        <button type="submit" disabled={action.busy || mismatch}>
          Change password and sign out
        </button>
      </form>
    </section>
  );
}
