// Shapes returned by the Brigade API. Kept by hand next to brigade/api/schemas.py.

export type Role = "viewer" | "dispatcher" | "commander" | "coordinator" | "admin";
export type VehicleType = "pump" | "aerial" | "rescue" | "water_carrier";
export type VehicleStatus = "available" | "dispatched" | "on_scene" | "out_of_service";
export type IncidentStatus = "open" | "dispatched" | "on_scene" | "closed" | "cancelled";
export type AidStatus = "pending" | "approved" | "refused" | "cancelled" | "returned";

export type Permission =
  | "reference:read"
  | "reference:write"
  | "incidents:read"
  | "incidents:log"
  | "incidents:dispatch"
  | "vehicles:set_status"
  | "aid:read"
  | "aid:request"
  | "aid:decide"
  | "coverage:read"
  | "users:manage"
  | "audit:read";

export interface User {
  id: number;
  email: string;
  name: string;
  role: Role;
  region_id: number | null;
  active: boolean;
}

export interface Me {
  user: User;
  permissions: Permission[];
  csrf_token: string;
}

export interface Region {
  id: number;
  code: string;
  name: string;
}

export interface Zone {
  id: number;
  code: string;
  name: string;
  region_id: number;
  demand: number;
  x_km: number;
  y_km: number;
}

export interface Station {
  id: number;
  code: string;
  name: string;
  region_id: number;
  x_km: number;
  y_km: number;
}

export interface Vehicle {
  id: number;
  callsign: string;
  type: VehicleType;
  station_id: number;
  status: VehicleStatus;
  on_loan_to_region_id: number | null;
}

export interface Crew {
  id: number;
  name: string;
  station_id: number;
  size: number;
  shift_start_hour: number;
  shift_hours: number;
}

export interface CallType {
  id: number;
  code: string;
  name: string;
  priority: number;
  required: VehicleType[];
}

export interface Assignment {
  id: number;
  vehicle_id: number;
  callsign: string;
  vehicle_type: VehicleType;
  assigned_at: string;
  released_at: string | null;
}

export interface Incident {
  id: number;
  reference: string;
  call_type_id: number;
  call_type: string;
  priority: number;
  zone_id: number;
  zone: string;
  region_id: number;
  status: IncidentStatus;
  reported_at: string;
  closed_at: string | null;
  notes: string;
  assignments: Assignment[];
  shortfall: VehicleType[];
}

export interface AidRequest {
  id: number;
  requesting_region_id: number;
  lending_region_id: number;
  vehicle_type: VehicleType;
  count: number;
  reason: string;
  status: AidStatus;
  requested_by_id: number;
  requested_at: string;
  decided_by_id: number | null;
  decided_at: string | null;
  decision_note: string;
  vehicle_ids: number[];
}

export interface ZoneCover {
  id: number;
  code: string;
  name: string;
  region_id: number;
  x_km: number;
  y_km: number;
  demand: number;
  stations_in_reach: number;
}

export interface StationCover {
  id: number;
  code: string;
  name: string;
  region_id: number;
  x_km: number;
  y_km: number;
  free_pumps: number;
}

export interface Coverage {
  target_min: number;
  covered_share: number;
  backup_share: number;
  uncovered: ZoneCover[];
  zones: ZoneCover[];
  stations: StationCover[];
}

export interface ErlangResult {
  load_erlangs: number;
  loss_probability: number;
  wait_probability: number | null;
  mean_wait_min: number | null;
  engines_for_target: number;
  stable: boolean;
}

export interface Dashboard {
  active_incidents: number;
  vehicles_by_status: Partial<Record<VehicleStatus, number>>;
  pending_aid: number;
  covered_share: number;
  target_min: number;
}

export interface AuditEntry {
  id: number;
  at: string;
  actor_id: number | null;
  action: string;
  entity: string;
  entity_id: string;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
}
