"""Outbox adapters. Sending is idempotent per key (run id + domain)."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Any


class MemoryOutbox:
    def __init__(self) -> None:
        self.sent: dict[str, dict[str, str]] = {}

    def send(self, key: str, to_name: str, to_domain: str, subject: str, body: str) -> bool:
        if key in self.sent:
            return False
        self.sent[key] = {"to": f"{to_name} <hello@{to_domain}>", "subject": subject, "body": body}
        return True


class SmtpOutbox:
    """SMTP (Mailpit locally). The sent_emails unique key makes a resend a no-op."""

    def __init__(self, pool: Any, host: str = "localhost", port: int = 1025, sender: str = "sdr@pipewatch.test"):
        self.pool, self.host, self.port, self.sender = pool, host, port, sender

    def send(self, key: str, to_name: str, to_domain: str, subject: str, body: str) -> bool:
        with self.pool.connection() as conn:
            row = conn.execute(
                "INSERT INTO sent_emails (key, to_domain, subject) VALUES (%s, %s, %s) "
                "ON CONFLICT (key) DO NOTHING RETURNING key",
                (key, to_domain, subject),
            ).fetchone()
            if row is None:
                return False
            msg = EmailMessage()
            msg["From"] = self.sender
            msg["To"] = f"{to_name} <hello@{to_domain}>"
            msg["Subject"] = subject
            msg.set_content(body)
            with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
                smtp.send_message(msg)
            return True
