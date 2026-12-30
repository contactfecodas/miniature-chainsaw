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


def notify_all_license_validators(
    db: Session,
    subject: str,
    body: str,
    related_entity: str,
    action_url: Optional[str] = None,
    league_name: Optional[str] = None,
    exclude_user_id: Optional[int] = None,
    step2_only: bool = False,
) -> list:
    """
    Sends deduplicated Email + WhatsApp alerts to EVERY active license validator in the database
    (Président, Vice-Président, SG, DTN, Coach National, Président de Ligue, Admins, and any member
    explicitly granted `can_validate_licenses=True`) PLUS official federation settings contacts.
    """
    from sqlalchemy.orm import joinedload
    from backend.models import User
    from backend.seed import get_setting

    seen_emails = set()
    seen_phones = set()
    notified_labels = []

    def _dispatch(label: str, mail_addr: Optional[str], tel_addr: Optional[str]):
        sent_any = False
        m_clean = (mail_addr or "").strip().lower()
        p_clean = normalize_phone(tel_addr) if tel_addr else None
        if m_clean and m_clean not in seen_emails:
            seen_emails.add(m_clean)
            send_email_notification(
                db, m_clean, subject, body, recipient_name=label, action_url=action_url, related_entity=related_entity
            )
            sent_any = True
        if p_clean and p_clean not in seen_phones:
            seen_phones.add(p_clean)
            send_whatsapp_notification(
                db, p_clean, body, recipient_name=label, subject=subject, action_url=action_url, related_entity=related_entity
            )
            sent_any = True
        if sent_any:
            notified_labels.append(label)

    # 1. Official federation settings contacts
    official_contacts = [
        ("Président FECODAS", get_setting(db, "president_email", settings.PRESIDENT_EMAIL), get_setting(db, "president_phone", settings.PRESIDENT_PHONE)),
        ("Vice-Président FECODAS", get_setting(db, "vice_president_email", settings.VICE_PRESIDENT_EMAIL), get_setting(db, "vice_president_phone", settings.VICE_PRESIDENT_PHONE)),
        ("Secrétaire Général FECODAS", get_setting(db, "sg_email", settings.SG_EMAIL), get_setting(db, "sg_phone", settings.SG_PHONE)),
        ("Directeur Technique National (DTN)", get_setting(db, "technical_director_email", settings.TECHNICAL_DIRECTOR_EMAIL), get_setting(db, "technical_director_phone", settings.TECHNICAL_DIRECTOR_PHONE)),
    ]
    if not step2_only:
        official_contacts.append(("Coach National FECODAS", get_setting(db, "coach_email", "coach.national@fecodas.cd"), get_setting(db, "coach_phone", "+243810000005")))
    for lbl, m, p in official_contacts:
        _dispatch(lbl, m, p)

    # 2. All active database validators (including custom delegated `can_validate_licenses=True` members & league presidents!)
    allowed_roles = (
        ("president", "vice_president", "secretaire_general", "directeur_technique")
        if step2_only
        else (
            "president", "vice_president", "secretaire_general",
            "directeur_technique", "directeur_technique_adjoint",
            "coach_national", "president_ligue",
        )
    )
    users = db.query(User).options(joinedload(User.profile)).filter(User.is_active == True).all()
    for u in users:
        if exclude_user_id and u.id == exclude_user_id:
            continue
        if u.access_mode == "read_only":
            continue
        is_val = (
            bool(getattr(u, "is_admin", False))
            or bool(u.can_validate_licenses)
            or (u.role in allowed_roles and (u.role in ("president", "vice_president") or bool(u.validator_approved)))
        )
        if not is_val:
            continue
        # Scope league presidents to their own league when both are specified
        if u.role == "president_ligue" and league_name and u.profile and u.profile.league_name:
            if u.profile.league_name.strip().lower() != league_name.strip().lower():
                continue
        prof = u.profile
        name = f"{prof.first_name} {prof.last_name}".strip() if prof else (u.email or u.phone or f"Validateur#{u.id}")
        mail = (prof.email if prof else None) or u.email
        tel = (prof.whatsapp_number if prof else None) or (prof.phone_primary if prof else None) or u.phone
        _dispatch(f"{name} ({u.role})", mail, tel)

    return notified_labels


def notify_all_service_card_validators(
    db: Session,
    subject: str,
    body: str,
    related_entity: str,
    league_name: Optional[str] = None,
    exclude_user_id: Optional[int] = None,
    action_url: Optional[str] = None,
) -> list:
    """
    Sends deduplicated Email + WhatsApp alerts to EVERY active Carte de Service validator in the database
    (Président, Vice-Président, SG, SG Adjoint, DTN, Admin Système, Président de Ligue, Admins, and any member
    explicitly granted `can_validate_member_cards=True`) PLUS official federation settings contacts.
    """
    from sqlalchemy.orm import joinedload
    from backend.models import User
    from backend.seed import get_setting

    seen_emails = set()
    seen_phones = set()
    notified_labels = []

    def _dispatch(label: str, mail_addr: Optional[str], tel_addr: Optional[str]):
        sent_any = False
        m_clean = (mail_addr or "").strip().lower()
        p_clean = normalize_phone(tel_addr) if tel_addr else None
        if m_clean and m_clean not in seen_emails:
            seen_emails.add(m_clean)
            send_email_notification(
                db, m_clean, subject, body, recipient_name=label, action_url=action_url, related_entity=related_entity
            )
            sent_any = True
        if p_clean and p_clean not in seen_phones:
            seen_phones.add(p_clean)
            send_whatsapp_notification(
                db, p_clean, body, recipient_name=label, subject=subject, action_url=action_url, related_entity=related_entity
            )
            sent_any = True
        if sent_any:
            notified_labels.append(label)

    # 1. Official hierarchy contacts (Président, Vice-Président, SG, DTN)
    for lbl, m, p in [
        ("Président FECODAS", get_setting(db, "president_email", settings.PRESIDENT_EMAIL), get_setting(db, "president_phone", settings.PRESIDENT_PHONE)),
        ("Vice-Président FECODAS", get_setting(db, "vice_president_email", settings.VICE_PRESIDENT_EMAIL), get_setting(db, "vice_president_phone", settings.VICE_PRESIDENT_PHONE)),
        ("Secrétaire Général FECODAS", get_setting(db, "sg_email", settings.SG_EMAIL), get_setting(db, "sg_phone", settings.SG_PHONE)),
        ("Directeur Technique National (DTN)", get_setting(db, "technical_director_email", settings.TECHNICAL_DIRECTOR_EMAIL), get_setting(db, "technical_director_phone", settings.TECHNICAL_DIRECTOR_PHONE)),
    ]:
        _dispatch(lbl, m, p)

    # 2. All active database Carte de Service validators (including delegated `can_validate_member_cards=True` & league presidents!)
    card_roles = (
        "president", "vice_president", "secretaire_general", "secretaire_general_adjoint",
        "directeur_technique", "admin_systeme", "president_ligue",
    )
    users = db.query(User).options(joinedload(User.profile)).filter(User.is_active == True).all()
    for u in users:
        if exclude_user_id and u.id == exclude_user_id:
            continue
        if u.access_mode == "read_only":
            continue
        is_val = (
            bool(getattr(u, "is_admin", False))
            or bool(u.can_validate_member_cards)
            or (u.role in card_roles and (u.role in ("president", "vice_president", "admin_systeme") or bool(u.validator_approved)))
        )
        if not is_val:
            continue
        if u.role == "president_ligue" and league_name and u.profile and u.profile.league_name:
            if u.profile.league_name.strip().lower() != league_name.strip().lower():
                continue
        prof = u.profile
        name = f"{prof.first_name} {prof.last_name}".strip() if prof else (u.email or u.phone or f"Validateur#{u.id}")
        mail = (prof.email if prof else None) or u.email
        tel = (prof.whatsapp_number if prof else None) or (prof.phone_primary if prof else None) or u.phone
        _dispatch(f"{name} ({u.role})", mail, tel)

    return notified_labels
