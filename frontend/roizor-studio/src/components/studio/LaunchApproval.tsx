/*
 * Launch approval: every channel of the language with its week, price and checks, and an Approve button for the programming head.
 * An approval writes the channel's launch JSON to the outbox (POST /api/media/fast/{ws}/launch/approve) and is tied to the results it saw:
 * if the results change afterwards (make refresh-fast, a new run) the row shows "Approval outdated" and can be approved again.
 */
import { useCallback, useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { mediaApi } from "@/lib/mediaApi";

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
type Launch = { workspace: string; can_approve: boolean; channels: Row[] };

const money = (v?: number) => (v === undefined || v === null ? "–" : `$${Math.round(v).toLocaleString("en-US")}`);
const CHECKS: [string, string][] = [["week_valid", "Valid week"], ["weekend_film", "Weekend film"], ["revenue_above_cost", "Revenue above cost"]];
const when = (iso: string) => new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

export function LaunchApproval({ ws, language }: { ws: string; language: string }) {
  const [data, setData] = useState<Launch | null>(null);
  const [error, setError] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");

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
  const approve = async (channels: string[]) => {
    setBusy(true);
    setError("");
    try {
      const out = await mediaApi<{ files: string[] }>(`/fast/${ws}/launch/approve`, "POST", { channels });
      setDone(`Approved ${channels.join(", ")}: ${out.files.length} launch file${out.files.length === 1 ? "" : "s"} written to the outbox.`);
      setPicked([]);
      load();
    } catch (e) {
      setError((e as Error).message);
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
        <table className="fr-table">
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
                        <Button size="sm" variant="secondary" disabled={!r.ready || busy} onClick={() => approve([r.channel_id])}>Approve</Button>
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
          <Button size="sm" disabled={!picked.length || busy} onClick={() => approve(picked)}>{`Approve selected (${picked.length})`}</Button>
        </div>
      )}
      {done && <p role="status" className="fr-sec__lead">{done}</p>}
      {error && <p role="alert" className="muted">{error}</p>}
    </>
  );
}
