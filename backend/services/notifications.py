import smtplib
import urllib.parse
from email.message import EmailMessage
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from backend.config import settings
from backend.models import NotificationLog
from backend.security import normalize_phone


def build_whatsapp_link(phone: Optional[str], text: str) -> Optional[str]:
    cleaned = normalize_phone(phone)
    if not cleaned:
        return None
    digits = "".join(ch for ch in cleaned if ch.isdigit())
    if not digits:
        return None
    return f"https://wa.me/{digits}?text={urllib.parse.quote(text)}"


def send_email_notification(
    db: Session,
    to_email: Optional[str],
    subject: str,
    body: str,
    recipient_name: Optional[str] = None,
    action_url: Optional[str] = None,
    related_entity: Optional[str] = None,
) -> Optional[NotificationLog]:
    if not to_email:
        return None

    full_body = body
    if action_url and action_url not in full_body:
        full_body = f"{body}\n\nLien sécurisé d'action directe : {action_url}"

    status = "simulated"
    error_detail = None

    if settings.SMTP_HOST and settings.SMTP_USERNAME:
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = settings.SMTP_FROM_EMAIL
            msg["To"] = to_email
            msg.set_content(full_body)
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                if settings.SMTP_USE_TLS:
                    server.starttls()
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                server.send_message(msg)
            status = "sent"
        except Exception as exc:
            status = "failed"
            error_detail = str(exc)

    log = NotificationLog(
        channel="email",
        recipient_name=recipient_name,
        recipient_address=to_email,
        subject=subject,
        body=full_body,
        action_url=action_url,
        status=status,
        error_detail=error_detail,
        related_entity=related_entity,
    )
    db.add(log)
    db.flush()
    return log


def send_whatsapp_notification(
    db: Session,
    phone: Optional[str],
    body: str,
    recipient_name: Optional[str] = None,
    subject: Optional[str] = None,
    action_url: Optional[str] = None,
    related_entity: Optional[str] = None,
) -> Optional[NotificationLog]:
    cleaned = normalize_phone(phone)
    if not cleaned:
        return None

    full_body = f"*{subject}*\n{body}" if subject else body
    if action_url and action_url not in full_body:
        full_body = f"{full_body}\n\nLien : {action_url}"

    wa_link = build_whatsapp_link(cleaned, full_body)
    status = "simulated"
    error_detail = None

    if settings.WHATSAPP_API_TOKEN and settings.WHATSAPP_PHONE_NUMBER_ID:
        try:
            digits = "".join(ch for ch in cleaned if ch.isdigit())
            url = f"https://graph.facebook.com/v20.0/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
            resp = httpx.post(
                url,
                headers={
                    "Authorization": f"Bearer {settings.WHATSAPP_API_TOKEN}",
                    "Content-Type": "application/json",
                },
                json={
                    "messaging_product": "whatsapp",
                    "to": digits,
                    "type": "text",
                    "text": {"body": full_body[:4000]},
                },
                timeout=15,
            )
            if resp.is_success:
                status = "sent"
            else:
                status = "failed"
                error_detail = f"HTTP {resp.status_code}: {resp.text[:300]}"
        except Exception as exc:
            status = "failed"
            error_detail = str(exc)

    log = NotificationLog(
        channel="whatsapp",
        recipient_name=recipient_name,
        recipient_address=cleaned,
        subject=subject,
        body=full_body,
        whatsapp_link=wa_link,
        action_url=action_url,
        status=status,
        error_detail=error_detail,
        related_entity=related_entity,
    )
    db.add(log)
    db.flush()
    return log


def notify_member(
    db: Session,
    profile,
    subject: str,
    body: str,
    channel_override: Optional[str] = None,
    action_url: Optional[str] = None,
    related_entity: Optional[str] = None,
) -> list:
    """Dispatches notifications via Email and/or WhatsApp based on member's available contacts and preference."""
    logs = []
    channel = channel_override or (profile.notification_channel or "both")
    full_name = f"{profile.first_name} {profile.last_name}".strip()
    email = profile.email or (profile.user.email if profile.user else None)
    wa_phone = profile.whatsapp_number or profile.phone_primary or (profile.user.phone if profile.user else None)

    want_email = channel in ("email", "both")
    want_wa = channel in ("whatsapp", "both")

    # Fallback: if preferred channel has no address, automatically use the available one!
    if want_email and not email and wa_phone:
        want_wa = True
    if want_wa and not wa_phone and email:
        want_email = True

    if want_email and email:
        log = send_email_notification(
            db, email, subject, body, recipient_name=full_name, action_url=action_url, related_entity=related_entity
        )
        if log:
            logs.append(log)

    if want_wa and wa_phone:
        log = send_whatsapp_notification(
            db, wa_phone, body, recipient_name=full_name, subject=subject, action_url=action_url, related_entity=related_entity
        )
        if log:
            logs.append(log)

    return logs
