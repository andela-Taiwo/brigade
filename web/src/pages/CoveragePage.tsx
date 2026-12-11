import { useState } from "react";

import { api } from "../api/client";
import { useResource } from "../api/hooks";
import type { Coverage, StationCover, ZoneCover } from "../api/types";
import { ErrorNotice, Field, Loading, PageHeader, Stat } from "../components/ui";
import { percent } from "../format";
import { useReference } from "../reference";

const SIZE = 560;
const PAD = 24;

/** Fit every point into the square, keeping the aspect ratio so distances look right. */
export function projection(points: { x_km: number; y_km: number }[]) {
  const xs = points.map((p) => p.x_km);
  const ys = points.map((p) => p.y_km);
  const minX = Math.min(...xs);
  const minY = Math.min(...ys);
  const span = Math.max(Math.max(...xs) - minX, Math.max(...ys) - minY, 1);
  const scale = (SIZE - 2 * PAD) / span;
  return (p: { x_km: number; y_km: number }) => ({
    x: PAD + (p.x_km - minX) * scale,
    // North is up: larger y is higher on the page.
    y: SIZE - PAD - (p.y_km - minY) * scale,
  });
}

export function zoneTone(zone: ZoneCover): "uncovered" | "single" | "backup" {
  if (zone.stations_in_reach === 0) return "uncovered";
  return zone.stations_in_reach === 1 ? "single" : "backup";
}

export function CoverageMap({ zones, stations }: { zones: ZoneCover[]; stations: StationCover[] }) {
  if (zones.length === 0) return null;
  const project = projection([...zones, ...stations]);
  const maxDemand = Math.max(...zones.map((z) => z.demand), 1);
  return (
    <svg viewBox={`0 0 ${SIZE} ${SIZE}`} className="map" role="img" aria-label="Coverage map">
      {zones.map((zone) => {
        const { x, y } = project(zone);
        return (
          <circle
            key={`z${zone.id}`}
            cx={x}
            cy={y}
            r={4 + 10 * Math.sqrt(zone.demand / maxDemand)}
            className={`zone zone-${zoneTone(zone)}`}
            data-zone={zone.code}
          >
            <title>
              {zone.name}: {zone.demand} calls a year, {zone.stations_in_reach} station(s) in reach
            </title>
          </circle>
        );
      })}
      {stations.map((station) => {
        const { x, y } = project(station);
        return (
          <g key={`s${station.id}`} transform={`translate(${x} ${y})`}>
            <rect
              x={-6}
              y={-6}
              width={12}
              height={12}
              className={station.free_pumps > 0 ? "station" : "station station-empty"}
            >
              <title>
                {station.name}: {station.free_pumps} free pump(s)
              </title>
            </rect>
          </g>
        );
      })}
    </svg>
  );
}

export function CoveragePage() {
  const { regions } = useReference();
  const [target, setTarget] = useState(8);
  const [regionId, setRegionId] = useState<number | "">("");
  const report = useResource(
    () =>
      api.get<Coverage>("/api/coverage", {
        target_min: target,
        region_id: regionId === "" ? undefined : regionId,
      }),
    `coverage-${target}-${regionId}`,
  );

  return (
    <section>
      <PageHeader title="Coverage">
        <button type="button" onClick={report.reload}>
          Refresh
        </button>
      </PageHeader>
      <div className="filters">
        <Field label="Target (minutes)">
          <input type="number" min={1} max={60} value={target} onChange={(e) => setTarget(Number(e.target.value) || 1)} />
        </Field>
        <Field label="Region">
          <select value={regionId} onChange={(e) => setRegionId(e.target.value ? Number(e.target.value) : "")}>
            <option value="">Whole country</option>
            {regions.map((region) => (
              <option key={region.id} value={region.id}>
                {region.name}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <ErrorNotice message={report.error} />
      {!report.data ? <Loading /> : null}
      {report.data ? (
        <>
          <div className="stats">
            <Stat label="Demand covered" value={percent(report.data.covered_share)} hint="by at least one free pump" />
            <Stat label="With backup" value={percent(report.data.backup_share)} hint="by two or more" />
            <Stat label="Zones without cover" value={report.data.uncovered.length} />
          </div>
          <div className="split">
            <div>
              <CoverageMap zones={report.data.zones} stations={report.data.stations} />
              <p className="legend" aria-label="Map key">
                <span className="l-uncovered">No free pump in reach</span>
                <span className="l-single">One station</span>
                <span className="l-backup">Two or more</span>
                <span>■ station with a free pump, □ without</span>
              </p>
            </div>
            <div>
              <h2>Gaps, busiest first</h2>
              {report.data.uncovered.length === 0 ? <p className="muted">Every zone is covered.</p> : null}
              <ol>
                {report.data.uncovered.map((zone) => (
                  <li key={zone.id}>
                    {zone.code} · {zone.name} ({zone.demand} calls a year)
                  </li>
                ))}
              </ol>
              <p className="muted">
                Engines on loan are counted for neither region until the event engine knows where
                they stand.
              </p>
            </div>
          </div>
        </>
      ) : null}
    </section>
  );
}
