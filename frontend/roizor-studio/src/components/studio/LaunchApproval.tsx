/*
 * Launch approval: every channel of the language with its week, price and checks, and an Approve button for the programming head.
 * An approval writes the channel's launch JSON to the outbox (POST /api/media/fast/{ws}/launch/approve) and is tied to the results it saw:
 * if the results change afterwards (make refresh-fast, a new run) the row shows "Approval outdated" and can be approved again.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { AlertIcon, CalendarIcon, CheckIcon, ClapperboardIcon, InboxIcon, MailIcon, MegaphoneIcon, RocketIcon, XIcon } from "@/lib/icons";
import { mediaApi } from "@/lib/mediaApi";
import { useSession } from "@/lib/session";
import { Icon } from "./Icon";

type Row = {
  channel_id: string;
  name: string;
  state: string;
  ready: boolean;
  reasons: string[];
  checks: Record<string, boolean>;
  themes?: { theme: string; share_percent: number }[];
  ads: { breaks: number; ads: number; promos: number } | null;
  revenue_usd?: number;
  cost_usd?: number;
  profit_usd?: number;
  titles: number;
  first_day: string | null;
  approval: { approved_by: string; approved_at: string; file: string; outdated: boolean } | null;
};
type Launch = { workspace: string; can_approve: boolean; notify?: string[]; channels: Row[] };
type Mail = { status: "sent" | "saved" | "failed" | "off"; to: string[]; detail: string };

const money = (v?: number) => (v === undefined || v === null ? "–" : `$${Math.round(v).toLocaleString("en-US")}`);
const CHECKS: [string, string][] = [["week_valid", "Valid week"], ["weekend_film", "Weekend film"], ["revenue_above_cost", "Revenue above cost"]];
const when = (iso: string) => new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

export function LaunchApproval({ ws, language }: { ws: string; language: string }) {
  const [data, setData] = useState<Launch | null>(null);
  const [error, setError] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");
  // The channels waiting for the person to confirm in the dialog; nothing is approved before they do
  const [confirming, setConfirming] = useState<string[] | null>(null);
  const [confirmError, setConfirmError] = useState("");

  const load = useCallback(() => {
    mediaApi<Launch>(`/fast/${ws}/launch?language=${language}`)
      .then((d) => {
        setData(d);
        setError("");
      })
      .catch((e: Error) => setError(e.message));
  }, [ws, language]);
  useEffect(() => {
    setData(null);
    setPicked([]);
    setDone("");
    load();
  }, [load]);

  const approvable = (r: Row) => r.ready && (!r.approval || r.approval.outdated);
  const ask = (channels: string[]) => {
    setConfirmError("");
    setConfirming(channels);
  };
  const approve = async (channels: string[]) => {
    setBusy(true);
    setError("");
    setConfirmError("");
    try {
      const out = await mediaApi<{ files: string[]; mail?: Mail }>(`/fast/${ws}/launch/approve`, "POST", { channels });
      const m = out.mail;
      const mailNote = !m || m.status === "off" ? "" : m.status === "sent" ? ` Email sent to ${m.to.join(", ")}.` : ` ${m.detail}`;
      setDone(`Approved ${channels.join(", ")}: ${out.files.length} launch file${out.files.length === 1 ? "" : "s"} written to the outbox.${mailNote}`);
      setPicked([]);
      setConfirming(null);
      load();
    } catch (e) {
      // Stay in the dialog and say what went wrong there, where the person is looking
      setConfirmError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (error && !data) return <p className="muted">{error}</p>;
  if (!data) return <p className="muted">Loading the launch table…</p>;
  const toggle = (id: string) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  return (
    <>
      {ws === "fast" && <p className="fr-sec__lead">These are the current results. They change when they are refreshed, and an approval is tied to the version it saw.</p>}
      {!data.can_approve && <p className="fr-sec__lead">Only the programming head can approve a launch. You can read the table.</p>}
      <div className="fr-table-wrap">
        <table className="fr-table fr-table--launch">
          <thead>
            <tr>
              {data.can_approve && <th aria-label="Select" />}
              <th>Channel</th>
              <th>Launch week</th>
              <th>Themes</th>
              <th className="num">Ads · promos</th>
              <th className="num">Revenue (simulated)</th>
              <th className="num">Cost</th>
              <th className="num">Profit</th>
              <th>Checks</th>
              <th>Approval</th>
            </tr>
          </thead>
          <tbody>
            {data.channels.map((r) => (
              <tr key={r.channel_id}>
                {data.can_approve && (
                  <td>
                    <input type="checkbox" aria-label={`Select ${r.channel_id}`} disabled={!approvable(r) || busy} checked={picked.includes(r.channel_id)} onChange={() => toggle(r.channel_id)} />
                  </td>
                )}
                <td><div className="fr-theme"><b>{r.channel_id}</b><small>{r.name}</small></div></td>
                <td>{r.first_day ?? "–"}</td>
                <td><span className="fr-chips">{(r.themes ?? []).map((t) => <span key={t.theme}>{`${t.theme} ${t.share_percent}%`}</span>)}</span></td>
                <td className="num">{r.ads ? `${r.ads.ads.toLocaleString("en-US")} · ${r.ads.promos.toLocaleString("en-US")}` : "–"}</td>
                <td className="num">{money(r.revenue_usd)}</td>
                <td className="num">{money(r.cost_usd)}</td>
                <td className="num">{money(r.profit_usd)}</td>
                <td>
                  {r.ready ? (
                    <span className="fr-chips">{CHECKS.map(([k, label]) => <span key={k}>{label}</span>)}</span>
                  ) : (
                    <div className="fr-theme">
                      <Badge tone="danger" dot>Held back</Badge>
                      <small>{r.reasons.join("; ")}</small>
                    </div>
                  )}
                </td>
                <td>
                  {r.approval && !r.approval.outdated ? (
                    <div className="fr-theme"><Badge tone="success" dot>Approved</Badge><small>{`${r.approval.approved_by}, ${when(r.approval.approved_at)} · ${r.approval.file}`}</small></div>
                  ) : (
                    <div className="fr-theme">
                      {r.approval?.outdated && <Badge tone="warning" dot>Approval outdated: results changed</Badge>}
                      {data.can_approve ? (
                        <Button size="sm" variant="primary" className="la-approve" icon={<Icon icon={RocketIcon} />} disabled={!r.ready || busy} onClick={() => ask([r.channel_id])}>Approve</Button>
                      ) : (
                        <Badge tone="neutral">Awaiting approval</Badge>
                      )}
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {data.can_approve && (
        <div className="fr-sec__lead">
          <Button size="sm" variant="primary" icon={<Icon icon={RocketIcon} />} disabled={!picked.length || busy} onClick={() => ask(picked)}>{`Approve selected (${picked.length})`}</Button>
        </div>
      )}
      {done && <p role="status" className="fr-sec__lead">{done}</p>}
      {error && <p role="alert" className="muted">{error}</p>}
      {confirming && (
        <ConfirmLaunch
          rows={data.channels.filter((r) => confirming.includes(r.channel_id))}
          current={ws === "fast"}
          notify={data.notify ?? []}
          busy={busy}
          error={confirmError}
          onCancel={() => !busy && setConfirming(null)}
          onConfirm={() => approve(confirming)}
        />
      )}
    </>
  );
}

/** The check before a launch is approved: every figure the approval is based on, and what approving does */
function ConfirmLaunch({ rows, current, notify, busy, error, onCancel, onConfirm }: {
  rows: Row[];
  current: boolean;
  notify: string[];
  busy: boolean;
  error: string;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const session = useSession();
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
    // Cancel gets the focus: approving is the deliberate second step, never what Enter does by accident
    cancelRef.current?.focus();
    return () => d?.close();
  }, []);
  const many = rows.length > 1;
  const sum = (k: "revenue_usd" | "cost_usd" | "profit_usd") => rows.reduce((n, r) => n + (r[k] ?? 0), 0);
  const files = `${rows.length} launch file${many ? "s" : ""}`;
  const outdated = rows.some((r) => r.approval?.outdated);

  return (
    <dialog
      ref={ref}
      className="la-modal"
      aria-labelledby="la-modal-title"
      aria-describedby="la-modal-desc"
      onCancel={(e) => { e.preventDefault(); onCancel(); }}
      onClick={(e) => { if (e.target === e.currentTarget) onCancel(); }}
    >
      <div className="la-modal__card">
        <header className="la-modal__head">
          <span className="la-modal__icon" aria-hidden><Icon icon={RocketIcon} size={20} /></span>
          <div className="la-modal__titles">
            <h2 id="la-modal-title">{many ? `Approve the launch of ${rows.length} channels?` : `Approve the launch of ${rows[0].channel_id}?`}</h2>
            <p id="la-modal-desc">{`Approving writes ${files} to the outbox, ready for the channel${many ? "s" : ""} to go on air. Check the figures below first.`}</p>
          </div>
          <button type="button" className="la-modal__x" aria-label="Close" disabled={busy} onClick={onCancel}><Icon icon={XIcon} size={16} /></button>
        </header>

        <div className="la-modal__body">
          {rows.map((r) => (
            <section key={r.channel_id} className="la-ch" aria-label={`${r.channel_id} ${r.name}`}>
              <div className="la-ch__head">
                <div>
                  <b>{r.channel_id}</b> <span>{r.name}</span>
                  {r.state && <small>{r.state}</small>}
                </div>
                {r.approval?.outdated ? <Badge tone="warning" dot>Approved before; results changed</Badge> : <Badge tone="success" dot>Ready</Badge>}
              </div>
              <dl className="la-ch__facts">
                <div><dt><Icon icon={CalendarIcon} size={14} />Launch week</dt><dd>{r.first_day ? `From ${new Date(`${r.first_day}T00:00:00`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" })}` : "–"}</dd></div>
                <div><dt><Icon icon={ClapperboardIcon} size={14} />Titles on air</dt><dd>{r.titles.toLocaleString("en-US")}</dd></div>
                <div><dt><Icon icon={MegaphoneIcon} size={14} />Ads · promos</dt><dd>{r.ads ? `${r.ads.ads.toLocaleString("en-US")} · ${r.ads.promos.toLocaleString("en-US")} in ${r.ads.breaks.toLocaleString("en-US")} breaks` : "–"}</dd></div>
              </dl>
              {!!r.themes?.length && (
                <div className="la-ch__themes">
                  <span className="la-ch__label">Themes</span>
                  <span className="la-share" role="img" aria-label={r.themes.map((t) => `${t.theme} ${t.share_percent}%`).join(", ")}>
                    {r.themes.map((t) => <i key={t.theme} style={{ flexGrow: t.share_percent }} />)}
                    {(() => { const rest = 100 - r.themes.reduce((n, t) => n + t.share_percent, 0); return rest > 0.5 ? <i className="la-share__rest" style={{ flexGrow: rest }} title={`Other programming ${Math.round(rest)}%`} /> : null; })()}
                  </span>
                  <span className="fr-chips">{r.themes.map((t) => <span key={t.theme}>{`${t.theme} ${t.share_percent}%`}</span>)}</span>
                </div>
              )}
              <div className="la-money">
                <div><span>Revenue</span><b>{money(r.revenue_usd)}</b><small>simulated</small></div>
                <div><span>Cost</span><b>{money(r.cost_usd)}</b></div>
                <div data-tone={(r.profit_usd ?? 0) >= 0 ? "up" : "down"}><span>Profit</span><b>{money(r.profit_usd)}</b></div>
              </div>
              <ul className="la-checks" aria-label="Checks">
                {CHECKS.map(([k, label]) => (
                  <li key={k} data-ok={r.checks?.[k] !== false || undefined}><Icon icon={r.checks?.[k] === false ? XIcon : CheckIcon} size={13} />{label}</li>
                ))}
              </ul>
            </section>
          ))}

          {many && (
            <div className="la-total">
              <span>{`All ${rows.length} channels`}</span>
              <span>Revenue <b>{money(sum("revenue_usd"))}</b></span>
              <span>Cost <b>{money(sum("cost_usd"))}</b></span>
              <span>Profit <b>{money(sum("profit_usd"))}</b></span>
            </div>
          )}

          <ul className="la-notes">
            <li><Icon icon={InboxIcon} size={14} />{`${files} go${many ? "" : "es"} to the outbox, signed with your name and the time.`}</li>
            {!!notify.length && (
              <li><Icon icon={MailIcon} size={14} /><span>An email with the summary and the launch file{many ? "s" : ""} goes to <span className="la-notes__to">{notify.map((a) => <b key={a}>{a}</b>)}</span></span></li>
            )}
            <li><Icon icon={AlertIcon} size={14} />{current ? "These are the current results. If they're refreshed, this approval is marked outdated and needs approving again." : "The approval is tied to this run's results. If they change, it's marked outdated and needs approving again."}</li>
            {outdated && <li><Icon icon={AlertIcon} size={14} />An earlier approval is replaced by this one.</li>}
          </ul>

          {error && <p className="la-modal__error" role="alert"><Icon icon={AlertIcon} size={14} />{error}</p>}
        </div>

        <footer className="la-modal__foot">
          <span className="la-modal__who">{session ? `Approving as ${session.name || session.email}` : ""}</span>
          <Button ref={cancelRef} variant="secondary" disabled={busy} onClick={onCancel}>Cancel</Button>
          <Button variant="primary" loading={busy} icon={<Icon icon={RocketIcon} />} onClick={onConfirm}>
            {busy ? "Approving…" : many ? `Approve ${rows.length} channels` : `Approve ${rows[0].channel_id}`}
          </Button>
        </footer>
      </div>
    </dialog>
  );
}
