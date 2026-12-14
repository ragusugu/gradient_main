/*
 * The FAST channel report, read from the FAST pipeline's out folder through /api/media/fast/*.
 *
 * 1 Language    Tamil, Telugu, Malayalam, Kannada. Only Tamil has data now; the others say so.
 * 2 Trends      the themes of the chosen language (trend, event and predict sources), what the filters decided, who plans them
 * 3 Channels    one card for each channel of the language
 * 4 Channel     its themes, the 7-day timeline, the ads by daypart, the ladder
 *
 * Every figure comes from the files of the workspace "fast" (data/out/out); nothing is estimated here.
 */
import { useEffect, useMemo, useState } from "react";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Loading } from "./Loading";
import { mediaApi } from "@/lib/mediaApi";

const PALETTE = ["#4f8cff", "#f59e0b", "#10b981", "#ec4899", "#8b5cf6", "#06b6d4", "#ef4444"];
const DAY_MIN = 1440;

type Lang = { code: string; name: string };
type Card = {
  channel_id: string;
  name: string;
  language_name: string;
  state: string;
  genres: string;
  description: string;
  planned_themes: string[];
  open_slot_percent: number | null;
  week: { ok: boolean; shares: Record<string, number>; days_by_agent: number } | null;
  ads: { breaks: number; spots: number; ads: number; promos: number; tiers: Record<string, number>; revenue_usd_dummy: number } | null;
  ladder: Record<string, number> | null;
};
type Overview = { as_of: string | null; launch_week: string[] | null; channels: Card[] };
type Theme = {
  rank: number;
  theme: string;
  source: string;
  region: string;
  score: number | null;
  people: string;
  latest_event_date: string;
  windows: string;
  description: string;
  stage1: string;
  stage1_reason: string;
  stage2: string;
  stage2_reason: string;
  final: string;
  planned_on: string[];
};
type Airing = Record<string, string>;
type Detail = {
  plan: { accepted: { theme: string; on_air_hours: number; share_percent: number }[]; skipped: { theme: string; reason: string }[]; open_slot_percent: number } | null;
  week: { weekend_peak_films: { date: string; title_id: string | null; title: string | null; theme: string | null; starts: string | null }[]; days: { day: number; date: string; source: string; ok: boolean }[]; week_check: { ok: boolean; errors?: string[]; share_percent: Record<string, number> } } | null;
  slots: { movies: { all: { best_slot: string } }; episodes: { all: { best_slot: string } } } | null;
  ads: { by_daypart: Record<string, { ads: number; gold: number; silver: number; bronze: number; revenue: number }>; tiers: Record<string, number>; ads: number; promos: number; revenue_usd_dummy: number } | null;
};
type LadderRow = { key: string; title: string; kind: string; status: string; strikes: string; paused_until: string; airings: string; judged_score: string; reason: string };

const SOURCE_TONE: Record<string, BadgeTone> = { trends: "info", event: "success", predict: "purple" };
const STATUS_TONE: Record<string, BadgeTone> = { retired: "danger", paused: "warning", retry: "info", active: "success" };
const DAYPARTS = ["late night", "early morning", "morning", "afternoon", "evening", "prime time", "night"];
const pct = (v: number, of: number) => (of ? `${Math.round((100 * v) / of)}%` : "0%");
const money = (v: number) => `$${Math.round(v).toLocaleString("en-US")}`;
const dateText = (iso: string | null | undefined) => (iso ? new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "");

function useGet<T>(path: string | null): { data: T | null; error: string } {
  const [state, setState] = useState<{ path: string | null; data: T | null; error: string }>({ path: null, data: null, error: "" });
  useEffect(() => {
    if (!path) return;
    let live = true;
    mediaApi<T>(path)
      .then((data) => live && setState({ path, data, error: "" }))
      .catch((e: Error) => live && setState({ path, data: null, error: e.message }));
    return () => {
      live = false;
    };
  }, [path]);
  // data of an older request is not shown for a new path
  return state.path === path ? { data: state.data, error: state.error } : { data: null, error: "" };
}

function Section({ id, title, lead, children }: { id: string; title: string; lead?: string; children: React.ReactNode }) {
  return (
    <section className="mrep__section" aria-labelledby={id}>
      <header className="mrep__section-head">
        <div>
          <h2 id={id} className="mrep__h2">{title}</h2>
          {lead && <p className="mrep__lead">{lead}</p>}
        </div>
      </header>
      {children}
    </section>
  );
}

export function FastReport({ preferred = "" }: { preferred?: string }) {
  const workspaces = useGet<{ id: string; label: string }[]>("/fast/workspaces");
  const [picked, setPicked] = useState("");
  const WS = picked || (workspaces.data?.some((w) => w.id === preferred) ? preferred : "fast");
  const setup = useGet<{ languages: Lang[] }>("/fast/setup");
  const languages = setup.data?.languages ?? [];
  const [language, setLanguage] = useState("ta");
  const [source, setSource] = useState("all");
  const [channelId, setChannelId] = useState("");

  // one small request for each language, so a chip can say whether it has data
  const ta = useGet<Overview>(`/fast/${WS}/overview?language=ta`);
  const te = useGet<Overview>(`/fast/${WS}/overview?language=te`);
  const ml = useGet<Overview>(`/fast/${WS}/overview?language=ml`);
  const kn = useGet<Overview>(`/fast/${WS}/overview?language=kn`);
  const overviews: Record<string, Overview | null> = { ta: ta.data, te: te.data, ml: ml.data, kn: kn.data };
  const overview = overviews[language];
  const errors: Record<string, string> = { ta: ta.error, te: te.error, ml: ml.error, kn: kn.error };
  const hasData = (code: string) => !!overviews[code]?.channels.some((c) => c.planned_themes.length > 0);

  const themes = useGet<Theme[]>(`/fast/${WS}/themes?language=${language}`);
  const shown = (themes.data ?? []).filter((t) => source === "all" || t.source === source);
  const langName = languages.find((l) => l.code === language)?.name ?? language;

  useEffect(() => {
    setChannelId("");
    setSource("all");
  }, [language]);
  useEffect(() => {
    if (!channelId && overview) setChannelId(overview.channels.find((c) => c.week)?.channel_id ?? overview.channels[0]?.channel_id ?? "");
  }, [overview, channelId]);

  if (setup.error) return <div className="mrep-empty"><h2>The FAST report is unavailable</h2><p>{setup.error}</p></div>;
  if (!setup.data) return <Loading kind="report" label="Loading the FAST channel report…" />;

  return (
    <div className="mrep fast">
      <header className="mrep__head">
        <div className="mrep__titles">
          <p className="mrep__eyebrow">FAST channel report</p>
          <h1 className="mrep__h1">{langName} FAST channels</h1>
          <p className="mrep__meta">
            {workspaces.data && workspaces.data.length > 1 ? null : <span>Data from the FAST pipeline's out folder</span>}
            {workspaces.data && workspaces.data.length > 1 && (
              <label>
                Data{" "}
                <select value={WS} onChange={(e) => { setPicked(e.target.value); setChannelId(""); }}>
                  {workspaces.data.map((w) => <option key={w.id} value={w.id}>{w.label}</option>)}
                </select>
              </label>
            )}
            {overview?.as_of && <span>as of {dateText(overview.as_of)}</span>}
            {overview?.launch_week && <span>launch week {dateText(overview.launch_week[0])} to {dateText(overview.launch_week[1])}</span>}
          </p>
        </div>
      </header>

      <div className="fast__langs" role="tablist" aria-label="Language">
        {languages.map((l) => (
          <button key={l.code} role="tab" aria-selected={l.code === language} className="fast__lang" data-on={l.code === language} data-empty={!hasData(l.code)} onClick={() => setLanguage(l.code)}>
            <span>{l.name}</span>
            <small>{errors[l.code] ? "Unavailable" : !overviews[l.code] ? "Loading…" : hasData(l.code) ? `${overviews[l.code]?.channels.length ?? 0} channels` : "no data yet"}</small>
          </button>
        ))}
      </div>

      {errors[language] ? <p role="alert">{errors[language]}</p> : !hasData(language) && overview ? (
        <div className="mrep-empty">
          <h2>No {langName} data yet</h2>
          <p>The FAST pipeline has only been run for Tamil. When it is run for {langName}, its trends, channels and weeks appear here.</p>
        </div>
      ) : (
        <>
          <Section id="fast-trends" title={`${langName} trends`} lead="The themes the pipeline started from, what the filters decided, and the channels that plan them.">
            <div className="fast__chips">
              {["all", "trends", "event", "predict"].map((s) => (
                <button key={s} className="fast__chip" data-on={source === s} onClick={() => setSource(s)}>
                  {s === "all" ? "All" : s[0].toUpperCase() + s.slice(1)}
                  <small>{s === "all" ? (themes.data ?? []).length : (themes.data ?? []).filter((t) => t.source === s).length}</small>
                </button>
              ))}
            </div>
            {themes.error ? <p className="muted">{themes.error}</p> : !themes.data ? <Loading kind="cards" label="Loading the trends…" /> : (
              <div className="fast__themes">
                {shown.map((t) => (
                  <article key={t.theme} className="fast__theme" data-final={t.final}>
                    <header>
                      <b>{t.theme}</b>
                      <Badge tone={SOURCE_TONE[t.source] ?? "neutral"}>{t.source}</Badge>
                    </header>
                    <p>{t.description}</p>
                    <dl>
                      {t.score !== null && <><dt>Trend score</dt><dd>{t.score}</dd></>}
                      {t.latest_event_date && <><dt>Latest event</dt><dd>{dateText(t.latest_event_date)}</dd></>}
                      {t.windows && <><dt>Live</dt><dd>{t.windows.split("; ").slice(0, 2).join(", ")}{t.windows.split("; ").length > 2 ? " …" : ""}</dd></>}
                      {t.people && <><dt>People</dt><dd>{t.people.split("; ").slice(0, 3).map((p) => p.split(":")[0]).join(", ")}</dd></>}
                    </dl>
                    <footer>
                      <Badge tone={t.final === "keep" ? "success" : "danger"}>{t.final === "keep" ? "kept" : `dropped at ${t.stage1 === "drop" ? "stage 1" : "stage 2"}`}</Badge>
                      {t.final === "keep" ? (
                        <span className="muted small">{t.planned_on.length ? `planned on ${t.planned_on.join(", ")}` : "not planned this week"}</span>
                      ) : (
                        <span className="muted small">{t.stage1 === "drop" ? t.stage1_reason : t.stage2_reason}</span>
                      )}
                    </footer>
                  </article>
                ))}
                {!shown.length && <p className="muted">No {source} themes for {langName}.</p>}
              </div>
            )}
          </Section>

          <Section id="fast-channels" title="Channels" lead="Choose a channel to see its themes, week, ads and ladder.">
            {!overview ? <Loading kind="cards" label="Loading the channels…" /> : (
              <div className="fast__cards">
                {overview.channels.map((c) => (
                  <button key={c.channel_id} className="fast__card" data-on={c.channel_id === channelId} onClick={() => setChannelId(c.channel_id)}>
                    <header>
                      <b>{c.channel_id} · {c.name}</b>
                      {c.week ? <Badge tone={c.week.ok ? "success" : "danger"}>{c.week.ok ? "week valid" : "week not valid"}</Badge> : <Badge>no week</Badge>}
                    </header>
                    <small className="muted">{c.genres.replace("|", " · ")}</small>
                    <p>{c.planned_themes.length ? c.planned_themes.join(", ") : "No theme reaches the share of the week it needs."}</p>
                    <footer>
                      {c.ads && <span>{c.ads.ads.toLocaleString("en-US")} ads · {money(c.ads.revenue_usd_dummy)}</span>}
                      {c.ladder && <span>{c.ladder.retired + c.ladder.paused} resting</span>}
                    </footer>
                  </button>
                ))}
              </div>
            )}
          </Section>

          {channelId && <ChannelDetail key={`${WS}-${channelId}`} WS={WS} id={channelId} card={overview?.channels.find((c) => c.channel_id === channelId)} />}
        </>
      )}
    </div>
  );
}

function ChannelDetail({ id, card, WS }: { id: string; card?: Card; WS: string }) {
  const detail = useGet<Detail>(`/fast/${WS}/channels/${id}`);
  const week = useGet<{ airings: Airing[] }>(`/fast/${WS}/channels/${id}/week`);
  const ladder = useGet<LadderRow[]>(`/fast/${WS}/channels/${id}/ladder`);
  const d = detail.data;
  const themes = useMemo(() => (d?.plan?.accepted ?? []).map((a) => a.theme), [d]);
  const colour = (t: string) => PALETTE[Math.max(0, themes.indexOf(t)) % PALETTE.length];
  const peaks = new Set((d?.week?.weekend_peak_films ?? []).map((p) => p.title_id));
  const days = useMemo(() => {
    const out: { date: string; weekday: string; rows: Airing[] }[] = [];
    for (const r of week.data?.airings ?? []) {
      let day = out.find((x) => x.date === r.date);
      if (!day) out.push((day = { date: r.date, weekday: r.weekday, rows: [] }));
      day.rows.push(r);
    }
    return out;
  }, [week.data]);
  const resting = (ladder.data ?? []).filter((r) => r.status !== "active");

  if (detail.error) return <p className="muted">{detail.error}</p>;
  if (!d) return <Loading kind="cards" label="Loading the channel…" />;

  return (
    <>
      <Section id="fast-plan" title={`${id} · ${card?.name ?? ""}`} lead="The themes the week is planned on, by the 20% rule: a theme needs its titles to fill at least a fifth of the week.">
        <div className="fast__plan">
          {d.plan?.accepted.map((a) => (
            <div key={a.theme} className="fast__planrow">
              <span><i style={{ background: colour(a.theme) }} />{a.theme}</span>
              <div className="fast__bar"><div style={{ width: `${Math.min(100, a.share_percent)}%`, background: colour(a.theme) }} /></div>
              <b>{a.share_percent}% of the week available</b>
              {d.week?.week_check.share_percent[a.theme] !== undefined && <small>{d.week.week_check.share_percent[a.theme]}% scheduled</small>}
            </div>
          ))}
          {d.plan?.skipped.map((s) => (
            <div key={s.theme} className="fast__planrow fast__planrow--skip"><span>{s.theme}</span><small>skipped: {s.reason}</small></div>
          ))}
          {d.plan && d.plan.open_slot_percent > 0 && <p className="muted small">Open slot: {d.plan.open_slot_percent}% of the week is left for others to fill.</p>}
          {d.slots && <p className="muted small">Best daypart: films {d.slots.movies.all.best_slot}, episodes {d.slots.episodes.all.best_slot}.</p>}
        </div>
      </Section>

      {d.week && (
        <Section id="fast-week" title="The week" lead="Seven days on a 24-hour axis, coloured by theme. A black outline marks the film that opens weekend prime time.">
          <div className="fast__legend">{themes.map((t) => <span key={t}><i style={{ background: colour(t) }} />{t}</span>)}</div>
          <div className="fast__axis"><span>00</span><span>06</span><span>12</span><span>18</span><span>24</span></div>
          {!d.week.week_check.ok && d.week.week_check.errors?.map((message) => (
            <p key={message} role="alert">Schedule check failed: {message}</p>
          ))}
          {week.error ? <p className="muted">{week.error}</p> : !week.data ? <Loading kind="timeline" label="Loading the week…" /> : days.map((day) => {
            const meta = d.week?.days.find((x) => x.date === day.date);
            return (
              <div key={day.date} className="fast__day">
                <span>{day.weekday.slice(0, 3)} {day.date.slice(8)}</span>
                <div className="fast__track">
                  {day.rows.map((r) => {
                    const from = Number(r.start) - Number(r.day) * DAY_MIN;
                    const len = Math.min(Number(r.end) - Number(r.start), DAY_MIN - from);
                    return (
                      <div
                        key={r.start}
                        className="fast__seg"
                        data-peak={r.kind === "film" && peaks.has(r.title_id)}
                        style={{ left: `${(100 * from) / DAY_MIN}%`, width: `${(100 * len) / DAY_MIN}%`, background: colour(r.theme) }}
                        title={`${r.title} (${r.kind}, ${r.theme})\n${r.start_clock.slice(-5)} to ${r.end_clock.slice(-5)} · ${r.daypart}\n${r.breaks} breaks, ${r.ad_min} ad minutes`}
                      />
                    );
                  })}
                </div>
                <small>{meta ? `${meta.source}${meta.ok ? "" : " · not valid"}` : ""}</small>
              </div>
            );
          })}
          <ul className="fast__peaks">
            {d.week.weekend_peak_films.filter((p) => p.title).map((p) => <li key={p.date}>{p.starts}: <b>{p.title}</b> ({p.theme})</li>)}
          </ul>
        </Section>
      )}

      {d.ads && (
        <Section id="fast-ads" title="Ads" lead="Spots with an ad or a promo in every break, and how the ads split into gold (new ad, highest price), silver (existing) and bronze (regular). Prices and fill rates are dummy values.">
          <div className="mrep__kpis">
            <div className="mrep__kpi"><span className="muted small">Ads</span><b>{d.ads.ads.toLocaleString("en-US")}</b></div>
            <div className="mrep__kpi"><span className="muted small">Promos</span><b>{d.ads.promos.toLocaleString("en-US")}</b></div>
            <div className="mrep__kpi"><span className="muted small">Gold · silver · bronze</span><b>{d.ads.tiers.gold} · {d.ads.tiers.silver} · {d.ads.tiers.bronze}</b></div>
            <div className="mrep__kpi"><span className="muted small">Revenue (dummy)</span><b>{money(d.ads.revenue_usd_dummy)}</b></div>
          </div>
          <div className="mrep__table-wrap">
            <table className="fast__table">
              <thead><tr><th>Daypart</th><th>Ads</th><th>Gold</th><th>Silver</th><th>Bronze</th><th>Revenue</th></tr></thead>
              <tbody>
                {DAYPARTS.filter((p) => d.ads?.by_daypart[p]).map((p) => {
                  const r = d.ads!.by_daypart[p];
                  return <tr key={p}><td>{p}</td><td>{r.ads}</td><td>{pct(r.gold, r.ads)}</td><td>{pct(r.silver, r.ads)}</td><td>{pct(r.bronze, r.ads)}</td><td>{money(r.revenue)}</td></tr>;
                })}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      <Section id="fast-ladder" title="Ladder" lead="A title that performs poorly rests, gets another try, and is retired if it is still poor.">
        {ladder.error ? <p className="muted">{ladder.error}</p> : !ladder.data ? <Loading kind="table" label="Loading the ladder…" /> : !resting.length ? <p className="muted">Every title is active.</p> : (
          <div className="mrep__table-wrap">
            <table className="fast__table">
              <thead><tr><th>Title</th><th>Status</th><th>Strikes</th><th>Airings</th><th>Score</th><th>Why</th></tr></thead>
              <tbody>
                {resting.map((r) => (
                  <tr key={r.key}><td>{r.title}{r.kind !== "film" ? " (series)" : ""}</td><td><Badge tone={STATUS_TONE[r.status] ?? "neutral"}>{r.status}</Badge></td><td>{r.strikes}</td><td>{r.airings}</td><td>{r.judged_score}</td><td>{r.reason}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>

    </>
  );
}
