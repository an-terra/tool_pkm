"""
Gửi email qua SMTP (Resend / Mailgun / máy chủ SMTP bất kỳ).

Resend:  https://resend.com/docs/send-with-smtp-python
Mailgun: https://documentation.mailgun.com/en/latest/user_manual.html#sending-via-smtp
"""
from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

from config_loader import clean_secret


def _load_smtp_env() -> tuple[str, int, str, str, str, bool, bool]:
    """Trả về host, port, user, password, from_addr, use_ssl (465), use_starttls (587)."""
    here = Path(__file__).resolve().parent
    load_dotenv(here / ".env", encoding="utf-8-sig")

    host = clean_secret(os.getenv("SMTP_HOST", ""))
    port = int(os.getenv("SMTP_PORT", "587") or "587")
    user = clean_secret(os.getenv("SMTP_USER", ""))
    password = clean_secret(os.getenv("SMTP_PASSWORD", ""))
    from_addr = clean_secret(os.getenv("SMTP_FROM", ""))
    use_ssl = os.getenv("SMTP_SSL", "").lower() in ("1", "true", "yes")
    use_starttls = os.getenv("SMTP_STARTTLS", "true").lower() in ("1", "true", "yes")

    if not host or not from_addr:
        raise ValueError(
            "Thiếu SMTP_HOST hoặc SMTP_FROM trong .env (cùng thư mục với tool). "
            "Thêm vào .env — ví dụ Resend: SMTP_HOST=smtp.resend.com, SMTP_FROM=... "
            "SMTP_USER/SMTP_PASSWORD (xem .env.example)."
        )
    return host, port, user, password, from_addr, use_ssl, use_starttls


def send_smtp_email(
    to_addrs: str | list[str],
    subject: str,
    body_text: str,
    *,
    body_html: Optional[str] = None,
) -> None:
    """
    Gửi một email.
    `to_addrs` có thể là chuỗi một địa chỉ hoặc list.
    """
    host, port, user, password, from_addr, use_ssl, use_starttls = _load_smtp_env()
    recipients = [to_addrs] if isinstance(to_addrs, str) else list(to_addrs)

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = ", ".join(recipients)
    if body_html:
        msg.set_content(body_text or "(xem bản HTML)")
        msg.add_alternative(body_html, subtype="html")
    else:
        msg.set_content(body_text)

    if use_ssl or port == 465:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(host, port, context=context) as server:
            if user and password:
                server.login(user, password)
            server.send_message(msg)
        return

    with smtplib.SMTP(host, port, timeout=60) as server:
        if use_starttls:
            context = ssl.create_default_context()
            server.starttls(context=context)
        if user and password:
            server.login(user, password)
        server.send_message(msg)
