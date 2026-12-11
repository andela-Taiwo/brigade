import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import { api } from "./api/client";
import { messageOf } from "./api/hooks";
import type { CallType, Region, Station, Zone } from "./api/types";

// Regions, stations, zones and call types change rarely, and every screen names them. Load
// them once after sign-in and look them up by id.

export interface Reference {
  regions: Region[];
  stations: Station[];
  zones: Zone[];
  callTypes: CallType[];
  error: string | null;
  loaded: boolean;
  reload: () => void;
  regionName: (id: number | null | undefined) => string;
  stationName: (id: number | null | undefined) => string;
}

const empty: Omit<Reference, "reload" | "regionName" | "stationName"> = {
  regions: [],
  stations: [],
  zones: [],
  callTypes: [],
  error: null,
  loaded: false,
};

const ReferenceContext = createContext<Reference | null>(null);

export function ReferenceProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState(empty);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let current = true;
    Promise.all([
      api.get<Region[]>("/api/regions"),
      api.get<Station[]>("/api/stations"),
      api.get<Zone[]>("/api/zones"),
      api.get<CallType[]>("/api/call-types"),
    ])
      .then(([regions, stations, zones, callTypes]) => {
        if (current) setState({ regions, stations, zones, callTypes, error: null, loaded: true });
      })
      .catch((reason: unknown) => {
        if (current) setState((prev) => ({ ...prev, error: messageOf(reason), loaded: true }));
      });
    return () => {
      current = false;
    };
  }, [tick]);

  const reload = useCallback(() => setTick((n) => n + 1), []);

  const value = useMemo<Reference>(() => {
    const regions = new Map(state.regions.map((r) => [r.id, r.name]));
    const stations = new Map(state.stations.map((s) => [s.id, s.name]));
    return {
      ...state,
      reload,
      regionName: (id) => (id == null ? "National" : (regions.get(id) ?? `Region ${id}`)),
      stationName: (id) => (id == null ? "—" : (stations.get(id) ?? `Station ${id}`)),
    };
  }, [state, reload]);

  return <ReferenceContext.Provider value={value}>{children}</ReferenceContext.Provider>;
}

export function useReference(): Reference {
  const value = useContext(ReferenceContext);
  if (value === null) throw new Error("useReference must be used inside <ReferenceProvider>");
  return value;
}

export { ReferenceContext };
