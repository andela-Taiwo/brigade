import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import type { Permission } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Loading } from "./ui";

/** Send signed-out visitors to the sign-in page, and say so when a role may not see a page. */
export function RequireAuth({ children, needs }: { children: ReactNode; needs?: Permission }) {
  const { user, ready, can } = useAuth();
  const location = useLocation();
  if (!ready) return <Loading what="Checking your session" />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (needs && !can(needs)) {
    return (
      <section>
        <h1>Not available</h1>
        <p>Your role does not include this page.</p>
      </section>
    );
  }
  return <>{children}</>;
}
