"""
Lightweight Zero-Dependency Local Development SMTP + Webmail Inbox Server.

Listens on:
  - SMTP: 127.0.0.1:1025 (captures outbound verification & reset emails over real TCP/SMTP)
  - Web Inbox UI: http://127.0.0.1:1080 (clickable HTML inbox for inspecting/clicking links)

Usage:
    $env:PYTHONPATH="backend"; .venv\\Scripts\\python.exe -m app.auth.dev_smtp_server
"""

from __future__ import annotations

import asyncio
import base64
import email
import html
import json
import os
import re
from datetime import datetime, timezone
from email.policy import default as email_policy
from http import HTTPStatus
from pathlib import Path

SMTP_HOST = os.getenv("DEV_SMTP_BIND", "127.0.0.1")
SMTP_PORT = int(os.getenv("SMTP_PORT", "1025"))
WEB_PORT = int(os.getenv("DEV_MAIL_WEB_PORT", "1080"))
DEV_SMTP_USERNAME = os.getenv("DEV_SMTP_USERNAME", "")
DEV_SMTP_PASSWORD = os.getenv("DEV_SMTP_PASSWORD", "")
STORE_PATH = Path("logs/dev_emails.json")

_URL_RE = re.compile(r"https?://[^\s<>'\"]+")


def _load_messages() -> list[dict]:
    if not STORE_PATH.exists():
        return []
    try:
        data = json.loads(STORE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_message(entry: dict) -> None:
    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    msgs = _load_messages()
    msgs.insert(0, entry)
    STORE_PATH.write_text(json.dumps(msgs[:100], indent=2), encoding="utf-8")


async def _handle_smtp_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    async def send(line: str) -> None:
        writer.write(f"{line}\r\n".encode())
        await writer.drain()

    mail_from = ""
    rcpt_to: list[str] = []
    try:
        await send("220 AgenticData Local Dev SMTP Ready")
        while True:
            raw = await reader.readline()
            if not raw:
                break
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            upper = line.upper()

            if upper.startswith(("EHLO", "HELO")):
                await send("250-AgenticData Local Dev SMTP")
                await send("250-AUTH PLAIN LOGIN")
                await send("250 SIZE 10485760")
            elif upper.startswith("AUTH PLAIN"):
                if DEV_SMTP_USERNAME and DEV_SMTP_PASSWORD:
                    parts = line.split(" ", 2)
                    b64 = parts[2].strip() if len(parts) > 2 else ""
                    if not b64:
                        await send("334 ")
                        b64 = (await reader.readline()).decode("utf-8", errors="replace").strip()
                    try:
                        decoded = base64.b64decode(b64).decode("utf-8", errors="replace")
                        _, u, p = decoded.split("\x00", 2)
                        if u == DEV_SMTP_USERNAME and p == DEV_SMTP_PASSWORD:
                            await send("235 2.7.0 Authentication successful")
                        else:
                            await send("535 5.7.8 Authentication credentials invalid")
                    except Exception:
                        await send("535 5.7.8 Authentication failed")
                else:
                    await send("235 2.7.0 Authentication successful")
            elif upper.startswith("AUTH LOGIN"):
                await send("334 VXNlcm5hbWU6")
                u_b64 = (await reader.readline()).decode("utf-8", errors="replace").strip()
                await send("334 UGFzc3dvcmQ6")
                p_b64 = (await reader.readline()).decode("utf-8", errors="replace").strip()
                try:
                    u = base64.b64decode(u_b64).decode("utf-8", errors="replace")
                    p = base64.b64decode(p_b64).decode("utf-8", errors="replace")
                    if (not DEV_SMTP_USERNAME and not DEV_SMTP_PASSWORD) or (
                        u == DEV_SMTP_USERNAME and p == DEV_SMTP_PASSWORD
                    ):
                        await send("235 2.7.0 Authentication successful")
                    else:
                        await send("535 5.7.8 Authentication credentials invalid")
                except Exception:
                    await send("535 5.7.8 Authentication failed")
            elif upper.startswith("MAIL FROM:"):
                mail_from = line[10:].strip(" <>")
                await send("250 OK")
            elif upper.startswith("RCPT TO:"):
                rcpt_to.append(line[8:].strip(" <>"))
                await send("250 OK")
            elif upper == "DATA":
                await send("354 End data with <CR><LF>.<CR><LF>")
                data_lines: list[str] = []
                while True:
                    d_raw = await reader.readline()
                    if not d_raw:
                        break
                    d_line = d_raw.decode("utf-8", errors="replace").rstrip("\r\n")
                    if d_line == ".":
                        break
                    if d_line.startswith(".."):
                        d_line = d_line[1:]
                    data_lines.append(d_line)

                raw_mime = "\r\n".join(data_lines)
                parsed = email.message_from_string(raw_mime, policy=email_policy)
                body = ""
                if parsed.is_multipart():
                    for part in parsed.walk():
                        if part.get_content_type() == "text/plain":
                            body = part.get_content()
                            break
                else:
                    body = str(parsed.get_content() or "")

                links = _URL_RE.findall(body)
                entry = {
                    "id": datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f"),
                    "received_at": datetime.now(timezone.utc).isoformat(),
                    "from": str(parsed.get("From") or mail_from),
                    "to": ", ".join(rcpt_to) or str(parsed.get("To") or ""),
                    "subject": str(parsed.get("Subject") or "(No Subject)"),
                    "body": body.strip(),
                    "links": links,
                }
                _save_message(entry)
                print(
                    f"[DEV SMTP] Captured email to {entry['to']} | Subject: {entry['subject']} | Links: {links}",
                    flush=True,
                )
                await send("250 OK queued")
                mail_from = ""
                rcpt_to = []
            elif upper == "RSET":
                mail_from = ""
                rcpt_to = []
                await send("250 OK")
            elif upper == "NOOP":
                await send("250 OK")
            elif upper == "QUIT":
                await send("221 Bye")
                break
            else:
                await send("250 OK")
    except Exception:
        pass
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


async def _handle_web_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        req_line = await reader.readline()
        if not req_line:
            return
        while True:
            hdr = await reader.readline()
            if not hdr or hdr in (b"\r\n", b"\n"):
                break

        _method, path, *_ = req_line.decode("utf-8", errors="replace").split(" ")
        if path == "/api/messages":
            payload = json.dumps(_load_messages()).encode("utf-8")
            ctype = "application/json; charset=utf-8"
        elif path == "/clear":
            STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
            STORE_PATH.write_text("[]", encoding="utf-8")
            writer.write(b"HTTP/1.1 302 Found\r\nLocation: /\r\nConnection: close\r\n\r\n")
            await writer.drain()
            return
        else:
            msgs = _load_messages()
            cards = []
            for m in msgs:
                links_html = "".join(
                    f'<a href="{html.escape(url)}" target="_blank" '
                    f'style="display:inline-block;margin:6px 6px 0 0;padding:8px 14px;background:#6d28d9;color:#fff;border-radius:8px;text-decoration:none;font-size:12px;font-weight:600">'
                    f"Open Verification / Reset Link</a>"
                    for url in m.get("links", [])
                )
                cards.append(
                    f'<div style="background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:18px;margin-bottom:14px">'
                    f'<div style="display:flex;justify-content:space-between;gap:12px;font-size:12px;color:#64748b">'
                    f"<span><strong>To:</strong> {html.escape(m.get('to', ''))} &nbsp;·&nbsp; <strong>From:</strong> {html.escape(m.get('from', ''))}</span>"
                    f"<span>{html.escape(m.get('received_at', ''))}</span></div>"
                    f'<h3 style="margin:8px 0 6px;font-size:15px;color:#0f172a">{html.escape(m.get("subject", ""))}</h3>'
                    f'<pre style="background:#f8fafc;border:1px solid #e2e8f0;padding:12px;border-radius:8px;white-space:pre-wrap;font-size:12px;color:#334155">{html.escape(m.get("body", ""))}</pre>'
                    f"<div>{links_html}</div></div>"
                )
            body_html = (
                "<!doctype html><html><head><meta charset='utf-8'><title>AgenticData Dev Mail Inbox</title></head>"
                "<body style='font-family:system-ui,sans-serif;background:#f8fafc;color:#0f172a;max-width:860px;margin:32px auto;padding:0 16px'>"
                "<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:20px'>"
                "<div><h1 style='margin:0;font-size:20px'>AgenticData Local Dev Mail Inbox</h1>"
                f"<p style='margin:4px 0 0;font-size:12px;color:#64748b'>Capturing real SMTP traffic on {SMTP_HOST}:{SMTP_PORT}</p></div>"
                "<div style='display:flex;gap:8px'>"
                "<a href='/' style='padding:8px 12px;border:1px solid #cbd5e1;border-radius:8px;background:#fff;color:#0f172a;text-decoration:none;font-size:12px;font-weight:600'>Refresh</a>"
                "<a href='/clear' style='padding:8px 12px;border:1px solid #fecdd3;border-radius:8px;background:#fff1f2;color:#be123c;text-decoration:none;font-size:12px;font-weight:600'>Clear Inbox</a>"
                "</div></div>"
                + (
                    "".join(cards)
                    if cards
                    else "<div style='padding:36px;text-align:center;background:#fff;border:1px dashed #cbd5e1;border-radius:12px;color:#64748b;font-size:13px'>No captured emails yet. Register a user or trigger Forgot Password to see verification links appear here.</div>"
                )
                + "</body></html>"
            )
            payload = body_html.encode("utf-8")
            ctype = "text/html; charset=utf-8"

        header = (
            f"HTTP/1.1 {HTTPStatus.OK.value} OK\r\n"
            f"Content-Type: {ctype}\r\n"
            f"Content-Length: {len(payload)}\r\n"
            "Connection: close\r\n\r\n"
        ).encode("ascii")
        writer.write(header + payload)
        await writer.drain()
    except Exception:
        pass
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


async def run_servers() -> None:
    smtp_srv = await asyncio.start_server(_handle_smtp_client, SMTP_HOST, SMTP_PORT)
    web_srv = await asyncio.start_server(_handle_web_client, SMTP_HOST, WEB_PORT)
    print(
        f"Dev SMTP listening on {SMTP_HOST}:{SMTP_PORT} | Web Inbox at http://{SMTP_HOST}:{WEB_PORT}",
        flush=True,
    )
    async with smtp_srv, web_srv:
        await asyncio.gather(smtp_srv.serve_forever(), web_srv.serve_forever())


if __name__ == "__main__":
    asyncio.run(run_servers())
