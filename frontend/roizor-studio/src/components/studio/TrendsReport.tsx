/*
 * The Trends report: what the Trends pipeline wrote to data/out/trends.csv, from /api/media/trends/*.
 * The themes with their records and views, the records by source, and the records themselves with filters.
 */
import { useEffect, useState } from "react";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Loading } from "./Loading";
import { mediaApi } from "@/lib/mediaApi";

type Output = {
  exists: boolean;
  path: string;
  modified: string | null;
  rows: number;
  by_source: Record<string, number>;
  by_region: Record<string, number>;
  themes: { theme: string; records: number; views: number; sources: string[]; latest: string }[];
};
type Rec = { record: string; region: string; source: string; theme: string; title: string; movie: string; names: string; views: string; interest: string; searches: string; date: string; check: string };
const SOURCE_TONE: Record<string, BadgeTone> = { news: "info", youtube: "danger", search: "success", "trending list": "purple" };
const PAGE = 25;
const num = (v: number) => v.toLocaleString("en-US");

export function TrendsReport() {
  const [out, setOut] = useState<Output | null>(null);
  const [error, setError] = useState("");
  const [source, setSource] = useState("");
  const [theme, setTheme] = useState("");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<{ total: number; items: Rec[] } | null>(null);

  useEffect(() => {
    mediaApi<Output>("/trends/output").then(setOut).catch((e: Error) => setError(e.message));
  }, []);
  useEffect(() => setOffset(0), [source, theme, q]);
  useEffect(() => {
    if (!out?.exists) return;
    let live = true;
    const query = new URLSearchParams({ source, theme, q, limit: String(PAGE), offset: String(offset) });
    mediaApi<{ total: number; items: Rec[] }>(`/trends/records?${query}`).then((p) => live && setPage(p)).catch((e: Error) => live && setError(e.message));
    return () => {
      live = false;
    };
  }, [out, source, theme, q, offset]);

  if (error) return <div className="mrep-empty"><h2>The Trends report is unavailable</h2><p>{error}</p></div>;
  if (!out) return <Loading kind="report" label="Loading the Trends report…" />;
  if (!out.exists)
    return (
      <div className="mrep-empty">
        <h2>No trends.csv yet</h2>
        <p>Run the Trends pipeline: it writes {out.path}. The report appears here.</p>
      </div>
    );

  if (out.rows === 0)
    return (
      <div className="mrep-empty">
        <h2>No trend records</h2>
        <p>{out.path} contains no rows. Check the saved collection in data/out/live and the selected regions and sources, then run Trends again.</p>
      </div>
    );

  return (
    <div className="mrep fast">
      <header className="mrep__head">
        <div className="mrep__titles">
          <p className="mrep__eyebrow">Trends</p>
          <h1 className="mrep__h1">What the regions search, watch and read</h1>
          <p className="mrep__meta">
            <span>{out.path}</span>
            <span>{num(out.rows)} records</span>
            {out.modified && <span>written {out.modified.replace("T", " ")}</span>}
          </p>
        </div>
      </header>
      <div className="mrep__kpis">
        {Object.entries(out.by_source).map(([s, n]) => (
          <button key={s} className="mrep__kpi" data-on={source === s} onClick={() => setSource(source === s ? "" : s)} style={{ textAlign: "left", cursor: "pointer" }}>
            <span className="muted small">{s}</span>
            <b>{num(n)}</b>
          </button>
        ))}
        {Object.entries(out.by_region).map(([r, n]) => (
          <div key={r} className="mrep__kpi"><span className="muted small">Region {r}</span><b>{num(n)}</b></div>
        ))}
      </div>

      <section className="mrep__section" aria-labelledby="trends-themes">
        <header className="mrep__section-head"><div><h2 id="trends-themes" className="mrep__h2">Themes</h2><p className="mrep__lead">Choose a theme to filter the records below.</p></div></header>
        <div className="fast__chips">
          {out.themes.slice(0, 40).map((t) => (
            <button key={t.theme} className="fast__chip" data-on={theme === t.theme} onClick={() => setTheme(theme === t.theme ? "" : t.theme)} title={`${num(t.views)} views · ${t.sources.join(", ")} · latest ${t.latest.slice(0, 10)}`}>
              {t.theme}<small>{t.records}</small>
            </button>
          ))}
        </div>
      </section>

      <section className="mrep__section" aria-labelledby="trends-records">
        <header className="mrep__section-head"><div><h2 id="trends-records" className="mrep__h2">Records</h2><p className="mrep__lead">Each row is one video, article, search reading or trending line, with its theme.</p></div></header>
        <div className="fast__chips">
          <input type="search" placeholder="Search the titles" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search the titles" />
          {(source || theme) && <button className="fast__chip" onClick={() => { setSource(""); setTheme(""); }}>Clear filters</button>}
        </div>
        {!page ? <Loading kind="table" label="Loading the records…" /> : (
          <>
            <div className="mrep__table-wrap">
              <table className="fast__table">
                <thead><tr><th>Source</th><th>Title</th><th>Theme</th><th>Film</th><th>Names</th><th>Views</th><th>Date</th><th>Check</th></tr></thead>
                <tbody>
                  {page.items.map((r) => (
                    <tr key={r.record}>
                      <td><Badge tone={SOURCE_TONE[r.source] ?? "neutral"}>{r.source}</Badge></td>
                      <td>{r.title}</td><td>{r.theme}</td><td>{r.movie}</td><td>{r.names}</td>
                      <td>{r.views ? num(Number(r.views)) : r.interest ? `interest ${r.interest}` : r.searches ? `${num(Number(r.searches))} searches` : ""}</td>
                      <td>{r.date.slice(0, 10)}</td><td>{r.check}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="muted small">
              {num(page.total)} records
              {page.total > PAGE && (
                <>
                  {" · "}
                  <button className="alert__link" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Previous</button>
                  {" "}{offset + 1} to {Math.min(offset + PAGE, page.total)}{" "}
                  <button className="alert__link" disabled={offset + PAGE >= page.total} onClick={() => setOffset(offset + PAGE)}>Next</button>
                </>
              )}
            </p>
          </>
        )}
      </section>
    </div>
  );
}
