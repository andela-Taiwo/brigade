import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import { api, ApiError, setCsrfToken, setUnauthorisedHandler } from "../api/client";
import type { Me, Permission, User } from "../api/types";

interface AuthState {
  user: User | null;
  permissions: ReadonlySet<Permission>;
  ready: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  /** Whether the server would allow this. The UI hides what it would refuse; it decides nothing. */
  can: (permission: Permission) => boolean;
  /** Whether the user may act in this region: national roles anywhere, regional roles at home. */
  inScope: (regionId: number) => boolean;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [ready, setReady] = useState(false);

  const accept = useCallback((value: Me | null) => {
    setCsrfToken(value?.csrf_token ?? "");
    setMe(value);
  }, []);

  useEffect(() => {
    setUnauthorisedHandler(() => accept(null));
    api
      .get<Me>("/api/auth/me")
      .then(accept)
      .catch((reason: unknown) => {
        if (!(reason instanceof ApiError && reason.status === 401)) throw reason;
        accept(null);
      })
      .finally(() => setReady(true));
    return () => setUnauthorisedHandler(null);
  }, [accept]);

  const signIn = useCallback(
    async (email: string, password: string) => {
      accept(await api.post<Me>("/api/auth/login", { email, password }));
    },
    [accept],
  );

  const signOut = useCallback(async () => {
    try {
      await api.post("/api/auth/logout");
    } finally {
      accept(null);
    }
  }, [accept]);

  const value = useMemo<AuthState>(() => {
    const permissions = new Set(me?.permissions ?? []);
    const user = me?.user ?? null;
    return {
      user,
      permissions,
      ready,
      signIn,
      signOut,
      can: (permission) => permissions.has(permission),
      inScope: (regionId) =>
        user !== null && (user.region_id === null || user.region_id === regionId),
    };
  }, [me, ready, signIn, signOut]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const value = useContext(AuthContext);
  if (value === null) throw new Error("useAuth must be used inside <AuthProvider>");
  return value;
}

export { AuthContext };
export type { AuthState };
