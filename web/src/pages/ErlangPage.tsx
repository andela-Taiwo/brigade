import { useState } from "react";
import type { FormEvent } from "react";

import { api } from "../api/client";
import { useAction } from "../api/hooks";
import type { ErlangResult } from "../api/types";
import { ErrorNotice, Field, PageHeader, Stat } from "../components/ui";
import { minutes, percent } from "../format";

export function ErlangPage() {
  const [calls, setCalls] = useState(2);
  const [service, setService] = useState(45);
  const [engines, setEngines] = useState(3);
  const [target, setTarget] = useState(0.1);
  const [result, setResult] = useState<ErlangResult | null>(null);
  const action = useAction();

  async function submit(event: FormEvent) {
    event.preventDefault();
    await action.run(async () => {
      setResult(
        await api.post<ErlangResult>("/api/erlang", {
          calls_per_hour: calls,
          mean_service_min: service,
          engines,
          target_wait_probability: target,
        }),
      );
    });
  }

  return (
    <section>
      <PageHeader title="Erlang calculator" />
      <p className="muted">
        What queueing theory expects of one station with random calls. The simulator must
        reproduce these numbers before it is trusted where the formulas do not apply.
      </p>
      <form className="card form-grid" onSubmit={(e) => void submit(e)} aria-label="Erlang inputs">
        <Field label="Calls per hour">
          <input type="number" step="0.1" min={0} value={calls} onChange={(e) => setCalls(Number(e.target.value))} />
        </Field>
        <Field label="Minutes an engine is committed">
          <input type="number" step="1" min={1} value={service} onChange={(e) => setService(Number(e.target.value))} />
        </Field>
        <Field label="Engines">
          <input type="number" min={1} value={engines} onChange={(e) => setEngines(Number(e.target.value))} />
        </Field>
        <Field label="Acceptable chance of waiting">
          <input type="number" step="0.01" min={0.01} max={0.99} value={target} onChange={(e) => setTarget(Number(e.target.value))} />
        </Field>
        <button type="submit" disabled={action.busy}>
          Calculate
        </button>
      </form>
      <ErrorNotice message={action.error} />
      {result ? (
        <div className="stats" aria-label="Erlang results">
          <Stat label="Load" value={`${result.load_erlangs.toFixed(2)} erlangs`} />
          <Stat label="Calls finding every engine busy" value={percent(result.loss_probability)} hint="Erlang B" />
          <Stat
            label="Calls that wait"
            value={result.wait_probability === null ? "unstable" : percent(result.wait_probability)}
            hint="Erlang C"
          />
          <Stat label="Mean wait" value={minutes(result.mean_wait_min)} />
          <Stat label="Engines for the target" value={result.engines_for_target} />
          {!result.stable ? (
            <p className="notice notice-error">
              The load is at or above the number of engines: the queue grows without limit.
            </p>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
