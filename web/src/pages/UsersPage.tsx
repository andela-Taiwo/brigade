import { useState } from "react";
import type { FormEvent } from "react";

import { api } from "../api/client";
import { useAction, useResource } from "../api/hooks";
import type { Role, User } from "../api/types";
import { ErrorNotice, Field, Loading, PageHeader } from "../components/ui";
import { label } from "../format";
import { useReference } from "../reference";

export const ROLES: Role[] = ["viewer", "dispatcher", "commander", "coordinator", "admin"];
export const REGIONAL: ReadonlySet<Role> = new Set(["dispatcher", "commander"]);

function NewUser({ onCreated }: { onCreated: () => void }) {
  const { regions } = useReference();
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [role, setRole] = useState<Role>("dispatcher");
  const [regionId, setRegionId] = useState<number | "">("");
  const [password, setPassword] = useState("");
  const action = useAction();
  const regional = REGIONAL.has(role);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const ok = await action.run(() =>
      api.post("/api/users", {
        email,
        name,
        role,
        region_id: regional && regionId !== "" ? regionId : null,
        password,
      }),
    );
    if (ok) onCreated();
  }

  return (
    <form className="card form-grid" aria-label="New user" onSubmit={(e) => void submit(e)}>
      <h2>New user</h2>
      <ErrorNotice message={action.error} />
      <Field label="Email">
        <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
      </Field>
      <Field label="Name">
        <input required value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      <Field label="Role">
        <select value={role} onChange={(e) => setRole(e.target.value as Role)}>
          {ROLES.map((value) => (
            <option key={value} value={value}>
              {label(value)}
            </option>
          ))}
        </select>
      </Field>
      {regional ? (
        <Field label="Region">
          <select required value={regionId} onChange={(e) => setRegionId(e.target.value ? Number(e.target.value) : "")}>
            <option value="">Choose</option>
            {regions.map((region) => (
              <option key={region.id} value={region.id}>
                {region.name}
              </option>
            ))}
          </select>
        </Field>
      ) : null}
      <Field label="First password (12+ characters)">
        <input type="password" minLength={12} required value={password} onChange={(e) => setPassword(e.target.value)} />
      </Field>
      <button type="submit" disabled={action.busy}>
        Create user
      </button>
    </form>
  );
}

function UserRow({ user, onChanged }: { user: User; onChanged: () => void }) {
  const { regions, regionName } = useReference();
  const [role, setRole] = useState<Role>(user.role);
  const [regionId, setRegionId] = useState<number | "">(user.region_id ?? "");
  const [password, setPassword] = useState("");
  const action = useAction();
  const regional = REGIONAL.has(role);
  const changed = role !== user.role || (regionId === "" ? null : regionId) !== user.region_id;

  async function save() {
    const body = regional
      ? { role, region_id: regionId === "" ? null : regionId }
      : { role, clear_region: true };
    if (await action.run(() => api.patch(`/api/users/${user.id}`, body))) onChanged();
  }

  async function toggleActive() {
    if (await action.run(() => api.patch(`/api/users/${user.id}`, { active: !user.active }))) onChanged();
  }

  async function reset() {
    if (await action.run(() => api.post(`/api/users/${user.id}/password`, { password }))) setPassword("");
  }

  return (
    <tr className={user.active ? undefined : "inactive"}>
      <td>
        {user.name}
        <div className="muted">{user.email}</div>
      </td>
      <td>
        <select aria-label={`Role for ${user.email}`} value={role} onChange={(e) => setRole(e.target.value as Role)}>
          {ROLES.map((value) => (
            <option key={value} value={value}>
              {label(value)}
            </option>
          ))}
        </select>
      </td>
      <td>
        {regional ? (
          <select aria-label={`Region for ${user.email}`} value={regionId} onChange={(e) => setRegionId(e.target.value ? Number(e.target.value) : "")}>
            <option value="">Choose</option>
            {regions.map((region) => (
              <option key={region.id} value={region.id}>
                {region.name}
              </option>
            ))}
          </select>
        ) : (
          regionName(null)
        )}
      </td>
      <td className="row">
        <button type="button" disabled={!changed || action.busy} onClick={() => void save()}>
          Save
        </button>
        <button type="button" className="link" onClick={() => void toggleActive()}>
          {user.active ? "Disable" : "Enable"}
        </button>
        <input
          type="password"
          placeholder="New password"
          aria-label={`New password for ${user.email}`}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <button type="button" className="link" disabled={password.length < 12} onClick={() => void reset()}>
          Reset password
        </button>
        <ErrorNotice message={action.error} />
      </td>
    </tr>
  );
}

export function UsersPage() {
  const users = useResource(() => api.get<User[]>("/api/users"), "users");
  const [adding, setAdding] = useState(false);

  return (
    <section>
      <PageHeader title="Users">
        <button type="button" onClick={() => setAdding((v) => !v)}>
          {adding ? "Close form" : "New user"}
        </button>
      </PageHeader>
      <p className="muted">Changing a role, region or access signs the person out everywhere.</p>
      {adding ? (
        <NewUser
          onCreated={() => {
            setAdding(false);
            users.reload();
          }}
        />
      ) : null}
      <ErrorNotice message={users.error} />
      {!users.data ? <Loading /> : null}
      {users.data ? (
        <table>
          <thead>
            <tr>
              <th>Person</th>
              <th>Role</th>
              <th>Region</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {users.data.map((user) => (
              <UserRow key={`${user.id}-${user.role}-${user.region_id}-${user.active}`} user={user} onChanged={users.reload} />
            ))}
          </tbody>
        </table>
      ) : null}
    </section>
  );
}
