"""The email sent when the programming head approves a FAST launch.

Settings come from the environment (.env, loaded by server.py):

    LAUNCH_MAIL_TO      who gets the email, comma separated
    SMTP_HOST           the mail server; without it the email is not sent but saved next to the launch files
    SMTP_PORT           587 (STARTTLS, the default) or 465 (SSL)
    SMTP_USER           sign-in name for the server, when it asks for one
    SMTP_PASSWORD       its password or app password
    SMTP_FROM           the sender; defaults to SMTP_USER

The standard library sends it (smtplib), so there is nothing to install. The mail never blocks an approval: the launch files are
written first, and the result says whether the email went out, was only saved, or failed.
"""

from __future__ import annotations

import html
import os
import smtplib
import ssl
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import Any


def recipients() -> list[str]:
    return [a.strip() for a in os.environ.get("LAUNCH_MAIL_TO", "").split(",") if a.strip()]


def _money(v: Any) -> str:
    return "–" if v is None else f"${round(float(v)):,}"


def _day(iso: str | None) -> str:
    if not iso:
        return "–"
    return datetime.fromisoformat(iso).strftime("%a %-d %b %Y")


CHECKS = (("week_valid", "Valid week"), ("weekend_film", "Weekend film"), ("revenue_above_cost", "Revenue above cost"))


def _channel_lines(p: dict) -> list[str]:
    ads = p.get("ads") or {}
    themes = ", ".join(f"{t['theme']} {t['share_percent']}%" for t in p.get("themes") or []) or "–"
    checks = ", ".join(label for k, label in CHECKS if (p.get("checks") or {}).get(k))
    return [
        f"{p['channel_id']} · {p.get('name', '')}",
        f"  Launch week:  from {_day((p.get('launch_week') or {}).get('first_day'))}",
        f"  Themes:       {themes}",
        f"  Ads · promos: {ads.get('ads', '–')} · {ads.get('promos', '–')} in {ads.get('breaks', '–')} breaks",
        f"  Revenue:      {_money(p.get('revenue_usd'))} (simulated)   Cost: {_money(p.get('cost_usd'))}   Profit: {_money(p.get('profit_usd'))}",
        f"  Checks:       {checks or '–'}",
    ]


def _channel_html(p: dict, file: str) -> str:
    e = html.escape
    ads = p.get("ads") or {}
    themes = "".join(
        f'<span style="display:inline-block;margin:0 4px 4px 0;padding:2px 8px;border:1px solid #e4e0ec;border-radius:6px;font-size:12px">{e(t["theme"])} {t["share_percent"]}%</span>'
        for t in p.get("themes") or []
    )
    checks = "".join(
        f'<span style="display:inline-block;margin:0 4px 4px 0;padding:2px 9px;border-radius:999px;background:#e9f6ed;color:#166534;font-size:12px;font-weight:600">✓ {label}</span>'
        for k, label in CHECKS if (p.get("checks") or {}).get(k)
    )
    profit = p.get("profit_usd") or 0
    cell = 'style="padding:6px 0;color:#6b6b6b;font-size:13px;width:130px;vertical-align:top"'
    val = 'style="padding:6px 0;font-size:13px;font-weight:600"'
    return f"""
<div style="border:1px solid #ececec;border-radius:12px;padding:16px 18px;margin:0 0 12px">
  <div style="font-size:15px;font-weight:700;margin-bottom:8px">{e(p['channel_id'])} · {e(p.get('name', ''))}
    <span style="font-weight:400;color:#6b6b6b;font-size:12px">{e(p.get('state', ''))}</span></div>
  <table style="border-collapse:collapse;width:100%">
    <tr><td {cell}>Launch week</td><td {val}>From {e(_day((p.get('launch_week') or {}).get('first_day')))}</td></tr>
    <tr><td {cell}>Themes</td><td style="padding:6px 0">{themes or '–'}</td></tr>
    <tr><td {cell}>Ads · promos</td><td {val}>{ads.get('ads', '–'):,} · {ads.get('promos', '–'):,} in {ads.get('breaks', '–'):,} breaks</td></tr>
    <tr><td {cell}>Revenue</td><td {val}>{_money(p.get('revenue_usd'))} <span style="font-weight:400;color:#6b6b6b">simulated</span></td></tr>
    <tr><td {cell}>Cost</td><td {val}>{_money(p.get('cost_usd'))}</td></tr>
    <tr><td {cell}>Profit</td><td style="padding:6px 0;font-size:13px;font-weight:700;color:{'#166534' if profit >= 0 else '#c4320a'}">{_money(profit)}</td></tr>
    <tr><td {cell}>Checks</td><td style="padding:6px 0">{checks or '–'}</td></tr>
    <tr><td {cell}>Launch file</td><td style="padding:6px 0;font-size:12px;font-family:ui-monospace,Menlo,monospace">{e(file)}</td></tr>
  </table>
</div>"""


def build(packages: list[dict], files: list[Path], approver: str, workspace: str, to: list[str], sender: str) -> EmailMessage:
    many = len(packages) > 1
    first = packages[0]
    week = _day((first.get("launch_week") or {}).get("first_day"))
    subject = (
        f"Launch approved: {len(packages)} FAST channels, week of {week}"
        if many
        else f"Launch approved: {first['channel_id']} {first.get('name', '')}, week of {week}"
    )
    when = datetime.now(UTC).strftime("%-d %b %Y, %H:%M UTC")
    source = "the current results" if workspace == "fast" else f"run {workspace[:8]}"
    total = lambda k: sum(float(p.get(k) or 0) for p in packages)  # noqa: E731

    text = [f"{approver} approved the launch of {len(packages)} FAST channel{'s' if many else ''} on {when}, from {source}.", ""]
    for p in packages:
        text += _channel_lines(p) + [""]
    if many:
        text += [f"All channels: revenue {_money(total('revenue_usd'))}, cost {_money(total('cost_usd'))}, profit {_money(total('profit_usd'))}", ""]
    text += [f"The launch file{'s are' if many else ' is'} attached and in the outbox: " + ", ".join(f.name for f in files) + ".",
             "If the results change, the approval is marked outdated in ROIzor Studio and has to be given again."]

    e = html.escape
    totals = (
        f'<div style="padding:10px 14px;border-radius:10px;background:#f3f2f5;font-size:13px;margin:0 0 12px">'
        f'<b>All {len(packages)} channels</b> &nbsp; Revenue <b>{_money(total("revenue_usd"))}</b> &nbsp; Cost <b>{_money(total("cost_usd"))}</b>'
        f' &nbsp; Profit <b>{_money(total("profit_usd"))}</b></div>'
        if many else ""
    )
    body = f"""<!doctype html><html><body style="margin:0;background:#f6f5f8;font-family:-apple-system,Segoe UI,Inter,Arial,sans-serif;color:#171717">
<div style="max-width:620px;margin:0 auto;padding:24px 16px">
  <div style="background:#ffffff;border:1px solid #ececec;border-radius:16px;padding:24px">
    <div style="font-size:12px;font-weight:700;letter-spacing:.04em;color:#5c0099;text-transform:uppercase">ROIzor Studio · FAST launch</div>
    <h1 style="font-size:19px;margin:6px 0 4px">{e(subject)}</h1>
    <p style="margin:0 0 18px;color:#6b6b6b;font-size:13.5px">{e(approver)} approved {'these channels' if many else 'this channel'} on {e(when)}, from {e(source)}.</p>
    {''.join(_channel_html(p, f.name) for p, f in zip(packages, files))}
    {totals}
    <p style="margin:6px 0 0;color:#6b6b6b;font-size:12.5px;line-height:1.5">The launch file{'s are' if many else ' is'} attached. If the results change, the approval is marked outdated in ROIzor Studio and has to be given again.</p>
  </div>
</div></body></html>"""

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = ", ".join(to)
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="roizor.local")
    msg.set_content("\n".join(text))
    msg.add_alternative(body, subtype="html")
    for f in files:
        msg.add_attachment(f.read_bytes(), maintype="application", subtype="json", filename=f.name)
    return msg


def notify_launch(packages: list[dict], files: list[Path], approver: str, workspace: str, outbox: Path) -> dict:
    """Send the approval email. Returns {"status": "sent" | "saved" | "failed" | "off", "to": [...], "detail": str}."""
    to = recipients()
    if not to:
        return {"status": "off", "to": [], "detail": "No recipients are set (LAUNCH_MAIL_TO)."}
    host = os.environ.get("SMTP_HOST", "").strip()
    user = os.environ.get("SMTP_USER", "").strip()
    sender = os.environ.get("SMTP_FROM", "").strip() or user or "roizor-studio@localhost"
    msg = build(packages, files, approver, workspace, to, sender)
    if not host:
        # Not set up to send: keep the email beside the launch files, so it can be sent by hand
        mail_dir = outbox / "mail"
        mail_dir.mkdir(parents=True, exist_ok=True)
        path = mail_dir / (files[0].stem + ".eml")
        path.write_bytes(bytes(msg))
        return {"status": "saved", "to": to, "detail": f"Mail isn't set up (SMTP_HOST), so the email was saved as outbox/mail/{path.name}."}
    port = int(os.environ.get("SMTP_PORT", "587"))
    try:
        if port == 465:
            server: smtplib.SMTP = smtplib.SMTP_SSL(host, port, timeout=20, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(host, port, timeout=20)
            server.starttls(context=ssl.create_default_context())
        with server:
            if user:
                server.login(user, os.environ.get("SMTP_PASSWORD", ""))
            server.send_message(msg)
    except (OSError, smtplib.SMTPException) as e:
        return {"status": "failed", "to": to, "detail": f"The email couldn't be sent: {e.__class__.__name__}."}
    return {"status": "sent", "to": to, "detail": ""}
