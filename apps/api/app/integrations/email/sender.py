"""E-mail sending behind an interface: SMTP (Mailpit in dev, provider in prod) or in-memory."""

from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

import aiosmtplib
import structlog

from app.core.config import get_settings

log = structlog.get_logger()


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    text: str
    html: str | None = None
    kind: str = "generic"


class EmailSender(Protocol):
    async def send(self, email: OutgoingEmail) -> None: ...


class SmtpEmailSender:
    async def send(self, email: OutgoingEmail) -> None:
        settings = get_settings()
        message = EmailMessage()
        message["From"] = settings.mail_from
        message["To"] = email.to
        message["Subject"] = email.subject
        message.set_content(email.text)
        if email.html:
            message.add_alternative(email.html, subtype="html")
        await aiosmtplib.send(
            message,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username or None,
            password=settings.smtp_password.get_secret_value() or None,
            start_tls=settings.smtp_use_tls,
            timeout=15,
        )


class MemoryEmailSender:
    """Test double: keeps sent messages in memory."""

    def __init__(self) -> None:
        self.outbox: list[OutgoingEmail] = []

    async def send(self, email: OutgoingEmail) -> None:
        self.outbox.append(email)


_memory_sender = MemoryEmailSender()


def get_email_sender() -> EmailSender:
    if get_settings().email_backend == "memory":
        return _memory_sender
    return SmtpEmailSender()


def get_memory_outbox() -> MemoryEmailSender:
    return _memory_sender


async def send_safely(email: OutgoingEmail) -> bool:
    """Send without leaking failures to the caller (anti user-enumeration); log the kind only."""
    try:
        await get_email_sender().send(email)
        return True
    except Exception:
        log.exception("email_send_failed", kind=email.kind)
        return False
