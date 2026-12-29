"""Building outgoing messages and reading incoming ones. Plain text only: no tracking pixels."""

import base64
import re
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from typing import Any


def build_raw(
    *,
    sender: str,
    sender_name: str | None,
    to: str,
    subject: str,
    body: str,
    in_reply_to: str | None = None,
) -> tuple[str, str]:
    """Return (base64url raw message, Message-ID)."""
    message = EmailMessage()
    message["From"] = formataddr((sender_name, sender)) if sender_name else sender
    message["To"] = to
    message["Subject"] = subject
    domain = sender.rsplit("@", 1)[-1]
    message_id = make_msgid(domain=domain)
    message["Message-ID"] = message_id
    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
        message["References"] = in_reply_to
    message.set_content(body)
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode().rstrip("=")
    return raw, message_id


def header(message: dict[str, Any], name: str) -> str | None:
    for h in (message.get("payload") or {}).get("headers") or []:
        if str(h.get("name", "")).lower() == name.lower():
            return str(h.get("value", ""))
    return None


def _decode(data: str) -> str:
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded).decode("utf-8", "replace")


def body_text(message: dict[str, Any]) -> str:
    """The plain-text part, or tag-stripped HTML when there is no plain part."""
    plain: list[str] = []
    html: list[str] = []

    def walk(part: dict[str, Any]) -> None:
        mime = part.get("mimeType", "")
        data = (part.get("body") or {}).get("data")
        if data and mime == "text/plain":
            plain.append(_decode(data))
        elif data and mime == "text/html":
            html.append(_decode(data))
        for child in part.get("parts") or []:
            walk(child)

    walk(message.get("payload") or {})
    if plain:
        return "\n".join(plain).strip()
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", "\n".join(html), flags=re.S | re.I)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).strip()


def new_part_of_reply(text: str) -> str:
    """Drop the quoted original so classification looks at what the person actually wrote."""
    lines = []
    for line in text.splitlines():
        if line.startswith(">") or re.match(r"^On .+ wrote:\s*$", line):
            break
        lines.append(line)
    return "\n".join(lines).strip() or text


def address(value: str | None) -> str:
    match = re.search(r"<([^>]+)>", value or "")
    return (match.group(1) if match else (value or "")).strip().lower()
