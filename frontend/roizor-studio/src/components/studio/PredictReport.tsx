/*
 * The Predict report: the coming festivals, ceremonies and national days, and the themes each channel should lean on.
 * Read from a run of the predict pipeline (or the current data) through /api/media/predict/*.
 */
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Loading } from "./Loading";
import { mediaApi } from "@/lib/mediaApi";

type EventRow = { event_id: string; event: string; kind: string; date: string; days_ahead: string; launch_week: string; theme: string; in_plan: string; hours_held: string; source: string; why: string };
type Result = { as_of: string | null; launch_week: string[] | null; channels: { channel_id: string; name: string; genres: string; events: EventRow[]; run: boolean }[] };
const LANGUAGES = [{ code: "ta", name: "Tamil" }, { code: "te", name: "Telugu" }, { code: "ml", name: "Malayalam" }, { code: "kn", name: "Kannada" }];
const dateText = (iso: string | null | undefined) => (iso ? new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "");

function useGet<T>(path: string): { data: T | null; error: string } {
  const [state, setState] = useState<{ path: string; data: T | null; error: string }>({ path: "", data: null, error: "" });
  useEffect(() => {
    let live = true;
    mediaApi<T>(path)
      .then((data) => live && setState({ path, data, error: "" }))
      .catch((e: Error) => live && setState({ path, data: null, error: e.message }));
    return () => {
      live = false;
    };
  }, [path]);
  return state.path === path ? { data: state.data, error: state.error } : { data: null, error: "" };
}

export function PredictReport({ preferred = "" }: { preferred?: string }) {
  const workspaces = useGet<{ id: string; label: string }[]>("/predict/workspaces");
  const [picked, setPicked] = useState("");
  const [language, setLanguage] = useState("ta");
  const ws = picked || (workspaces.data?.some((w) => w.id === preferred) ? preferred : "fast");
  const result = useGet<Result>(`/predict/${ws}/events?language=${language}`);
  const langName = LANGUAGES.find((l) => l.code === language)?.name ?? language;
  const hasRows = result.data?.channels.some((c) => c.run);

  return (
    <div className="mrep fast">
      <header className="mrep__head">
        <div className="mrep__titles">
          <p className="mrep__eyebrow">Predict</p>
          <h1 className="mrep__h1">Coming events for the {langName} channels</h1>
          <p className="mrep__meta">
            {workspaces.data && workspaces.data.length > 1 && (
              <label>
                Data{" "}
                <select value={ws} onChange={(e) => setPicked(e.target.value)}>
                  {workspaces.data.map((w) => <option key={w.id} value={w.id}>{w.label}</option>)}
                </select>
              </label>
            )}
            {result.data?.as_of && <span>as of {dateText(result.data.as_of)}</span>}
            {result.data?.launch_week && <span>launch week {dateText(result.data.launch_week[0])} to {dateText(result.data.launch_week[1])}</span>}
          </p>
        </div>
      </header>
      <div className="fast__langs" role="tablist" aria-label="Language">
        {LANGUAGES.map((l) => (
          <button key={l.code} role="tab" aria-selected={l.code === language} className="fast__lang" data-on={l.code === language} onClick={() => setLanguage(l.code)}>
            <span>{l.name}</span>
          </button>
        ))}
      </div>
      {result.error ? <p className="muted">{result.error}</p> : !result.data ? <Loading kind="cards" label="Loading the events…" /> : !hasRows ? (
        <div className="mrep-empty">
          <h2>No {langName} prediction yet</h2>
          <p>Run the Predict pipeline on a finished FAST run for {langName} channels. Its suggestions appear here.</p>
        </div>
      ) : (
        result.data.channels.map((c) => (
          <section key={c.channel_id} className="mrep__section" aria-labelledby={`pred-${c.channel_id}`}>
            <header className="mrep__section-head">
              <div>
                <h2 id={`pred-${c.channel_id}`} className="mrep__h2">{c.channel_id} · {c.name}</h2>
                <p className="mrep__lead">{c.genres.replace("|", " · ")}</p>
              </div>
            </header>
            {!c.run ? <p className="muted">Not predicted yet for this channel.</p> : !c.events.length ? <p className="muted">No event is ahead for this channel.</p> : (
              <div className="mrep__table-wrap">
                <table className="fast__table">
                  <thead><tr><th>Event</th><th>Date</th><th>Week</th><th>Theme</th><th>In plan</th><th>Hours held</th><th>By</th><th>Why</th></tr></thead>
                  <tbody>
                    {c.events.map((e, i) => (
                      <tr key={i}>
                        <td>{e.event}</td><td>{dateText(e.date)}</td><td>{e.launch_week}</td><td>{e.theme || "none"}</td>
                        <td>{e.in_plan ? <Badge tone={e.in_plan === "yes" ? "success" : "neutral"}>{e.in_plan}</Badge> : ""}</td>
                        <td>{e.hours_held}</td><td>{e.source}</td><td>{e.why}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        ))
      )}
    </div>
  );
}
