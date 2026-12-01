from __future__ import annotations

import json
import smtplib
import sqlite3
import urllib.request
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from api.credentials import resolve_secret_value


def _render(template: str, value: Any) -> str:
    return str(template or "").replace("{{input}}", json.dumps(value, ensure_ascii=False))


def _http_json(
    method: str,
    url: str,
    payload: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None and method != "GET" else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("User-Agent", "Chandu-Studio/1.0")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        if v:
            req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        try:
            body: Any = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            body = raw
        return {"status": resp.status, "url": url, "body": body}


def run_github(params: dict[str, Any], value: Any, data_dir: Path) -> tuple[Any, str]:
    action = str(params.get("action", "get_repo")).strip().lower()
    repo = _render(str(params.get("repo", "")), value).strip().strip("/")
    if not repo:
        raise ValueError("GitHub repo (owner/name) is required")
    token = resolve_secret_value(data_dir, params.get("token"), params.get("credential"))
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    if action == "list_issues":
        res = _http_json("GET", f"https://api.github.com/repos/{repo}/issues", headers=headers)
        return res, f"Listed GitHub issues for {repo}"
    if action == "create_issue":
        title = _render(str(params.get("title", "New issue from Chandu Studio")), value)
        body = _render(str(params.get("body", "")), value)
        res = _http_json(
            "POST",
            f"https://api.github.com/repos/{repo}/issues",
            payload={"title": title, "body": body},
            headers=headers,
        )
        return res, f"Created GitHub issue in {repo}"
    res = _http_json("GET", f"https://api.github.com/repos/{repo}", headers=headers)
    return res, f"Fetched GitHub repo {repo}"


def run_slack(params: dict[str, Any], value: Any, data_dir: Path) -> tuple[Any, str]:
    text = _render(str(params.get("message", "{{input}}")), value)
    webhook_url = resolve_secret_value(data_dir, params.get("webhook_url"), params.get("credential"))
    if webhook_url.startswith("http"):
        res = _http_json("POST", webhook_url, payload={"text": text})
        return res, "Slack webhook message sent"
    token = resolve_secret_value(data_dir, params.get("token"), params.get("credential"))
    channel = str(params.get("channel", "")).strip()
    if not token or not channel:
        raise ValueError("Provide either a Slack webhook_url or both token and channel")
    res = _http_json(
        "POST",
        "https://slack.com/api/chat.postMessage",
        payload={"channel": channel, "text": text},
        headers={"Authorization": f"Bearer {token}"},
    )
    return res, f"Slack message sent to {channel}"


def run_discord(params: dict[str, Any], value: Any, data_dir: Path) -> tuple[Any, str]:
    webhook_url = resolve_secret_value(data_dir, params.get("webhook_url"), params.get("credential"))
    if not webhook_url:
        raise ValueError("Discord webhook_url is required")
    content = _render(str(params.get("message", "{{input}}")), value)
    res = _http_json("POST", webhook_url, payload={"content": content})
    return res, "Discord message sent"


def run_telegram(params: dict[str, Any], value: Any, data_dir: Path) -> tuple[Any, str]:
    token = resolve_secret_value(data_dir, params.get("token"), params.get("credential"))
    chat_id = str(params.get("chat_id", "")).strip()
    if not token or not chat_id:
        raise ValueError("Telegram bot token and chat_id are required")
    text = _render(str(params.get("message", "{{input}}")), value)
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    res = _http_json("POST", url, payload={"chat_id": chat_id, "text": text})
    return res, f"Telegram message sent to {chat_id}"


def run_smtp_email(params: dict[str, Any], value: Any, data_dir: Path) -> tuple[Any, str]:
    host = str(params.get("host", "smtp.gmail.com")).strip()
    port = int(params.get("port", 587))
    username = str(params.get("username", "")).strip()
    password = resolve_secret_value(data_dir, params.get("password"), params.get("credential"))
    to_addr = _render(str(params.get("to", "")), value).strip()
    subject = _render(str(params.get("subject", "Chandu Studio Notification")), value)
    body = _render(str(params.get("body", "{{input}}")), value)
    if not to_addr:
        raise ValueError("Recipient 'to' email address is required")

    msg = EmailMessage()
    msg["From"] = username or "noreply@chandu-studio.local"
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg.set_content(body)

    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=20) as server:
            if username and password:
                server.login(username, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.ehlo()
            try:
                server.starttls()
            except smtplib.SMTPException:
                pass
            if username and password:
                server.login(username, password)
            server.send_message(msg)
    return {"sent": True, "to": to_addr, "subject": subject}, f"Email sent to {to_addr}"


def run_notion(params: dict[str, Any], value: Any, data_dir: Path) -> tuple[Any, str]:
    token = resolve_secret_value(data_dir, params.get("token"), params.get("credential"))
    database_id = str(params.get("database_id", "")).strip()
    action = str(params.get("action", "query_database")).strip().lower()
    if not token or not database_id:
        raise ValueError("Notion token and database_id are required")
    headers = {
        "Authorization": f"Bearer {token}",
        "Notion-Version": "2022-06-28",
    }
    if action == "create_page":
        title = _render(str(params.get("title", "New Entry")), value)
        payload = {
            "parent": {"database_id": database_id},
            "properties": {"Name": {"title": [{"text": {"content": title}}]}},
        }
        res = _http_json("POST", "https://api.notion.com/v1/pages", payload=payload, headers=headers)
        return res, "Created Notion page"
    res = _http_json("POST", f"https://api.notion.com/v1/databases/{database_id}/query", payload={}, headers=headers)
    return res, "Queried Notion database"


def run_airtable(params: dict[str, Any], value: Any, data_dir: Path) -> tuple[Any, str]:
    token = resolve_secret_value(data_dir, params.get("token"), params.get("credential"))
    base_id = str(params.get("base_id", "")).strip()
    table = str(params.get("table", "")).strip()
    action = str(params.get("action", "list_records")).strip().lower()
    if not token or not base_id or not table:
        raise ValueError("Airtable token, base_id, and table are required")
    headers = {"Authorization": f"Bearer {token}"}
    url = f"https://api.airtable.com/v0/{base_id}/{table}"
    if action == "create_record":
        fields_raw = _render(str(params.get("fields", "{}")), value)
        fields = json.loads(fields_raw) if isinstance(fields_raw, str) and fields_raw.strip() else {}
        res = _http_json("POST", url, payload={"fields": fields}, headers=headers)
        return res, f"Created Airtable record in {table}"
    res = _http_json("GET", url, headers=headers)
    return res, f"Listed Airtable records in {table}"


def run_database_query(params: dict[str, Any], value: Any, root_dir: Path) -> tuple[Any, str]:
    conn_str = str(params.get("connection", ".chandu-studio/local.db")).strip()
    query = _render(str(params.get("query", "")), value).strip()
    if not query:
        raise ValueError("SQL query is required")

    if conn_str.startswith(("postgres://", "postgresql://")):
        try:
            import psycopg  # type: ignore
        except ImportError as exc:
            raise RuntimeError("Install psycopg to query PostgreSQL databases") from exc
        with psycopg.connect(conn_str) as conn:
            with conn.cursor() as cur:
                cur.execute(query)
                if cur.description:
                    cols = [d[0] for d in cur.description]
                    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
                    return {"rows": rows, "count": len(rows)}, f"Query returned {len(rows)} row(s)"
                conn.commit()
                return {"rowcount": cur.rowcount}, f"Query affected {cur.rowcount} row(s)"

    requested = Path(conn_str)
    db_path = requested if requested.is_absolute() else root_dir / requested
    db_path.resolve().relative_to(root_dir.resolve())
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.row_factory = sqlite3.Row
        cur = conn.execute(query)
        if cur.description:
            rows = [dict(row) for row in cur.fetchall()]
            return {"rows": rows, "count": len(rows)}, f"SQLite query returned {len(rows)} row(s)"
        conn.commit()
        return {"rowcount": cur.rowcount}, f"SQLite query affected {cur.rowcount} row(s)"
    finally:
        conn.close()
