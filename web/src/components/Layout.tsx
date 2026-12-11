import { NavLink, Outlet } from "react-router-dom";

import type { Permission } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { label } from "../format";
import { useReference } from "../reference";

export interface NavItem {
  to: string;
  label: string;
  needs: Permission;
}

export const NAV: NavItem[] = [
  { to: "/", label: "Dashboard", needs: "coverage:read" },
  { to: "/incidents", label: "Incidents", needs: "incidents:read" },
  { to: "/vehicles", label: "Vehicles", needs: "reference:read" },
  { to: "/aid", label: "Mutual aid", needs: "aid:read" },
  { to: "/coverage", label: "Coverage", needs: "coverage:read" },
  { to: "/erlang", label: "Erlang", needs: "coverage:read" },
  { to: "/stations", label: "Stations", needs: "reference:read" },
  { to: "/call-types", label: "Call types", needs: "reference:read" },
  { to: "/users", label: "Users", needs: "users:manage" },
  { to: "/audit", label: "Audit log", needs: "audit:read" },
];

export function Nav() {
  const { can } = useAuth();
  return (
    <nav aria-label="Main">
      <ul>
        {NAV.filter((item) => can(item.needs)).map((item) => (
          <li key={item.to}>
            <NavLink to={item.to} end={item.to === "/"}>
              {item.label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}

export function Layout() {
  const { user, signOut } = useAuth();
  const { regionName } = useReference();
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">Brigade</div>
        <Nav />
      </aside>
      <div className="main">
        <header className="topbar">
          {user ? (
            <span>
              {user.name} · {label(user.role)} · {regionName(user.region_id)}
            </span>
          ) : null}
          <NavLink to="/account">Account</NavLink>
          <button type="button" className="link" onClick={() => void signOut()}>
            Sign out
          </button>
        </header>
        <main>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
