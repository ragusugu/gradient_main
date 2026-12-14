/*
 * The FAST pipeline's setup, in the Data tab: the registered input, and every block with every setting it has.
 * A setting shows its type, bounds, unit, default and what it means; a changed one is marked and can be reset.
 * "Save settings" writes the changes into the draft; a run uses the saved draft.
 */
import { useEffect, useMemo, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { mediaApi, type MediaObject } from "@/lib/mediaApi";

type Setting = {
  name: string;
  default: unknown;
  description: string;
  type: string | null;
  group: string | null;
  min: number | null;
  max: number | null;
  unit: string | null;
  choices: string[] | null;
};
type Step = { id: string; block: string; description: string; reads: string[]; writes: string[]; settings: Setting[] };
type Setup = {
  workflow: { steps: Step[] };
  dataset: { source: string; asOf: string; launchWeek: string[]; stale: boolean; inventory: Record<string, number> } | null;
  model: { enabled: boolean; provider: string; id: string; budgetUsd: string; role: string };
};
type Edits = Record<string, Record<string, unknown>>;

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

function Control({ s, value, onChange, disabled }: { s: Setting; value: unknown; onChange: (v: unknown) => void; disabled: boolean }) {
  const [text, setText] = useState(() => JSON.stringify(value));
  const [bad, setBad] = useState(false);
  if (s.type === "bool")
    return <input type="checkbox" checked={value === true} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />;
  if (s.type === "choice")
    return (
      <select value={String(value)} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
        {(s.choices ?? []).map((c) => <option key={c} value={c}>{c}</option>)}
      </select>
    );
  if (s.type === "int" || s.type === "float")
    return (
      <input
        type="number"
        value={Number(value)}
        min={s.min ?? undefined}
        max={s.max ?? undefined}
        step={s.type === "int" ? 1 : "any"}
        disabled={disabled}
        onChange={(e) => e.target.value !== "" && onChange(Number(e.target.value))}
      />
    );
  if (s.type === "list" || s.type === "map")
    return (
      <textarea
        rows={Math.min(8, text.split("\n").length + 1)}
        value={text}
        disabled={disabled}
        aria-invalid={bad}
        className="fset__json"
        onChange={(e) => {
          setText(e.target.value);
          try {
            onChange(JSON.parse(e.target.value));
            setBad(false);
          } catch {
            setBad(true);
          }
        }}
      />
    );
  return <input type="text" value={String(value)} disabled={disabled} onChange={(e) => onChange(e.target.value)} />;
}

export function FastSetup({
  pipeline,
  datasetId,
  draft,
  workflow,
  canEdit,
  onSaved,
}: {
  pipeline: string;
  datasetId: string;
  draft: MediaObject | null;
  workflow: any;
  canEdit: boolean;
  onSaved: (d: MediaObject) => void;
}) {
  const [setup, setSetup] = useState<Setup | null>(null);
  const [error, setError] = useState("");
  const [edits, setEdits] = useState<Edits>({});
  const [busy, setBusy] = useState(false);
  const saved: Edits = useMemo(
    () => Object.fromEntries(((draft?.body.workflow?.steps ?? []) as any[]).map((s) => [s.id, s.settings ?? {}])),
    [draft],
  );

  useEffect(() => {
    mediaApi<Setup>(`/setup?pipeline=${pipeline}${datasetId ? `&dataset_id=${encodeURIComponent(datasetId)}` : ""}`)
      .then((s) => {
        // the input folder and the run folder are set by the server for each run
        for (const st of s.workflow.steps) st.settings = st.settings.filter((x) => x.name !== "dataset_dir" && x.name !== "run_dir");
        setSetup(s);
        setError("");
      })
      .catch((e: Error) => setError(e.message));
  }, [datasetId, pipeline]);
  useEffect(() => setEdits({}), [draft?.id, draft?.revision]);

  if (error) return <p className="muted small" role="alert">{error}</p>;
  if (!setup) return <p className="muted small">Loading the FAST setup…</p>;

  const valueOf = (step: Step, s: Setting) => edits[step.id]?.[s.name] ?? saved[step.id]?.[s.name] ?? s.default;
  const changed = (step: Step, s: Setting) => !same(valueOf(step, s), s.default);
  const dirty = Object.keys(edits).some((id) => Object.keys(edits[id]).length);
  const set = (step: Step, s: Setting, v: unknown) => setEdits((e) => ({ ...e, [step.id]: { ...e[step.id], [s.name]: v } }));

  const save = async () => {
    if (!draft) return;
    setBusy(true);
    setError("");
    try {
      const steps = (workflow.steps as any[]).map((ws) => {
        const step = setup.workflow.steps.find((x) => x.id === ws.id);
        const next = Object.fromEntries((step?.settings ?? []).filter((s) => changed(step!, s)).map((s) => [s.name, valueOf(step!, s)]));
        return { ...ws, settings: next };
      });
      const checked = await Promise.all(
        steps.filter((s) => s.block && Object.keys(s.settings).length).map((s) => mediaApi<{ ok: boolean; errors?: string[] }>("/fast/settings/check", "POST", { block: s.block, values: s.settings })),
      );
      const bad = checked.flatMap((c) => c.errors ?? []);
      if (bad.length) throw new Error(bad.join("; "));
      const next = await mediaApi<MediaObject>(`/specs/${draft.id}`, "PUT", {
        title: draft.body.title,
        setup: draft.body.setup,
        layout: draft.body.layout,
        workflow: { ...workflow, steps },
        expected_revision: draft.revision,
      });
      onSaved(next);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const d = setup.dataset;
  return (
    <section className="fset">
      <h3>Input and settings</h3>
      <dl className="spec-facts small">
        <dt>Input</dt>
        <dd>{d ? `${d.source} · as of ${d.asOf} · launch week ${d.launchWeek[0]} to ${d.launchWeek[1]}` : "Not registered yet: use Register dataset above."}{d?.stale && " · changed since it was registered"}</dd>
        {d && <><dt>Tables</dt><dd>{Object.entries(d.inventory).map(([k, v]) => `${k} ${v}`).join(" · ")}</dd></>}
        <dt>Agent</dt>
        <dd>{setup.model.enabled ? `${setup.model.provider} ${setup.model.id}, budget $${setup.model.budgetUsd}` : "Off: the rules decide alone (turn it on with MEDIA_ENABLE_MODEL=1)"}. {setup.model.role}.</dd>
      </dl>
      {setup.workflow.steps.map((step) => (
        <details key={step.id} className="fset__step">
          <summary>
            <b>{step.block.replace(/^fast_/, "").replaceAll("_", " ")}</b>
            <span className="muted small"> · {step.settings.length} settings</span>
            {step.settings.some((s) => changed(step, s)) && <Badge tone="info">changed</Badge>}
          </summary>
          <p className="muted small">{step.description}</p>
          {step.settings.map((s) => (
            <label key={s.name} className="fset__row" data-changed={changed(step, s)}>
              <span className="fset__name">
                {s.name.replaceAll("_", " ")}
                {s.unit && <small> ({s.unit})</small>}
              </span>
              <Control s={s} value={valueOf(step, s)} disabled={!canEdit || busy} onChange={(v) => set(step, s, v)} />
              <span className="fset__help muted small">
                {s.description} Default {JSON.stringify(s.default)}{s.min !== null && s.max !== null ? `, from ${s.min} to ${s.max}` : ""}.
                {changed(step, s) && <button type="button" className="alert__link" disabled={!canEdit || busy} onClick={() => set(step, s, s.default)}> Reset</button>}
              </span>
            </label>
          ))}
        </details>
      ))}
      <div className="fset__actions">
        <Button size="sm" onClick={save} disabled={!canEdit || !dirty || busy || !draft}>Save settings</Button>
        {error && <span role="alert" className="muted small">{error}</span>}
      </div>
    </section>
  );
}
