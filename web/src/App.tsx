import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import type { Permission } from "./api/types";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import { Layout } from "./components/Layout";
import { RequireAuth } from "./components/RequireAuth";
import { AccountPage } from "./pages/AccountPage";
import { AidPage } from "./pages/AidPage";
import { AuditPage } from "./pages/AuditPage";
import { CallTypesPage } from "./pages/CallTypesPage";
import { CoveragePage } from "./pages/CoveragePage";
import { DashboardPage } from "./pages/DashboardPage";
import { ErlangPage } from "./pages/ErlangPage";
import { IncidentDetailPage } from "./pages/IncidentDetailPage";
import { IncidentsPage } from "./pages/IncidentsPage";
import { LoginPage } from "./pages/LoginPage";
import { StationsPage } from "./pages/StationsPage";
import { UsersPage } from "./pages/UsersPage";
import { VehiclesPage } from "./pages/VehiclesPage";
import { ReferenceProvider } from "./reference";

export const ROUTER_FUTURE = { v7_startTransition: true, v7_relativeSplatPath: true } as const;

const PAGES: { path: string; needs: Permission; element: JSX.Element }[] = [
  { path: "/", needs: "coverage:read", element: <DashboardPage /> },
  { path: "/incidents", needs: "incidents:read", element: <IncidentsPage /> },
  { path: "/incidents/:id", needs: "incidents:read", element: <IncidentDetailPage /> },
  { path: "/vehicles", needs: "reference:read", element: <VehiclesPage /> },
  { path: "/aid", needs: "aid:read", element: <AidPage /> },
  { path: "/coverage", needs: "coverage:read", element: <CoveragePage /> },
  { path: "/erlang", needs: "coverage:read", element: <ErlangPage /> },
  { path: "/stations", needs: "reference:read", element: <StationsPage /> },
  { path: "/call-types", needs: "reference:read", element: <CallTypesPage /> },
  { path: "/users", needs: "users:manage", element: <UsersPage /> },
  { path: "/audit", needs: "audit:read", element: <AuditPage /> },
];

function SignedIn() {
  const { user } = useAuth();
  // Reference data needs a session, so it loads only once someone is signed in.
  if (!user) return <RequireAuth>{null}</RequireAuth>;
  return (
    <ReferenceProvider>
      <Layout />
    </ReferenceProvider>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<SignedIn />}>
        {PAGES.map((page) => (
          <Route
            key={page.path}
            path={page.path}
            element={<RequireAuth needs={page.needs}>{page.element}</RequireAuth>}
          />
        ))}
        <Route path="/account" element={<RequireAuth><AccountPage /></RequireAuth>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter future={ROUTER_FUTURE}>
        <AppRoutes />
      </BrowserRouter>
    </AuthProvider>
  );
}
