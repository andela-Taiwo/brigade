# Brigade

Simulate a country's fire and rescue service through ordinary days and a nationwide disaster:
which engine goes to which call, how to keep every area covered while the busiest regions are
stretched, and when to send help across regional borders.

> **Status: control room built, simulator not yet.** People can sign in by role, log
> incidents, send engines by hand, lend engines between regions, and watch live coverage on a
> map, all audited. The event engine, nearest-engine baseline, move-up, disaster scenarios,
> the national generator and scale are the work ahead. See [the plan](docs/PLAN.md).

## What it will do

- **A deterministic event engine**: a simulated clock, incidents arriving at random from a
  seed, and a full event log. The same seed always gives the same log, byte for byte.
- **Dispatch, checked**: nearest-engine dispatch as the baseline, and an independent checker
  that validates every dispatch from the log. For a single station, waits and losses match
  Erlang's formulas.
- **Keeping cover**: send a slightly further engine when the nearest one would leave an area
  uncovered, and move idle engines to fill gaps. Checked against an exact optimiser on a small
  country, and always reported next to the nearest-engine baseline on the same seeds.
- **Disasters**: floods, heatwave fires or storms hitting several regions at once, with mutual
  aid between regions, closed roads, and crew shift limits.
- **A whole country**: a seeded generator for a made-up country at national scale.

Two rules run through all of it: where theory gives an exact answer, the simulator must match
it; and no policy is ever reported without the baseline beside it. The country is made up.

## What exists today

| Part | What it does |
|---|---|
| `brigade.queueing` | Erlang B and C, mean wait in an M/M/c queue, and the fewest servers for a target |
| `brigade.coverage` | Share of demand an available set of stations reaches in time, backup cover, and uncovered zones |
| `brigade.rng` | Named, independent random streams from one run seed |
| `brigade.country` | Loads and validates a country file, reporting every problem with its path |
| `brigade.rbac`, `brigade.security` | Roles, permissions, region scope, sessions, CSRF and lockout ([ADR 0002](docs/adr/0002-sign-in-and-access.md)) |
| `brigade.services` | Incidents, dispatch by hand, mutual aid, reference data and users, every write audited |
| `brigade.api` | The FastAPI application |
| `web/` | The control room: React and TypeScript |

### Roles

| Role | Can |
|---|---|
| Viewer | read everything operational |
| Dispatcher | log incidents and send engines in their region |
| Commander | a dispatcher's rights plus taking engines off the run, asking for and lending mutual aid, in their region |
| Coordinator | a commander's rights in every region, and the audit log |
| Admin | users, reference data and the audit log; does not run incidents |

## Quickstart

Requires [uv](https://docs.astral.sh/uv/), Python 3.12 and Node 20 or later.

```bash
make setup          # Python dependencies
make web-setup      # frontend dependencies
cp .env.example .env
SEED_PASSWORD=change-me-local-only make seed   # database, toy country and demo users
make dev            # API on :8000, control room on http://localhost:5173
make check          # lint, types and tests for both halves
```

Demo users (all with the `SEED_PASSWORD` you chose): `admin@`, `coordinator@`, `viewer@`,
`ard.commander@`, `ard.dispatcher@`, `kel.commander@`, `kel.dispatcher@`, `wre.commander@`,
`wre.dispatcher@`, each at `brigade.example`.

## Layout

```
src/brigade/          # the simulator package and the API
  api/                # FastAPI app, routes, request schemas
  services/           # business rules; every write audited
  fixtures/           # the toy country
migrations/           # Alembic
tests/                # backend tests, including the role-by-route permission table
web/                  # the control room (React, TypeScript, Vite, Vitest)
docs/PLAN.md          # what is being built, in order
docs/adr/             # architecture decision records
```

## Licence

MIT. See [LICENSE](LICENSE).
