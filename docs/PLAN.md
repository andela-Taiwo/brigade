# Plan

Brigade is built in sessions, each with a clear success test that ends at a screen: the
engine work is not done until a control room user can see it and act on it. Later sessions
build on earlier ones. The hard parts run on a small hand-written country first; the
national-scale generator comes once the engine is trusted.

## What exists now

A working control room for a made-up country, with people signing in and acting within their
role:

| Area | Built |
|---|---|
| Sign-in | Server-side sessions, HTTP-only cookie, CSRF token on writes, argon2 passwords, lockout after five failures, sign-out everywhere on a role or password change |
| Access | One permission matrix (`brigade.rbac`), plus region scope: dispatchers and commanders act only in their region |
| Audit | Every change, with before and after, readable by coordinators and admins |
| Country | Regions, zones, stations, travel times, vehicles, crews and call types, loaded from a validated file that reports every problem at once |
| Incidents | Logged, engines assigned **by hand**, on scene, closed or cancelled; the server enforces one call per engine and region of service |
| Mutual aid | Requested by a region, decided by the lending region or the coordinator (never the requester); a region always keeps one engine of the type back |
| Insight | Live coverage map from the vehicle board, the Erlang calculator, a dashboard |
| Screens | Dashboard, incidents, incident detail, vehicles, mutual aid, coverage, Erlang, stations, call types, users, audit log, account |

None of that is the simulator. Everything below is.

## What keeps Brigade honest

Dispatch simulators are common. Two disciplines set this one apart, and every session keeps
them:

- **Exact checks.** Where theory gives an answer, the simulator must match it: a single station
  matches Erlang B and C; the move-up optimiser matches an exact optimiser on the toy country;
  the same seed gives a byte-identical event log.
- **Beat the baseline.** Every policy is run against nearest-engine dispatch on the same
  country, incidents and seeds, and reported side by side. No result is reported alone. If a
  policy does not beat the baseline, the report says so.

Every tie (equal event times, equal travel times, equal cover) is broken by a stated rule that
has a test and a written reason.

## Sessions

| # | Session | Success | On screen |
|---|---|---|---|
| 1 | Deterministic event engine on the toy country: simulated clock, event queue with stated tie-breaking, seeded incident arrivals, a full event log | The same seed gives a byte-identical event log; changing the order events are inserted changes nothing; every tie-breaking rule has a test and a reason; time never goes backwards and every incident reaches an outcome | A **replay** screen: pick a seed and a day, step or play through the event log, with the vehicle board and coverage map following the simulated clock |
| 2 | Nearest-engine dispatch and an independent rule checker that validates every dispatch from the event log without importing the engine | Every rule has a test that breaks it and is caught; for a single station, waits match Erlang C and losses match Erlang B within stated tolerances. This is the baseline for everything after | The incident screen **suggests the nearest engine** next to the manual choice; a **checker panel** on replay lists every rule a run broke, linked to the event |
| 3 | Cover-preserving dispatch and move-up: send a slightly further engine when the nearest would leave an area uncovered; move idle engines to fill gaps | On the toy country, move-up matches an exact optimiser; against the baseline on the same seeds, response-time percentiles and covered share are reported side by side | The coverage screen shows **recommended moves** with cover before and after, and a commander can accept one; a **comparison** screen shows the policy beside the baseline |
| 4 | Disasters: multi-region scenarios, mutual aid policy, closed roads, crew shift limits and rest | No region lends its last *cover* (not just its last engine); crews never exceed limits; the report shows who helped whom and the cost to the lender, next to the baseline | Trigger a **flood scenario** and watch aid requests flow through the existing approval screen, with the lender's cover shown before a decision |
| 5 | Synthetic country generator at national scale: regions, towns, roads, stations, vehicles and crews from a seed, with incident patterns by type, hour, day and season | Same seed gives an identical country; every zone is reachable; bad files list every error; the Erlang, optimiser and baseline results reproduce on generated countries | An admin **generates a country** from a seed and sees its validation report and map before it is loaded |
| 6 | Scale: a country of 60 million people with about 1,500 stations, a 30-day disaster run, profiling and benchmarks | The large run finishes within a set budget; benchmarks fail the build on regression | Run **progress** and the benchmark history on screen |

Playwright journeys for each "On screen" column are part of that session's success test.

## Rules

- The toy country stays in the repo as a fixture. The hardest guarantees (determinism, the
  Erlang match, the optimiser against the exact answer) are always checked on it.
- The exact optimiser runs in a separate tool environment; `make check` never needs it.
- All randomness comes from named, seeded streams. Every run replays exactly.
- No learned or forecasting models. Incident rates come from the configuration.
- The browser hides what a role may not do; the server decides. Every new route gets a row in
  the permission test, and the test fails if one is missing.
- People, places and organisations are made up. Demo addresses use the `example` domain.
