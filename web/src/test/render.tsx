import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { vi } from "vitest";

import type { Permission, Role, User } from "../api/types";
import { AuthContext } from "../auth/AuthContext";
import type { AuthState } from "../auth/AuthContext";
import { ROUTER_FUTURE } from "../App";
import { ReferenceContext } from "../reference";
import type { Reference } from "../reference";

const ROLE_PERMISSIONS: Record<Role, Permission[]> = {
  viewer: ["reference:read", "incidents:read", "aid:read", "coverage:read"],
  dispatcher: [
    "reference:read",
    "incidents:read",
    "aid:read",
    "coverage:read",
    "incidents:log",
    "incidents:dispatch",
  ],
  commander: [
    "reference:read",
    "incidents:read",
    "aid:read",
    "coverage:read",
    "incidents:log",
    "incidents:dispatch",
    "vehicles:set_status",
    "aid:request",
    "aid:decide",
  ],
  coordinator: [
    "reference:read",
    "incidents:read",
    "aid:read",
    "coverage:read",
    "incidents:log",
    "incidents:dispatch",
    "vehicles:set_status",
    "aid:request",
    "aid:decide",
    "audit:read",
  ],
  admin: [
    "reference:read",
    "incidents:read",
    "aid:read",
    "coverage:read",
    "reference:write",
    "users:manage",
    "audit:read",
  ],
};

export function userWith(role: Role, regionId: number | null = null, id = 7): User {
  return { id, email: `${role}@brigade.example`, name: `Test ${role}`, role, region_id: regionId, active: true };
}

export function authAs(user: User | null): AuthState {
  const permissions = new Set<Permission>(user ? ROLE_PERMISSIONS[user.role] : []);
  return {
    user,
    permissions,
    ready: true,
    signIn: vi.fn(async () => undefined),
    signOut: vi.fn(async () => undefined),
    can: (permission) => permissions.has(permission),
    inScope: (regionId) => user !== null && (user.region_id === null || user.region_id === regionId),
  };
}

export const REFERENCE: Reference = {
  regions: [
    { id: 1, code: "ARD", name: "Ardmoor" },
    { id: 2, code: "KEL", name: "Kelling" },
  ],
  stations: [
    { id: 1, code: "S01", name: "Ardmoor Central", region_id: 1, x_km: 5, y_km: 5 },
    { id: 2, code: "S05", name: "Kelling Central", region_id: 2, x_km: 45, y_km: 5 },
  ],
  zones: [
    { id: 1, code: "Z01", name: "Ashby Cross", region_id: 1, demand: 120, x_km: 3, y_km: 4 },
    { id: 2, code: "Z18", name: "Redwater", region_id: 2, demand: 80, x_km: 44, y_km: 9 },
  ],
  callTypes: [{ id: 1, code: "DWELL", name: "Dwelling fire", priority: 1, required: ["pump", "pump"] }],
  error: null,
  loaded: true,
  reload: () => undefined,
  regionName: (id) => (id == null ? "National" : id === 1 ? "Ardmoor" : "Kelling"),
  stationName: (id) => (id === 1 ? "Ardmoor Central" : "Kelling Central"),
};

export function renderPage(
  ui: ReactElement,
  {
    user,
    path = "/",
    route = "/",
    auth,
  }: { user: User | null; path?: string; route?: string; auth?: AuthState },
) {
  return render(
    <AuthContext.Provider value={auth ?? authAs(user)}>
      <ReferenceContext.Provider value={REFERENCE}>
        <MemoryRouter initialEntries={[path]} future={ROUTER_FUTURE}>
          <Routes>
            <Route path={route} element={ui} />
          </Routes>
        </MemoryRouter>
      </ReferenceContext.Provider>
    </AuthContext.Provider>,
  );
}

type Handler = (init: RequestInit | undefined) => { status?: number; body?: unknown };

/** Replace fetch with a table of "METHOD /path" → response. Unknown requests fail the test. */
export function fakeApi(routes: Record<string, Handler | unknown>) {
  const calls: { method: string; url: string; init: RequestInit | undefined }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    calls.push({ method, url, init });
    const path = url.split("?")[0] ?? url;
    const handler = routes[`${method} ${url}`] ?? routes[`${method} ${path}`];
    if (handler === undefined) throw new Error(`unexpected request ${method} ${url}`);
    const result = typeof handler === "function" ? (handler as Handler)(init) : { body: handler };
    const status = result.status ?? 200;
    return new Response(status === 204 ? null : JSON.stringify(result.body ?? null), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock };
}
