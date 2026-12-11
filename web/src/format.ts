import type { IncidentStatus, VehicleStatus, VehicleType } from "./api/types";

export function percent(share: number, digits = 1): string {
  return `${(share * 100).toFixed(digits)}%`;
}

export function minutes(value: number | null): string {
  if (value === null) return "—";
  if (value < 1) return `${Math.round(value * 60)} s`;
  return `${value.toFixed(1)} min`;
}

/** Server times are naive UTC; show them as UTC so every control room reads the same clock. */
export function clock(iso: string | null): string {
  if (!iso) return "—";
  const date = new Date(`${iso}Z`);
  return date.toISOString().slice(0, 16).replace("T", " ");
}

export function label(value: string): string {
  const spaced = value.replace(/_/g, " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

export const VEHICLE_TYPES: VehicleType[] = ["pump", "aerial", "rescue", "water_carrier"];

export const INCIDENT_STATUSES: IncidentStatus[] = [
  "open",
  "dispatched",
  "on_scene",
  "closed",
  "cancelled",
];

export const VEHICLE_STATUSES: VehicleStatus[] = [
  "available",
  "dispatched",
  "on_scene",
  "out_of_service",
];

/** Count a list of vehicle types, e.g. ["pump", "pump", "aerial"] → "2 × pump, 1 × aerial". */
export function needs(types: readonly VehicleType[]): string {
  if (types.length === 0) return "nothing";
  const counts = new Map<VehicleType, number>();
  for (const type of types) counts.set(type, (counts.get(type) ?? 0) + 1);
  return [...counts.entries()].map(([type, n]) => `${n} × ${label(type)}`).join(", ");
}
