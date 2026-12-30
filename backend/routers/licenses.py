import base64
import io
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from backend.config import GENERATED_PDFS_DIR, settings
from backend.database import get_db
from backend.models import (
    AuditLog,
    LicenseApplication,
    MemberProfile,
    Payment,
    User,
)
from backend.schemas import (
    CardValidationRequest,
    LicenseInvalidateRequest,
    LicenseSubmitRequest,
    ValidationDecisionRequest,
)
from backend.security import (
    create_validation_token,
    decode_validation_token,
    get_current_user,
    require_roles,
    require_write_access,
)
from backend.seed import get_setting
from backend.services.notifications import (
    notify_member,
    send_email_notification,
    send_whatsapp_notification,
)
from backend.services.numbering import ensure_official_matricule, next_athlete_license_number
from backend.services.pdf_generator import generate_license_pdf, generate_member_card_pdf

router = APIRouter(prefix="/api/licenses", tags=["Licences & Validation"])


def _actor_label(user: User) -> str:
    if user.profile:
        return f"{user.profile.first_name} {user.profile.last_name}".strip()
    return user.email or user.phone or f"User#{user.id}"


def _license_scope_label(app: LicenseApplication) -> str:
    parts = []
    if app.request_national_license:
        parts.append("Nationale (FECODAS)")
    if app.request_international_license:
        parts.append("Internationale (WDSF)")
    return " + ".join(parts) or "Nationale (FECODAS)"


def serialize_application(app: LicenseApplication, db: Session, include_tokens: bool = False) -> dict:
    p = app.profile
    data = {
        "id": app.id,
        "profile_id": app.profile_id,
        "member_name": f"{p.first_name} {p.last_name}".strip() if p else "—",
        "athlete_nickname": p.athlete_nickname if p else None,
        "member_category": p.profile_category if p else None,
        "member_sub_category": p.sub_category if p else None,
        "member_club": p.club.name if (p and p.club) else ("Direction Nationale" if (p and p.profile_category == "direction") else "FECODAS Direct"),
        "member_league": p.league_name if p else None,
        "member_disciplines": [d.name for d in (p.disciplines or [])] if p else [],
        "member_level": p.level if p else None,
        "member_email": (p.email or (p.user.email if p.user else None)) if p else None,
        "member_phone": (p.whatsapp_number or p.phone_primary or (p.user.phone if p.user else None)) if p else None,
        "member_photo_url": f"/api/uploads/{p.photo_path}" if (p and p.photo_path) else None,
        "has_id_scan": bool(p.id_doc_file_path) if p else False,
        "season_year": app.season_year,
        "request_national_license": bool(app.request_national_license),
        "request_international_license": bool(app.request_international_license),
        "license_scope_label": _license_scope_label(app),
        "response_channel": app.response_channel or "both",
        "status": app.status,
        "applicant_note": app.applicant_note,
        "dt_validated_at": app.dt_validated_at.isoformat() if app.dt_validated_at else None,
        "dt_comment": app.dt_comment,
        "president_validated_at": app.president_validated_at.isoformat() if app.president_validated_at else None,
        "president_comment": app.president_comment,
        "payment_id": app.payment_id,
        "payment_confirmed_at": app.payment_confirmed_at.isoformat() if app.payment_confirmed_at else None,
        "rejection_reason": app.rejection_reason,
        "license_number": app.license_number,
        "pdf_url": f"/api/licenses/{app.id}/pdf" if app.license_number else None,
        "qr_verify_url": app.qr_verify_url,
        "submitted_at": app.submitted_at.isoformat() if app.submitted_at else None,
        "license_fee_usd": float(get_setting(db, "license_fee_usd", "35")),
    }
    if include_tokens:
        data["step1_direct_link"] = f"{settings.APP_BASE_URL}/#/direct-validate/{app.dt_action_token}" if app.dt_action_token else None
        data["step2_direct_link"] = f"{settings.APP_BASE_URL}/#/direct-validate/{app.president_action_token}" if app.president_action_token else None
        # Backward-compatible keys
        data["dt_direct_link"] = data["step1_direct_link"]
        data["president_direct_link"] = data["step2_direct_link"]
    return data


def _notify_step2_authorities(db: Session, app: LicenseApplication, profile: MemberProfile):
    """Notifies President, Vice-President, and SG for Step 2 confirmation with a direct secure link."""
    pres_email = get_setting(db, "president_email", settings.PRESIDENT_EMAIL)
    pres_phone = get_setting(db, "president_phone", settings.PRESIDENT_PHONE)
    vp_email = get_setting(db, "vice_president_email", settings.VICE_PRESIDENT_EMAIL)
    vp_phone = get_setting(db, "vice_president_phone", settings.VICE_PRESIDENT_PHONE)
    sg_email = get_setting(db, "sg_email", settings.SG_EMAIL)
    sg_phone = get_setting(db, "sg_phone", settings.SG_PHONE)

    token = create_validation_token(app.id, "step2", pres_email)
    app.president_action_token = token
    direct_url = f"{settings.APP_BASE_URL}/#/direct-validate/{token}"

    discs = ", ".join(d.name for d in (profile.disciplines or [])) or "—"
    club_name = profile.club.name if profile.club else "FECODAS Direct"
    scope = _license_scope_label(app)
    nick = f" « {profile.athlete_nickname} »" if profile.athlete_nickname else ""
    subject = f"[FECODAS] Étape 2 requise (Président / VP / SG) — Licence {scope} #{app.id}"
    body = (
        f"La demande de licence #{app.id} ({scope}) a passé la 1ère validation (DT / DT Adjoint / Coach National) et attend la 2ème validation (Président, Vice-Président ou SG) :\n"
        f"- Athlète / Danseur : {profile.first_name} {profile.last_name}{nick}\n"
        f"- Club : {club_name} • Discipline(s) : {discs}\n"
        f"- Avis Étape 1 : {app.dt_comment or 'Validé'}\n\n"
        f"Lien sécurisé pour confirmer l'Étape 2 et inviter le danseur au paiement :\n{direct_url}"
    )
    for lbl, mail, phone in [
        ("Président FECODAS", pres_email, pres_phone),
        ("Vice-Président FECODAS", vp_email, vp_phone),
        ("Secrétaire Général FECODAS", sg_email, sg_phone),
    ]:
        send_email_notification(db, mail, subject, body, recipient_name=lbl, action_url=direct_url, related_entity=f"license:{app.id}")
        send_whatsapp_notification(db, phone, body, recipient_name=lbl, subject=subject, action_url=direct_url, related_entity=f"license:{app.id}")


def _send_payment_request_to_athlete(db: Session, app: LicenseApplication, profile: MemberProfile):
    """After Step 2 approval, invites the athlete via Email and/or WhatsApp to complete payment."""
    fee = get_setting(db, "license_fee_usd", "35")
    bank_name = get_setting(db, "bank_name", settings.PAYMENT_BANK_NAME)
    bank_holder = get_setting(db, "bank_holder", settings.PAYMENT_BANK_HOLDER)
    bank_account = get_setting(db, "bank_account", settings.PAYMENT_BANK_ACCOUNT)
    bank_swift = get_setting(db, "bank_swift", settings.PAYMENT_BANK_SWIFT)
    bank_corresp_usd = get_setting(db, "bank_corresp_usd", settings.PAYMENT_BANK_CORRESP_USD)
    bank_corresp_eur = get_setting(db, "bank_corresp_eur", settings.PAYMENT_BANK_CORRESP_EUR)
    mpesa = get_setting(db, "mpesa_merchant", settings.PAYMENT_MPESA_MERCHANT)
    airtel = get_setting(db, "airtel_merchant", settings.PAYMENT_AIRTEL_MERCHANT)
    orange = get_setting(db, "orange_merchant", settings.PAYMENT_ORANGE_MERCHANT)
    pay_url = f"{settings.APP_BASE_URL}/#/finance"
    scope = _license_scope_label(app)

    subject = f"[FECODAS] Demande #{app.id} validée — Procédez au paiement pour recevoir votre licence"
    body = (
        f"Bonjour {profile.first_name} {profile.last_name},\n\n"
        f"Bonne nouvelle ! Votre demande de licence {scope} {app.season_year} (Dossier #{app.id}) a reçu les 2 validations fédérales.\n\n"
        f"DERNIÈRE ÉTAPE — PAIEMENT ({fee} USD) :\n"
        f"1. VIREMENT BANCAIRE OFFICIEL (EquityBCDC) :\n"
        f"   • Banque : {bank_name}\n"
        f"   • Titulaire : {bank_holder}\n"
        f"   • Compte Courant USD : {bank_account}\n"
        f"   • Code SWIFT : {bank_swift}\n"
        f"   • Correspondant USD : {bank_corresp_usd}\n"
        f"   • Correspondant EUR/GBP/CHF : {bank_corresp_eur}\n"
        f"2. MOBILE MONEY RDC : M-Pesa ({mpesa}) | Airtel Money ({airtel}) | Orange Money ({orange})\n\n"
        f"Téléversez votre preuve de virement sur le portail : {pay_url}\n"
        f"Dès confirmation par la Trésorerie, vous recevrez votre licence officielle (validité 1 an) avec cachet FECODAS et QR Code."
    )
    notify_member(
        db,
        profile,
        subject,
        body,
        channel_override=app.response_channel or None,
        action_url=pay_url,
        related_entity=f"license_payment:{app.id}",
    )


def issue_license_after_payment(
    db: Session,
    app: LicenseApplication,
    actor_id: Optional[int],
    actor_name: str,
    actor_role: str,
    payment_id: Optional[int] = None,
    comment: Optional[str] = None,
    ip: Optional[str] = None,
) -> LicenseApplication:
    """Issues the official license number, PDF, QR code, and sends final confirmation to the dancer after payment confirmation."""
    profile = app.profile
    now = datetime.now(timezone.utc)
    reg_date = app.submitted_at.date() if app.submitted_at else now.date()

    if profile.profile_category == "danseur":
        lic_num = next_athlete_license_number(db, profile, reg_date=reg_date)
    else:
        lic_num = ensure_official_matricule(db, profile) or next_athlete_license_number(db, profile, reg_date=reg_date)

    encoded_num = urllib.parse.quote(lic_num, safe="")
    verify_url = f"{settings.APP_BASE_URL}/#/verify/{encoded_num}"

    app.status = "approved"
    app.payment_id = payment_id or app.payment_id
    app.payment_confirmed_at = now
    app.payment_confirmed_by = actor_id
    app.license_number = lic_num
    app.qr_verify_url = verify_url
    app.president_action_token = None
    app.dt_action_token = None

    profile.license_number = lic_num
    profile.license_status = "approved"
    # Validity: 1 year for all cards/licenses, EXCEPT President / Vice-President / SG National (no duration)
    user_role = profile.user.role if profile.user else "danseur"
    if user_role in ("president", "vice_president", "secretaire_general"):
        profile.license_valid_until = None
    else:
        profile.license_valid_until = now.date() + timedelta(days=365)

    pdf_filename = generate_license_pdf(profile, app, verify_url)
    app.pdf_path = pdf_filename

    db.add(AuditLog(
        actor_user_id=actor_id,
        actor_name=actor_name,
        actor_role=actor_role,
        action="LICENSE_ISSUED_AFTER_PAYMENT",
        target_type="license_application",
        target_id=str(app.id),
        details=f"Paiement confirmé → Licence officielle émise : {lic_num}. {comment or ''}".strip(),
        ip_address=ip,
    ))

    scope = _license_scope_label(app)
    subject = f"[FECODAS] Paiement confirmé ! Votre licence officielle {lic_num} est disponible"
    valid_line = (
        f"- Validité (1 an) : jusqu'au {profile.license_valid_until.strftime('%d/%m/%Y')}\n"
        if profile.license_valid_until
        else ""
    )
    body = (
        f"Bonjour {profile.first_name} {profile.last_name}"
        f"{' « ' + profile.athlete_nickname + ' »' if profile.athlete_nickname else ''},\n\n"
        f"Votre paiement a été confirmé ! Votre licence fédérale {scope} {app.season_year} est officiellement active :\n"
        f"- Numéro de licence : {lic_num}\n"
        f"- Portée : {scope}\n"
        f"{valid_line}"
        f"- Vérification QR Code : {verify_url}\n\n"
        f"Ouvrez l'onglet « Ma Carte Mobile » sur le portail FECODAS pour conserver votre licence hors-ligne sur votre téléphone et télécharger le PDF officiel."
    )
    # Deliver license via the exact contact method the athlete provided at registration (Email, WhatsApp, or both)
    delivery_channel = profile.notification_channel or app.response_channel or None
    if delivery_channel == "both":
        if not (profile.email or (profile.user and profile.user.email)):
            delivery_channel = "whatsapp"
        elif not (profile.whatsapp_number or profile.phone_primary or (profile.user and profile.user.phone)):
            delivery_channel = "email"

    notify_member(
        db,
        profile,
        subject,
        body,
        channel_override=delivery_channel,
        action_url=verify_url,
        related_entity=f"license:{app.id}",
    )
    return app


def _execute_step1(db: Session, app: LicenseApplication, decision: str, comment: Optional[str], actor_id: Optional[int], actor_name: str, actor_role: str, ip: Optional[str] = None):
    now = datetime.now(timezone.utc)
    profile = app.profile
    if decision == "reject":
        app.status = "rejected"
        app.rejected_by = actor_id
        app.rejected_at = now
        app.rejection_reason = comment or "Refusé à la 1ère étape (DT / DT Adjoint / Coach National)."
        app.dt_action_token = None
        profile.license_status = "rejected"
        notify_member(
            db, profile,
            f"[FECODAS] Demande de licence #{app.id} — Action requise (Étape 1)",
            f"Bonjour {profile.first_name}, votre demande de licence n'a pas été validée à l'étape 1. Motif : {app.rejection_reason}",
            channel_override=app.response_channel,
            related_entity=f"license:{app.id}",
        )
        db.add(AuditLog(
            actor_user_id=actor_id, actor_name=actor_name, actor_role=actor_role,
            action="LICENSE_REJECTED_STEP1", target_type="license_application", target_id=str(app.id),
            details=app.rejection_reason, ip_address=ip,
        ))
        return

    app.dt_validated_by = actor_id
    app.dt_validated_at = now
    app.dt_comment = comment or f"1ère validation approuvée ({actor_role.replace('_', ' ')})."
    app.dt_action_token = None
    app.status = "pending_step2"
    profile.license_status = "pending_step2"

    _notify_step2_authorities(db, app, profile)

    notify_member(
        db, profile,
        f"[FECODAS] 1ère validation réussie — Licence #{app.id}",
        f"Bonjour {profile.first_name}, la 1ère étape (DT / DT Adjoint / Coach National) a été validée. Votre dossier passe maintenant à la 2ème validation (Président / Vice-Président / SG).",
        channel_override=app.response_channel,
        related_entity=f"license:{app.id}",
    )
    db.add(AuditLog(
        actor_user_id=actor_id, actor_name=actor_name, actor_role=actor_role,
        action="LICENSE_VALIDATED_STEP1", target_type="license_application", target_id=str(app.id),
        details=f"Étape 1 validée → pending_step2. Commentaire : {app.dt_comment}",
        ip_address=ip,
    ))


def _execute_step2(db: Session, app: LicenseApplication, decision: str, comment: Optional[str], actor_id: Optional[int], actor_name: str, actor_role: str, ip: Optional[str] = None):
    now = datetime.now(timezone.utc)
    profile = app.profile
    if decision == "reject":
        app.status = "rejected"
        app.rejected_by = actor_id
        app.rejected_at = now
        app.rejection_reason = comment or "Refusé à la 2ème validation (Président / Vice-Président / SG)."
        app.president_action_token = None
        profile.license_status = "rejected"
        notify_member(
            db, profile,
            f"[FECODAS] Décision sur votre demande de licence #{app.id}",
            f"Bonjour {profile.first_name}, votre demande de licence n'a pas été approuvée à l'étape 2. Motif : {app.rejection_reason}",
            channel_override=app.response_channel,
            related_entity=f"license:{app.id}",
        )
        db.add(AuditLog(
            actor_user_id=actor_id, actor_name=actor_name, actor_role=actor_role,
            action="LICENSE_REJECTED_STEP2", target_type="license_application", target_id=str(app.id),
            details=app.rejection_reason, ip_address=ip,
        ))
        return

    app.president_validated_by = actor_id
    app.president_validated_at = now
    app.president_comment = comment or f"2ème validation confirmée ({actor_role.replace('_', ' ')})."
    app.president_action_token = None
    app.status = "awaiting_payment"
    profile.license_status = "awaiting_payment"

    _send_payment_request_to_athlete(db, app, profile)

    db.add(AuditLog(
        actor_user_id=actor_id, actor_name=actor_name, actor_role=actor_role,
        action="LICENSE_VALIDATED_STEP2_AWAITING_PAYMENT", target_type="license_application", target_id=str(app.id),
        details=f"Étape 2 confirmée → awaiting_payment (invitation paiement envoyée au danseur). Commentaire : {app.president_comment}",
        ip_address=ip,
    ))


@router.post("/apply")
def submit_license_application(
    payload: LicenseSubmitRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_write_access(user)
    profile = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.disciplines), joinedload(MemberProfile.club), joinedload(MemberProfile.user))
        .filter(MemberProfile.user_id == user.id)
        .first()
    )
    if not profile:
        raise HTTPException(status_code=404, detail="Profil introuvable.")

    if user.role != "danseur" or profile.profile_category != "danseur":
        raise HTTPException(
            status_code=400,
            detail="La demande de Licence est réservée exclusivement aux Athlètes / Danseurs. L'Administration, le Staff, la Présidence et la Vice-Présidence relèvent de la Carte de Service officielle.",
        )

    if not profile.first_name or not profile.last_name:
        raise HTTPException(status_code=400, detail="Veuillez renseigner votre nom et prénom dans votre profil avant de soumettre.")
    if not (profile.email or profile.phone_primary or user.email or user.phone):
        raise HTTPException(status_code=400, detail="Au moins un email ou un numéro de téléphone est obligatoire.")

    season = payload.season_year or datetime.now().year
    existing = (
        db.query(LicenseApplication)
        .filter(
            LicenseApplication.profile_id == profile.id,
            LicenseApplication.season_year == season,
            LicenseApplication.status.in_(["pending_step1", "pending_step2", "awaiting_payment", "pending_coach", "pending_dt", "pending_sg", "pending_president", "approved"]),
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail=f"Une demande ou licence existe déjà pour la saison {season} (statut : {existing.status}).")

    app = LicenseApplication(
        profile_id=profile.id,
        season_year=season,
        request_national_license=payload.request_national_license,
        request_international_license=payload.request_international_license,
        response_channel=payload.response_channel,
        status="pending_step1",
        applicant_note=payload.applicant_note,
    )
    profile.request_national_license = payload.request_national_license
    profile.request_international_license = payload.request_international_license
    profile.notification_channel = payload.response_channel
    profile.license_status = "pending_step1"
    db.add(app)
    db.flush()

    discs = ", ".join(d.name for d in (profile.disciplines or [])) or "Non spécifié"
    scope = _license_scope_label(app)
    nick = f" « {profile.athlete_nickname} »" if profile.athlete_nickname else ""
    club_name = profile.club.name if profile.club else "FECODAS Direct"

    # 1. Instant acknowledgment to the athlete (Email and/or WhatsApp)
    ack_msg = (
        f"Bonjour {profile.first_name}{nick}, votre demande de licence {scope} {season} (Dossier #{app.id}) "
        f"a bien été prise en compte instantanément ! Circuit : "
        f"1) Validation DT / DT Adjoint / Coach National → 2) Confirmation Président / Vice-Président / SG → 3) Paiement → Émission officielle de votre licence."
    )
    ack_logs = notify_member(
        db,
        profile,
        f"[FECODAS] Demande de licence #{app.id} prise en compte ({scope})",
        ack_msg,
        channel_override=app.response_channel,
        related_entity=f"license:{app.id}",
    )

    # 2. Immediate alert to DT, Coach National, SG, Vice-President & President (Email + WhatsApp)
    dt_email = get_setting(db, "technical_director_email", settings.TECHNICAL_DIRECTOR_EMAIL)
    dt_phone = get_setting(db, "technical_director_phone", settings.TECHNICAL_DIRECTOR_PHONE)
    coach_email = get_setting(db, "coach_email", "coach.national@fecodas.cd")
    coach_phone = get_setting(db, "coach_phone", "+243810000005")
    sg_email = get_setting(db, "sg_email", settings.SG_EMAIL)
    sg_phone = get_setting(db, "sg_phone", settings.SG_PHONE)
    vp_email = get_setting(db, "vice_president_email", settings.VICE_PRESIDENT_EMAIL)
    vp_phone = get_setting(db, "vice_president_phone", settings.VICE_PRESIDENT_PHONE)
    pres_email = get_setting(db, "president_email", settings.PRESIDENT_EMAIL)
    pres_phone = get_setting(db, "president_phone", settings.PRESIDENT_PHONE)

    step1_token = create_validation_token(app.id, "step1", dt_email)
    app.dt_action_token = step1_token
    step1_direct_url = f"{settings.APP_BASE_URL}/#/direct-validate/{step1_token}"

    notified_officials: List[str] = []

    step1_subject = f"[FECODAS] Nouvelle demande de licence #{app.id} — Étape 1 (DT / DT Adjoint / Coach National)"
    step1_body = (
        f"Un danseur / athlète vient de soumettre une demande de licence {season} ({scope}) :\n"
        f"- Athlète : {profile.first_name} {profile.last_name}{nick}\n"
        f"- Club : {club_name} • Discipline(s) : {discs} • Niveau : {profile.level or '—'}\n\n"
        f"Étape 1 requise — Validez en tant que DT / DT Adjoint / Coach National via ce lien sécurisé :\n{step1_direct_url}"
    )
    for lbl, mail, phone in [
        ("Directeur Technique", dt_email, dt_phone),
        ("Coach National", coach_email, coach_phone),
    ]:
        send_email_notification(db, mail, step1_subject, step1_body, recipient_name=f"{lbl} FECODAS", action_url=step1_direct_url, related_entity=f"license:{app.id}")
        send_whatsapp_notification(db, phone, step1_body, recipient_name=f"{lbl} FECODAS", subject=step1_subject, action_url=step1_direct_url, related_entity=f"license:{app.id}")
        notified_officials.append(f"{lbl} (Étape 1)")

    # If the applicant belongs to a Provincial League (e.g. Ligue de Lubumbashi, Ligue de Kinshasa...), also notify its approved Président de la Ligue for Step 1!
    if profile.league_name:
        league_presidents = (
            db.query(User)
            .join(MemberProfile, User.id == MemberProfile.user_id)
            .filter(
                User.role == "president_ligue",
                User.validator_approved == True,
                User.is_active == True,
                MemberProfile.league_name == profile.league_name,
            )
            .all()
        )
        for lp in league_presidents:
            lp_name = _actor_label(lp)
            if lp.email:
                send_email_notification(db, lp.email, step1_subject, step1_body, recipient_name=f"Président {profile.league_name} ({lp_name})", action_url=step1_direct_url, related_entity=f"license:{app.id}")
            if lp.phone:
                send_whatsapp_notification(db, lp.phone, step1_body, recipient_name=f"Président {profile.league_name} ({lp_name})", subject=step1_subject, action_url=step1_direct_url, related_entity=f"license:{app.id}")
            notified_officials.append(f"Président {profile.league_name} (Étape 1)")

    alert_subject = f"[FECODAS] Nouvelle demande de licence #{app.id} — {profile.first_name} {profile.last_name}"
    alert_body = (
        f"Information Direction : un athlète vient de soumettre une demande de licence {scope} {season} (Dossier #{app.id}).\n"
        f"- Athlète : {profile.first_name} {profile.last_name}{nick}\n"
        f"- Club : {club_name} • Discipline(s) : {discs}\n"
        f"- Statut : Étape 1 en attente (DT / DT Adjoint / Coach National), puis Étape 2 (Président / VP / SG), puis Paiement."
    )
    for lbl, mail, phone in [
        ("Secrétaire Général", sg_email, sg_phone),
        ("Vice-Président", vp_email, vp_phone),
        ("Président", pres_email, pres_phone),
    ]:
        send_email_notification(db, mail, alert_subject, alert_body, recipient_name=f"{lbl} FECODAS", related_entity=f"license:{app.id}")
        send_whatsapp_notification(db, phone, alert_body, recipient_name=f"{lbl} FECODAS", subject=alert_subject, related_entity=f"license:{app.id}")
        notified_officials.append(lbl)

    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=_actor_label(user),
        actor_role=user.role,
        action="LICENSE_SUBMITTED",
        target_type="license_application",
        target_id=str(app.id),
        details=f"Demande {scope} {season} soumise. Accusé instantané envoyé + alerte DT, Coach National, SG, VP et Président.",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    db.refresh(app)

    result = serialize_application(app, db, include_tokens=False)
    result["instant_ack"] = ack_msg
    result["notified_officials"] = notified_officials
    result["ack_whatsapp_link"] = next((lg.whatsapp_link for lg in ack_logs if lg.whatsapp_link), None)
    return result


@router.get("")
def list_license_applications(
    status_filter: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(LicenseApplication).options(
        joinedload(LicenseApplication.profile).joinedload(MemberProfile.disciplines),
        joinedload(LicenseApplication.profile).joinedload(MemberProfile.club),
        joinedload(LicenseApplication.profile).joinedload(MemberProfile.user),
    )

    if user.role == "danseur" and not user.can_validate_licenses:
        query = query.join(MemberProfile).filter(MemberProfile.user_id == user.id)
    elif user.role == "danseur" and user.can_validate_licenses:
        my_league = user.profile.league_name if user.profile else None
        if my_league:
            query = query.join(MemberProfile).filter(
                (MemberProfile.league_name == my_league) | (MemberProfile.user_id == user.id)
            )
        else:
            query = query.join(MemberProfile).filter((MemberProfile.profile_category == "danseur") | (MemberProfile.user_id == user.id))
    elif user.role in ("president_ligue", "secretaire_ligue", "dt_ligue"):
        my_league = user.profile.league_name if user.profile else None
        if my_league:
            query = query.join(MemberProfile).filter(
                (MemberProfile.league_name == my_league) | (MemberProfile.user_id == user.id)
            )
        else:
            query = query.join(MemberProfile).filter((MemberProfile.profile_category == "danseur") | (MemberProfile.user_id == user.id))
    elif user.role in ("entraineur", "coach_national", "coach_adjoint", "directeur_technique", "directeur_technique_adjoint", "staff_technique", "staff_medical", "juge"):
        query = query.join(MemberProfile).filter(
            (MemberProfile.profile_category == "danseur") | (MemberProfile.user_id == user.id)
        )
    elif user.role in ("secretaire_general", "secretaire_general_adjoint", "tresorier", "observateur", "interprete"):
        query = query.join(MemberProfile).join(User, MemberProfile.user_id == User.id).filter(
            ~User.role.in_(["president", "vice_president"])
        )

    if status_filter:
        query = query.filter(LicenseApplication.status == status_filter)

    apps = query.order_by(LicenseApplication.submitted_at.desc()).all()
    show_tokens = user.role in (
        "president", "vice_president",
        "directeur_technique", "directeur_technique_adjoint",
        "secretaire_general", "secretaire_general_adjoint",
        "coach_national",
    )
    return [serialize_application(a, db, include_tokens=show_tokens) for a in apps]


def _is_kinshasa_dossier(profile: MemberProfile) -> bool:
    """Kinshasa = 1ère validation par le Directeur Technique; Province = 1ère validation par le Président de la Ligue."""
    if profile.league_name and profile.league_name.strip():
        return "kinshasa" in profile.league_name.lower()
    city = (profile.residence_city or (profile.club.city if profile.club else "") or "").strip().lower()
    if not city:
        return True
    return "kinshasa" in city


@router.post("/{app_id}/validate-step1")
@router.post("/{app_id}/validate-dt")
@router.post("/{app_id}/validate-coach")
def validate_step1(
    app_id: int,
    payload: ValidationDecisionRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Step 1 validation:
    - En Province : par le Président de la Ligue (doté du droit can_validate_licenses par Président/VP)
    - À Kinshasa : par le Directeur Technique (doté du droit can_validate_licenses par Président/VP)
    - Ou par le Président / Vice-Président / membre expressément habilité par le Président/VP.
    """
    require_write_access(user)
    is_top = user.role in ("president", "vice_president")
    if not is_top and not bool(user.can_validate_licenses):
        raise HTTPException(
            status_code=403,
            detail="Droit refusé : le Président ou le Vice-Président doit vous attribuer le droit de validation des licences.",
        )

    app = (
        db.query(LicenseApplication)
        .options(
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.disciplines),
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.club),
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.user),
        )
        .filter(LicenseApplication.id == app_id)
        .first()
    )
    if not app:
        raise HTTPException(status_code=404, detail="Demande introuvable.")
    if app.status not in ("pending_step1", "pending_coach", "pending_dt"):
        raise HTTPException(status_code=400, detail=f"Cette demande n'est pas en attente de la 1ère validation (statut actuel : {app.status}).")

    # Enforce strict geographic Step 1 rule (unless President or Vice-President supervises directly)
    if not is_top:
        is_kin = _is_kinshasa_dossier(app.profile)
        if is_kin:
            # Kinshasa -> Directeur Technique (not a provincial League President)
            if user.role in ("president_ligue", "dt_ligue"):
                my_lg = (user.profile.league_name if user.profile else "") or ""
                if "kinshasa" not in my_lg.lower():
                    raise HTTPException(
                        status_code=403,
                        detail="À Kinshasa, la 1ère validation de la licence doit être effectuée par le Directeur Technique.",
                    )
        else:
            # Province -> Président de la Ligue de cette province
            prov_label = app.profile.league_name or app.profile.residence_city or "Province"
            if user.role in ("directeur_technique", "directeur_technique_adjoint", "coach_national"):
                raise HTTPException(
                    status_code=403,
                    detail=f"En province ({prov_label}), la 1ère validation de la licence doit être effectuée par le Président de la Ligue.",
                )
            if user.profile and user.profile.league_name and app.profile.league_name:
                if user.profile.league_name != app.profile.league_name:
                    raise HTTPException(
                        status_code=403,
                        detail=f"Vous ne pouvez valider que les dossiers de votre ligue ({user.profile.league_name}).",
                    )

    _execute_step1(
        db, app, payload.decision, payload.comment,
        user.id, _actor_label(user), user.role,
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return serialize_application(app, db, include_tokens=True)


@router.post("/{app_id}/invalidate")
def invalidate_license_application(
    app_id: int,
    payload: LicenseInvalidateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Allows President, Vice-President, or any validator granted `can_validate_licenses` to invalidate/revoke a license."""
    require_write_access(user)
    is_top = user.role in ("president", "vice_president")
    if not is_top and not bool(user.can_validate_licenses):
        raise HTTPException(
            status_code=403,
            detail="Droit refusé : vous devez disposer du droit de validation/invalidation des licences attribué par le Président ou Vice-Président.",
        )

    app = (
        db.query(LicenseApplication)
        .options(joinedload(LicenseApplication.profile).joinedload(MemberProfile.user))
        .filter(LicenseApplication.id == app_id)
        .first()
    )
    if not app:
        raise HTTPException(status_code=404, detail="Dossier de licence introuvable.")

    now = datetime.now(timezone.utc)
    reason = (payload.comment or "Licence invalidée par l'autorité fédérale.").strip()
    app.status = "revoked"
    app.rejected_by = user.id
    app.rejected_at = now
    app.rejection_reason = reason
    app.profile.license_status = "revoked"

    notify_member(
        db, app.profile,
        f"[FECODAS] Invalidation de votre licence ({app.license_number or '#' + str(app.id)})",
        f"Bonjour {app.profile.first_name}, votre licence FECODAS a été invalidée / suspendue par {_actor_label(user)}. Motif : {reason}",
        channel_override=app.response_channel or None,
        related_entity=f"license:{app.id}",
    )
    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=_actor_label(user),
        actor_role=user.role,
        action="LICENSE_INVALIDATED",
        target_type="license_application",
        target_id=str(app.id),
        details=f"Licence {app.license_number or '#' + str(app.id)} invalidée. Motif : {reason}",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return serialize_application(app, db)


def _card_workflow_type(role: str, profile: MemberProfile) -> str:
    """
    4-tier Member Card Validation Hierarchy:
    - presidency: Président & Vice-Président -> validée par Admin Système
    - sg_level: SG & SG Adjoint -> validée par Président ou Vice-Président
    - league_member: Membres de ligue provinciale (Secrétaire Ligue, DT Ligue, Coach Ligue, etc.)
        -> 1ère validation : Président de la Ligue | 2ème validation : SG National (+ avise Présidence) | Visibilité : Président/VP
    - national_official: DTN, Coach National, Président de Ligue Provinciale, Staff Médical, Staff, Trésorier, Juges, Interprètes, etc.
        -> 1ère validation : SG ou SG Adjoint | 2ème validation : Président ou Vice-Président
    - athlete: Danseur / Artiste -> Circuit Licence + Paiement
    """
    eff_role = (profile.user.requested_role if (profile.user and profile.user.account_status == "pending_approval" and profile.user.requested_role) else role) or "danseur"
    if eff_role in ("president", "vice_president"):
        return "presidency"
    if eff_role in ("secretaire_general", "secretaire_general_adjoint"):
        return "sg_level"
    if eff_role == "danseur" and profile.profile_category == "danseur":
        return "athlete"
    if eff_role == "president_ligue":
        return "national_official"  # Président de ligue provinciale -> 1. SG/SG Adjoint -> 2. Président/VP
    if eff_role in ("secretaire_ligue", "dt_ligue", "entraineur", "coach_adjoint"):
        return "league_member"
    if profile.league_name and "kinshasa" not in profile.league_name.lower():
        return "league_member"
    return "national_official"


def _card_stage_label(wf_type: str, status: str) -> str:
    if status == "approved":
        return "Carte de Service validée & active"
    if status == "rejected":
        return "Demande refusée"
    if status == "revoked":
        return "Carte de Service invalidée / révoquée"
    if wf_type == "presidency" or status == "pending_admin_systeme":
        return "En attente de validation par l'Admin Système"
    if wf_type == "sg_level" or status == "pending_presidency":
        return "En attente de validation par le Président ou le Vice-Président"
    if wf_type == "league_member":
        if status == "pending_card_step1":
            return "Étape 1 : En attente Président de la Ligue / DTN"
        if status == "pending_card_step2":
            return "Étape 2 : En attente SG National / Présidence"
    if wf_type == "national_official":
        if status == "pending_card_step1":
            return "Étape 1 : En attente SG / SG Adjoint / DTN"
        if status == "pending_card_step2":
            return "Étape 2 : En attente Président ou Vice-Président"
    return "En cours de validation hiérarchique"


def _notify_both_presidents(db: Session, subject: str, body: str, related_entity: str, action_url: Optional[str] = None):
    pres_mail = get_setting(db, "president_email", settings.PRESIDENT_EMAIL)
    pres_tel = get_setting(db, "president_phone", settings.PRESIDENT_PHONE)
    vp_mail = get_setting(db, "vice_president_email", settings.VICE_PRESIDENT_EMAIL)
    vp_tel = get_setting(db, "vice_president_phone", settings.VICE_PRESIDENT_PHONE)
    for lbl, m_addr, p_addr in [("Président", pres_mail, pres_tel), ("Vice-Président", vp_mail, vp_tel)]:
        send_email_notification(db, m_addr, subject, body, recipient_name=f"{lbl} FECODAS", action_url=action_url, related_entity=related_entity)
        send_whatsapp_notification(db, p_addr, body, recipient_name=f"{lbl} FECODAS", subject=subject, action_url=action_url, related_entity=related_entity)


@router.post("/member/{profile_id}/card-step1")
def validate_member_card_step1(
    profile_id: int,
    payload: ValidationDecisionRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Étape 1 validation carte de membre :
    - Carte Nationale / DTN / Coach National / Président de Ligue / Médical / Staff : validée par SG ou SG Adjoint -> passe à Présidence (Étape 2)
    - Carte de Membre de Ligue : validée par Président de la Ligue -> passe au SG National (Étape 2) + avise la Présidence
    """
    require_write_access(user)
    profile = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.user))
        .filter(MemberProfile.id == profile_id)
        .first()
    )
    if not profile or not profile.user:
        raise HTTPException(status_code=404, detail="Membre introuvable.")

    wf_type = _card_workflow_type(profile.user.role, profile)
    if wf_type == "presidency":
        raise HTTPException(status_code=403, detail="La carte du Président et du Vice-Président doit être validée par l'Admin Système.")
    if wf_type == "sg_level":
        raise HTTPException(status_code=400, detail="La carte du SG ou SG Adjoint est validée directement par le Président ou le Vice-Président.")

    is_pres_or_vp = user.role in ("president", "vice_president", "admin_systeme")
    if wf_type == "league_member":
        if not is_pres_or_vp:
            if user.role != "president_ligue":
                raise HTTPException(status_code=403, detail="Pour une carte de membre de ligue, la 1ère validation appartient au Président de la Ligue.")
            if user.profile and user.profile.league_name and profile.league_name and user.profile.league_name != profile.league_name:
                raise HTTPException(status_code=403, detail=f"Vous ne pouvez valider que les membres de votre ligue ({user.profile.league_name}).")
    else:
        if not is_pres_or_vp and user.role not in ("secretaire_general", "secretaire_general_adjoint", "directeur_technique"):
            raise HTTPException(status_code=403, detail="La 1ère validation de cette carte de service appartient au Secrétaire Général (SG), au SG Adjoint, au DTN ou à la Présidence.")

    now = datetime.now(timezone.utc)
    full_name = f"{profile.first_name} {profile.last_name}".strip()
    if payload.decision == "reject":
        reason = (payload.comment or "Refusé à la 1ère étape de validation de la carte de service.").strip()
        profile.card_validation_status = "rejected"
        profile.license_status = "rejected"
        profile.card_step1_by = user.id
        profile.card_step1_at = now
        profile.card_step1_comment = reason
        notify_member(
            db, profile,
            "[FECODAS] Refus de votre demande de carte de service (Étape 1)",
            f"Bonjour {profile.first_name}, votre demande de carte de service a été refusée par {_actor_label(user)}.\nMotif : {reason}",
            related_entity=f"member_card:{profile.id}",
        )
        db.add(AuditLog(
            actor_user_id=user.id, actor_name=_actor_label(user), actor_role=user.role,
            action="MEMBER_CARD_STEP1_REJECTED", target_type="member_profile", target_id=str(profile.id),
            details=f"Carte #{profile.id} ({full_name}) refusée à l'Étape 1. Motif : {reason}",
            ip_address=request.client.host if request.client else None,
        ))
        db.commit()
        return {"profile_id": profile.id, "card_validation_status": profile.card_validation_status, "card_workflow_type": wf_type}

    profile.card_step1_by = user.id
    profile.card_step1_at = now
    profile.card_step1_comment = payload.comment or f"1ère validation approuvée par {_actor_label(user)}."
    profile.card_validation_status = "pending_card_step2"
    profile.license_status = "pending_step2"

    if wf_type == "league_member":
        # Notify SG National + notify BOTH Presidents
        sg_mail = get_setting(db, "sg_email", settings.SG_EMAIL)
        sg_tel = get_setting(db, "sg_phone", settings.SG_PHONE)
        msg_sg = (
            f"Carte de membre de ligue ({profile.league_name or 'Ligue'}) — 1ère validation OK par {_actor_label(user)} :\n"
            f"- Membre : {full_name} ({profile.federation_function or profile.sub_category})\n"
            f"Merci d'effectuer la 2ème validation (SG National) sur le portail FECODAS."
        )
        send_email_notification(db, sg_mail, f"[FECODAS] 2ème validation (SG National) — Carte Ligue de {full_name}", msg_sg, recipient_name="Secrétaire Général National", related_entity=f"member_card:{profile.id}")
        send_whatsapp_notification(db, sg_tel, msg_sg, recipient_name="Secrétaire Général National", subject=f"2ème validation carte {full_name}", related_entity=f"member_card:{profile.id}")
        _notify_both_presidents(
            db,
            f"[FECODAS] Avis Présidence — Carte de ligue {full_name} (Étape 1 validée)",
            f"La demande de carte de membre de ligue de {full_name} ({profile.league_name or 'Province'}) a été validée en Étape 1 par {_actor_label(user)} et transmise au SG National.",
            related_entity=f"member_card:{profile.id}",
        )
    else:
        # National official -> Step 2 is President or Vice-President
        _notify_both_presidents(
            db,
            f"[FECODAS] 2ème validation Présidence requise — Carte membre de {full_name}",
            (
                f"La carte de membre de {full_name} ({profile.federation_function or profile.sub_category}) a reçu la 1ère validation par {_actor_label(user)}.\n"
                f"Votre validation finale (Président ou Vice-Président) est requise pour rendre sa carte visible et active."
            ),
            related_entity=f"member_card:{profile.id}",
        )

    db.add(AuditLog(
        actor_user_id=user.id, actor_name=_actor_label(user), actor_role=user.role,
        action="MEMBER_CARD_STEP1_APPROVED", target_type="member_profile", target_id=str(profile.id),
        details=f"Carte #{profile.id} ({full_name}, {wf_type}) validée Étape 1 → pending_card_step2.",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {"profile_id": profile.id, "card_validation_status": profile.card_validation_status, "card_workflow_type": wf_type}


@router.post("/member/{profile_id}/card-step2")
def validate_member_card_step2(
    profile_id: int,
    payload: ValidationDecisionRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Étape 2 validation carte de membre :
    - Carte de Membre de Ligue : validée par SG National -> avise la Présidence (passe à pending_presidency pour visibilité par Président/VP)
    - Carte Nationale / DTN / Coach National / Président de Ligue / Médical / Staff / SG / SG Adjoint : validée par Président ou Vice-Président -> Carte visible & active !
    """
    require_write_access(user)
    profile = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.user))
        .filter(MemberProfile.id == profile_id)
        .first()
    )
    if not profile or not profile.user:
        raise HTTPException(status_code=404, detail="Membre introuvable.")

    wf_type = _card_workflow_type(profile.user.role, profile)
    if wf_type == "presidency":
        raise HTTPException(status_code=403, detail="La carte du Président et du Vice-Président doit être validée par l'Admin Système.")

    now = datetime.now(timezone.utc)
    full_name = f"{profile.first_name} {profile.last_name}".strip()
    is_pres_or_vp = user.role in ("president", "vice_president", "admin_systeme")

    if wf_type == "league_member" and not is_pres_or_vp:
        # League member Step 2 = SG National -> notifies Presidency for final visibility!
        if user.role != "secretaire_general":
            raise HTTPException(status_code=403, detail="La 2ème validation d'une carte de membre de ligue appartient au Secrétaire Général National (SG).")
        if profile.card_validation_status == "pending_card_step1":
            raise HTTPException(status_code=400, detail="La 1ère validation par le Président de la Ligue doit être effectuée avant la 2ème validation par le SG National.")

        if payload.decision == "reject":
            reason = (payload.comment or "Refusé par le SG National (Étape 2).").strip()
            profile.card_validation_status = "rejected"
            profile.license_status = "rejected"
            profile.card_step2_by = user.id
            profile.card_step2_at = now
            profile.card_step2_comment = reason
            notify_member(
                db, profile,
                "[FECODAS] Refus de votre carte de membre de ligue (SG National)",
                f"Bonjour {profile.first_name}, votre demande de carte de membre a été refusée par le SG National.\nMotif : {reason}",
                related_entity=f"member_card:{profile.id}",
            )
            db.commit()
            return {"profile_id": profile.id, "card_validation_status": profile.card_validation_status, "card_workflow_type": wf_type}

        profile.card_step2_by = user.id
        profile.card_step2_at = now
        profile.card_step2_comment = payload.comment or f"2ème validation SG National effectuée par {_actor_label(user)}."
        profile.card_validation_status = "pending_presidency"
        profile.license_status = "pending_step2"

        _notify_both_presidents(
            db,
            f"[FECODAS] Avis Présidence — Carte de ligue {full_name} validée par SG National",
            (
                f"La carte de membre de ligue de {full_name} ({profile.league_name or 'Province'}) a été validée :\n"
                f"1. Président de la Ligue ✓\n"
                f"2. Secrétaire Général National ({_actor_label(user)}) ✓\n\n"
                f"Votre validation finale (Président ou Vice-Président) est requise pour débloquer la visibilité de la carte."
            ),
            related_entity=f"member_card:{profile.id}",
        )
        db.add(AuditLog(
            actor_user_id=user.id, actor_name=_actor_label(user), actor_role=user.role,
            action="MEMBER_CARD_STEP2_SG_APPROVED", target_type="member_profile", target_id=str(profile.id),
            details=f"Carte ligue #{profile.id} ({full_name}) validée Étape 2 par SG National → Présidence avisée (pending_presidency).",
            ip_address=request.client.host if request.client else None,
        ))
        db.commit()
        return {"profile_id": profile.id, "card_validation_status": profile.card_validation_status, "card_workflow_type": wf_type}

    # For national_official, sg_level, or President/VP final visa on league_member: ONLY President or Vice-President!
    if not is_pres_or_vp:
        raise HTTPException(status_code=403, detail="La validation finale (visibilité de la carte) appartient exclusivement au Président ou au Vice-Président.")
    if wf_type == "national_official" and profile.card_validation_status == "pending_card_step1" and user.role != "admin_systeme":
        raise HTTPException(status_code=400, detail="La 1ère validation par le SG ou SG Adjoint doit être effectuée avant la 2ème validation par la Présidence.")

    if payload.decision == "reject":
        reason = (payload.comment or "Refusé par la Présidence.").strip()
        profile.card_validation_status = "rejected"
        profile.license_status = "rejected"
        profile.card_step2_by = user.id
        profile.card_step2_at = now
        profile.card_step2_comment = reason
        notify_member(
            db, profile,
            "[FECODAS] Refus de votre carte de membre",
            f"Bonjour {profile.first_name}, votre demande de carte de membre a été refusée par {_actor_label(user)}.\nMotif : {reason}",
            related_entity=f"member_card:{profile.id}",
        )
        db.commit()
        return {"profile_id": profile.id, "card_validation_status": profile.card_validation_status, "card_workflow_type": wf_type}

    # Final Presidency Approval -> card becomes VISIBLE & ACTIVE!
    target_u = profile.user
    if target_u.account_status == "pending_approval" and target_u.requested_role:
        target_u.role = target_u.requested_role
        target_u.requested_role = None
        target_u.account_status = "active"
        target_u.validator_approved = True
        target_u.validator_approved_by = user.id
        target_u.validator_approved_at = now

    profile.card_validation_status = "approved"
    profile.license_status = "approved"
    profile.card_presidency_validated_by = user.id
    profile.card_presidency_validated_at = now
    if not profile.card_step2_at:
        profile.card_step2_by = user.id
        profile.card_step2_at = now
        profile.card_step2_comment = payload.comment or f"Validée par {_actor_label(user)}."
    if target_u.role in ("president", "vice_president", "secretaire_general"):
        profile.license_valid_until = None
    else:
        profile.license_valid_until = date.today() + timedelta(days=365)
    if target_u.role != "danseur":
        ensure_official_matricule(db, profile)

    notify_member(
        db, profile,
        "[FECODAS] Votre Carte de Service officielle est validée et visible !",
        f"Bonjour {profile.first_name}, votre Carte de Service officielle FECODAS a été validée par {_actor_label(user)}. Elle est désormais visible et téléchargeable dans l'onglet « Ma Carte Mobile ».",
        related_entity=f"member_card:{profile.id}",
    )
    db.add(AuditLog(
        actor_user_id=user.id, actor_name=_actor_label(user), actor_role=user.role,
        action="MEMBER_CARD_PRESIDENCY_APPROVED", target_type="member_profile", target_id=str(profile.id),
        details=f"Carte #{profile.id} ({full_name}) validée définitivement par {_actor_label(user)} → visible & active.",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {
        "profile_id": profile.id,
        "card_validation_status": profile.card_validation_status,
        "license_status": profile.license_status,
        "official_matricule": profile.official_matricule,
        "card_visible": True,
    }


@router.post("/member/{profile_id}/card-decision")
def validate_or_invalidate_member_card(
    profile_id: int,
    payload: CardValidationRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Validate, refuse, or invalidate a member card enforcing the exact 4-tier FECODAS hierarchy:
    - Président / Vice-Président cards: ONLY Admin Système (`admin_systeme`)
    - SG / SG Adjoint cards: ONLY Président or Vice-Président (or Admin Système)
    - National / League cards: President/VP (or member granted `can_validate_member_cards` for invalidation/refusal)
    """
    require_write_access(user)
    profile = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.user))
        .filter(MemberProfile.id == profile_id)
        .first()
    )
    if not profile:
        raise HTTPException(status_code=404, detail="Membre introuvable.")

    target_role = profile.user.role if profile.user else "danseur"
    wf_type = _card_workflow_type(target_role, profile)
    is_sys_admin = user.role == "admin_systeme"
    is_pres_or_vp = user.role in ("president", "vice_president")

    # Tier 1: President & Vice-President cards -> ONLY Admin Système!
    if wf_type == "presidency":
        if not is_sys_admin:
            raise HTTPException(
                status_code=403,
                detail="La carte du Président et du Vice-Président doit être validée ou invalidée exclusivement par l'Admin Système.",
            )
    # Tier 2: SG & SG Adjoint -> ONLY President or Vice-President (or Admin Système)!
    elif wf_type == "sg_level":
        if not (is_pres_or_vp or is_sys_admin):
            raise HTTPException(
                status_code=403,
                detail="La carte du Secrétaire Général (SG) et de son Adjoint doit être validée exclusivement par le Président ou le Vice-Président.",
            )
    else:
        is_core_service_validator = (
            is_pres_or_vp
            or is_sys_admin
            or bool(getattr(user, "is_admin", False))
            or bool(user.can_validate_member_cards)
            or (bool(user.validator_approved) and user.role in ("secretaire_general", "directeur_technique"))
        )
        if not is_core_service_validator:
            raise HTTPException(
                status_code=403,
                detail="Droit refusé : la validation des cartes de service est réservée au SG, au Président, au Vice-Président, au Directeur Technique ou aux validateurs habilités.",
            )

    now = datetime.now(timezone.utc)
    if payload.decision == "validate":
        profile.license_status = "approved"
        profile.card_validation_status = "approved"
        profile.card_presidency_validated_by = user.id
        profile.card_presidency_validated_at = now
        if target_role in ("president", "vice_president", "secretaire_general"):
            profile.license_valid_until = None
        else:
            profile.license_valid_until = date.today() + timedelta(days=365)
        if target_role != "danseur":
            ensure_official_matricule(db, profile)
        action = "MEMBER_CARD_VALIDATED"
        msg = f"Bonjour {profile.first_name}, votre Carte de Service officielle FECODAS a été VALIDÉE par {_actor_label(user)}. {payload.comment or ''}".strip()
        subj = "[FECODAS] Validation de votre Carte de Service"
    elif payload.decision == "refuse":
        reason = (payload.comment or "Demande de carte de service non conforme.").strip()
        profile.license_status = "rejected"
        profile.card_validation_status = "rejected"
        action = "MEMBER_CARD_REFUSED"
        msg = f"Bonjour {profile.first_name}, votre demande de Carte de Service FECODAS a été REFUSÉE par {_actor_label(user)}.\nMotif du refus : {reason}"
        subj = "[FECODAS] Refus de votre demande de Carte de Service — Motif"
    else:
        reason = (payload.comment or "Décision fédérale").strip()
        profile.license_status = "revoked"
        profile.card_validation_status = "revoked"
        action = "MEMBER_CARD_INVALIDATED"
        msg = f"Bonjour {profile.first_name}, votre Carte de Service FECODAS a été INVALIDÉE / SUSPENDUE par {_actor_label(user)}.\nMotif : {reason}"
        subj = "[FECODAS] Invalidation de votre Carte de Service"

    notify_member(
        db, profile,
        subj,
        msg,
        related_entity=f"member_card:{profile.id}",
    )
    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=_actor_label(user),
        actor_role=user.role,
        action=action,
        target_type="member_profile",
        target_id=str(profile.id),
        details=f"Carte membre #{profile.id} ({profile.first_name} {profile.last_name}) → {payload.decision}. {payload.comment or ''}".strip(),
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {
        "profile_id": profile.id,
        "license_status": profile.license_status,
        "card_validation_status": profile.card_validation_status,
        "official_matricule": profile.official_matricule,
        "valid_until": profile.license_valid_until.isoformat() if profile.license_valid_until else None,
    }


@router.post("/{app_id}/validate-step2")
@router.post("/{app_id}/validate-president")
@router.post("/{app_id}/validate-sg")
def validate_step2(
    app_id: int,
    payload: ValidationDecisionRequest,
    request: Request,
    user: User = Depends(require_roles(
        "president", "vice_president", "secretaire_general", "directeur_technique",
        write_required=True, validator_required=True,
    )),
    db: Session = Depends(get_db),
):
    """Step 2 confirmation: SG, President, Vice-President, or Directeur Technique -> triggers payment notification (Email/WhatsApp) to dancer."""
    app = (
        db.query(LicenseApplication)
        .options(
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.disciplines),
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.club),
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.user),
        )
        .filter(LicenseApplication.id == app_id)
        .first()
    )
    if not app:
        raise HTTPException(status_code=404, detail="Demande introuvable.")
    if app.status not in ("pending_step2", "pending_president", "pending_sg"):
        raise HTTPException(
            status_code=400,
            detail=f"La 2ème validation (Président / VP / SG) requiert d'abord la 1ère validation (DT / DT Adjoint / Coach National) — statut actuel : {app.status}.",
        )

    _execute_step2(
        db, app, payload.decision, payload.comment,
        user.id, _actor_label(user), user.role,
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return serialize_application(app, db)


@router.post("/{app_id}/confirm-payment")
def confirm_license_payment_and_issue(
    app_id: int,
    payload: ValidationDecisionRequest,
    request: Request,
    user: User = Depends(require_roles(
        "tresorier", "president", "vice_president", "secretaire_general",
        write_required=True, validator_required=True,
    )),
    db: Session = Depends(get_db),
):
    """Confirms payment on an awaiting_payment application and immediately issues the official license + PDF + QR + notification."""
    app = (
        db.query(LicenseApplication)
        .options(
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.disciplines),
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.club),
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.user),
        )
        .filter(LicenseApplication.id == app_id)
        .first()
    )
    if not app:
        raise HTTPException(status_code=404, detail="Demande introuvable.")
    if app.status != "awaiting_payment":
        raise HTTPException(status_code=400, detail=f"Ce dossier n'est pas en attente de confirmation de paiement (statut actuel : {app.status}).")

    if payload.decision == "reject":
        notify_member(
            db, app.profile,
            f"[FECODAS] Paiement non confirmé — Dossier #{app.id}",
            f"Bonjour {app.profile.first_name}, votre paiement de licence n'a pas encore pu être confirmé. Détail : {payload.comment or 'Veuillez vérifier votre preuve de paiement.'}",
            channel_override=app.response_channel,
            related_entity=f"license:{app.id}",
        )
        db.commit()
        return serialize_application(app, db)

    issue_license_after_payment(
        db, app, user.id, _actor_label(user), user.role,
        comment=payload.comment,
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return serialize_application(app, db)


@router.get("/direct-validate/{token}")
def inspect_direct_validation_link(token: str, db: Session = Depends(get_db)):
    data = decode_validation_token(token)
    app = (
        db.query(LicenseApplication)
        .options(
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.disciplines),
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.club),
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.user),
        )
        .filter(LicenseApplication.id == data["app_id"])
        .first()
    )
    if not app:
        raise HTTPException(status_code=404, detail="Dossier de licence introuvable.")
    return {
        "stage": data["stage"],
        "target_email": data["email"],
        "application": serialize_application(app, db),
    }


@router.post("/direct-validate/{token}")
def execute_direct_validation_link(
    token: str,
    payload: ValidationDecisionRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    data = decode_validation_token(token)
    app = (
        db.query(LicenseApplication)
        .options(
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.disciplines),
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.club),
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.user),
        )
        .filter(LicenseApplication.id == data["app_id"])
        .first()
    )
    if not app:
        raise HTTPException(status_code=404, detail="Dossier introuvable.")

    stage = data["stage"]
    ip = request.client.host if request.client else None

    if stage in ("step1", "dt", "coach"):
        if app.status not in ("pending_step1", "pending_dt", "pending_coach"):
            raise HTTPException(status_code=400, detail="Ce dossier a déjà été traité à l'Étape 1.")
        _execute_step1(
            db, app, payload.decision,
            payload.comment or "Validé à l'Étape 1 via lien sécurisé.",
            None, f"Validation Étape 1 ({data['email']})", "directeur_technique", ip=ip,
        )
        db.commit()
        return serialize_application(app, db)

    if stage in ("step2", "president", "sg"):
        if app.status not in ("pending_step2", "pending_president", "pending_sg"):
            raise HTTPException(status_code=400, detail="Ce dossier n'est plus en attente de la 2ème validation.")
        _execute_step2(
            db, app, payload.decision,
            payload.comment or "Confirmé à l'Étape 2 via lien sécurisé (invitation au paiement envoyée).",
            None, f"Validation Étape 2 ({data['email']})", "president", ip=ip,
        )
        db.commit()
        return serialize_application(app, db)

    raise HTTPException(status_code=400, detail="Étape de validation inconnue.")


def _dancer_payment_cleared(db: Session, user: User, profile: MemberProfile):
    """
    Visibility & download lock:
    - Dancers/Artists: cannot view active QR or download license until validated AND payment confirmed.
    - Officials/Members: card is NOT visible/downloadable until validated by President/VP (or Admin Système for Pres/VP)!
    """
    approved_app = (
        db.query(LicenseApplication)
        .filter(LicenseApplication.profile_id == profile.id, LicenseApplication.status == "approved")
        .order_by(LicenseApplication.president_validated_at.desc())
        .first()
    )
    if user.role != "danseur" or profile.profile_category != "danseur":
        card_ok = (profile.card_validation_status == "approved") and (profile.license_status == "approved")
        return card_ok, approved_app

    has_paid_app = bool(
        approved_app
        and approved_app.license_number
        and approved_app.payment_confirmed_at is not None
    )
    if has_paid_app and profile.license_status == "approved":
        return True, approved_app

    has_confirmed_payment = (
        db.query(Payment)
        .filter(
            Payment.profile_id == profile.id,
            Payment.payment_type == "licence",
            Payment.status == "confirmed",
        )
        .first()
        is not None
    )
    can_dl = bool(profile.license_status == "approved" and profile.license_number and has_confirmed_payment)
    return can_dl, approved_app


@router.get("/my-card")
def get_my_mobile_card(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.disciplines), joinedload(MemberProfile.club), joinedload(MemberProfile.user))
        .filter(MemberProfile.user_id == user.id)
        .first()
    )
    if not profile:
        raise HTTPException(status_code=404, detail="Profil introuvable.")

    can_download, _ = _dancer_payment_cleared(db, user, profile)
    wf_type = _card_workflow_type(user.role, profile)
    is_service_card = (user.role != "danseur") or (profile.profile_category != "danseur")
    is_athlete = not is_service_card
    stage_label = (
        "Paiement requis pour activer la licence"
        if (is_athlete and not can_download)
        else _card_stage_label(wf_type, profile.card_validation_status)
    )

    if is_service_card:
        card_code = profile.official_matricule or f"FCD-MAT-{profile.id:04d}"
    else:
        card_code = profile.license_number or f"FCD-LIC-{profile.id:04d}"
    encoded = urllib.parse.quote(card_code, safe="")
    verify_url = f"{settings.APP_BASE_URL}/#/verify/{encoded}"

    qr_data_uri = None
    if can_download:
        qr = qrcode.QRCode(version=2, box_size=8, border=2)
        qr.add_data(verify_url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#0A2463", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        qr_data_uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    is_direction = profile.profile_category == "direction"
    no_expiry = user.role in ("president", "vice_president", "secretaire_general")
    default_1y = (date.today() + timedelta(days=365)).isoformat()
    clean_func = (profile.federation_function or profile.sub_category or user.role.replace("_", " ").title()).replace("(Compte Privilégié)", "").strip()

    return {
        "country_header": "RÉPUBLIQUE DÉMOCRATIQUE DU CONGO",
        "ministry_header": "MINISTÈRE DES SPORTS ET LOISIRS",
        "document_kind": "service_card" if is_service_card else "athlete_license",
        "document_title": "CARTE DE SERVICE OFFICIELLE" if is_service_card else "LICENCE FÉDÉRALE ATHLÈTE",
        "card_type": "official_member" if is_service_card else "athlete_license",
        "is_direction_national": is_direction,
        "no_expiry": no_expiry,
        "card_visible": can_download,
        "can_download_license": can_download,
        "payment_required": is_athlete and (not can_download),
        "card_validation_status": profile.card_validation_status,
        "card_workflow_type": wf_type,
        "card_validation_stage_label": stage_label,
        "hatched_card": not can_download,
        "horizontal_bar_text": None if can_download else ("DEMANDE EN COURS" if is_athlete else "EN COURS"),
        "oblique_watermark": is_athlete and (not can_download),
        "card_code": card_code if can_download else ("DEMANDE EN COURS" if is_athlete else "EN COURS"),
        "license_number": (profile.license_number if can_download else None) if is_athlete else None,
        "official_matricule": (profile.official_matricule if can_download else None) if is_service_card else None,
        "license_status": profile.license_status,
        "validator_approved": bool(user.validator_approved or user.role in ("president", "vice_president", "admin_systeme")),
        "full_name": f"{profile.first_name} {profile.last_name}".strip(),
        "athlete_nickname": profile.athlete_nickname,
        "category": profile.profile_category,
        "sub_category": profile.sub_category,
        "role": user.role,
        "function": clean_func,
        "league_name": None if is_direction else profile.league_name,
        "club": None if is_direction else (profile.club.name if profile.club else "FECODAS Direct"),
        "city": None if is_direction else (profile.residence_city or (profile.club.city if profile.club else "RDC")),
        "nationality": profile.nationality,
        "disciplines": [d.name for d in (profile.disciplines or [])],
        "level": profile.level,
        "wdsf_license_id": profile.wdsf_license_id,
        "request_national_license": bool(profile.request_national_license),
        "request_international_license": bool(profile.request_international_license),
        "valid_until": None if no_expiry else (profile.license_valid_until.isoformat() if profile.license_valid_until else default_1y),
        "photo_url": f"/api/uploads/{profile.photo_path}" if profile.photo_path else None,
        "verify_url": verify_url if can_download else None,
        "qr_data_uri": qr_data_uri,
        "pdf_url": "/api/licenses/my-card/pdf" if can_download else None,
    }


@router.get("/my-card/pdf")
def download_my_mobile_card_pdf(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.disciplines), joinedload(MemberProfile.club), joinedload(MemberProfile.user))
        .filter(MemberProfile.user_id == user.id)
        .first()
    )
    if not profile:
        raise HTTPException(status_code=404, detail="Profil introuvable.")

    can_download, approved_app = _dancer_payment_cleared(db, user, profile)
    is_service_card = (user.role != "danseur") or (profile.profile_category != "danseur")
    if not can_download:
        raise HTTPException(
            status_code=403,
            detail=(
                "Téléchargement bloqué : votre Carte de Service doit d'abord être validée par la hiérarchie (Président, Vice-Président, SG ou DTN)."
                if is_service_card
                else "Téléchargement bloqué : vous ne pouvez télécharger votre Licence qu'après validation et confirmation de votre paiement."
            ),
        )

    # STRICT DISSOCIATION:
    # - Administration, Staff, Présidence, Vice-Présidence -> ALWAYS Carte de Service PDF
    # - Athlètes / Danseurs -> ALWAYS Licence Fédérale PDF
    if is_service_card:
        card_code = profile.official_matricule or f"FCD-MAT-{profile.id:04d}"
        encoded = urllib.parse.quote(card_code, safe="")
        verify_url = f"{settings.APP_BASE_URL}/#/verify/{encoded}"
        fname = generate_member_card_pdf(profile, verify_url, card_code)
        filepath = GENERATED_PDFS_DIR / fname
        safe_name = card_code.replace("/", "_")
        return FileResponse(str(filepath), media_type="application/pdf", filename=f"Carte_Service_FECODAS_{safe_name}.pdf")

    if approved_app and approved_app.license_number:
        encoded = urllib.parse.quote(approved_app.license_number, safe="")
        verify_url = approved_app.qr_verify_url or f"{settings.APP_BASE_URL}/#/verify/{encoded}"
        fname = generate_license_pdf(profile, approved_app, verify_url)
        approved_app.pdf_path = fname
        db.commit()
        filepath = GENERATED_PDFS_DIR / fname
        safe_name = approved_app.license_number.replace("/", "_")
        return FileResponse(str(filepath), media_type="application/pdf", filename=f"Licence_FECODAS_{safe_name}.pdf")

    raise HTTPException(status_code=403, detail="Licence athlète non encore émise.")


@router.get("/{app_id}/pdf")
def download_license_pdf(
    app_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app = (
        db.query(LicenseApplication)
        .options(
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.disciplines),
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.club),
        )
        .filter(LicenseApplication.id == app_id)
        .first()
    )
    if not app or app.status != "approved" or not app.license_number:
        raise HTTPException(status_code=403, detail="Téléchargement bloqué : licence non encore validée et payée.")

    if user.role == "danseur" and app.profile.user_id != user.id:
        raise HTTPException(status_code=403, detail="Vous ne pouvez télécharger que votre propre licence.")
    if user.role == "danseur" and not app.payment_confirmed_at:
        raise HTTPException(status_code=403, detail="Téléchargement bloqué : votre paiement de licence doit d'abord être confirmé.")

    filepath = GENERATED_PDFS_DIR / Path(app.pdf_path).name if app.pdf_path else None
    if not filepath or not filepath.exists():
        encoded = urllib.parse.quote(app.license_number, safe="")
        verify_url = app.qr_verify_url or f"{settings.APP_BASE_URL}/#/verify/{encoded}"
        fname = generate_license_pdf(app.profile, app, verify_url)
        app.pdf_path = fname
        db.commit()
        filepath = GENERATED_PDFS_DIR / fname

    safe_fname = str(app.license_number).replace("/", "_")
    return FileResponse(str(filepath), media_type="application/pdf", filename=f"Licence_FECODAS_{safe_fname}.pdf")


@router.get("/verify/{license_number:path}")
def verify_license_public(license_number: str, db: Session = Depends(get_db)):
    """Public QR Code verification endpoint for BOTH athlete licenses (FCD/BR/KIN/...) and official matricules (FCD-MAT-0001)."""
    clean_num = urllib.parse.unquote(license_number).strip().upper()
    profile = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.disciplines), joinedload(MemberProfile.club), joinedload(MemberProfile.user))
        .filter(
            (MemberProfile.license_number == clean_num) | (MemberProfile.official_matricule == clean_num)
        )
        .first()
    )
    if not profile:
        return {"valid": False, "license_number": clean_num, "message": "Licence ou matricule introuvable dans le registre officiel FECODAS."}

    today = date.today()
    is_valid = (
        profile.license_status != "revoked"
        and (profile.license_status == "approved" or bool(profile.official_matricule))
        and (profile.license_valid_until is None or profile.license_valid_until >= today)
    )
    is_direction = profile.profile_category == "direction"
    role_val = profile.user.role if profile.user else "danseur"
    is_service_card = (role_val != "danseur") or (profile.profile_category != "danseur")
    no_expiry = role_val in ("president", "vice_president", "secretaire_general")
    clean_func = (profile.federation_function or profile.sub_category or role_val.replace("_", " ").title()).replace("(Compte Privilégié)", "").strip()

    return {
        "valid": is_valid,
        "document_kind": "service_card" if is_service_card else "athlete_license",
        "document_title": "CARTE DE SERVICE OFFICIELLE" if is_service_card else "LICENCE FÉDÉRALE ATHLÈTE",
        "country_header": "RÉPUBLIQUE DÉMOCRATIQUE DU CONGO",
        "ministry_header": "MINISTÈRE DES SPORTS ET LOISIRS",
        "is_direction_national": is_direction,
        "no_expiry": no_expiry,
        "license_number": (profile.official_matricule or profile.license_number) if is_service_card else (profile.license_number or profile.official_matricule),
        "official_matricule": profile.official_matricule if is_service_card else None,
        "validator_approved": bool(profile.user and (profile.user.validator_approved or profile.user.role in ("president", "vice_president"))),
        "status": "ACTIVE" if is_valid else ("INVALIDÉE / RÉVOQUÉE" if profile.license_status == "revoked" else "EXPIRÉE / INACTIVE"),
        "full_name": f"{profile.first_name} {profile.last_name}".strip(),
        "athlete_nickname": profile.athlete_nickname,
        "request_national_license": bool(profile.request_national_license),
        "request_international_license": bool(profile.request_international_license),
        "category": profile.profile_category,
        "sub_category": profile.sub_category,
        "function": clean_func,
        "league_name": None if is_direction else profile.league_name,
        "club": None if is_direction else (profile.club.name if profile.club else "FECODAS Direct"),
        "disciplines": [d.name for d in (profile.disciplines or [])],
        "level": profile.level,
        "wdsf_license_id": profile.wdsf_license_id,
        "nationality": profile.nationality,
        "valid_until": None if no_expiry else (profile.license_valid_until.isoformat() if profile.license_valid_until else None),
        "photo_url": f"/api/uploads/{profile.photo_path}" if profile.photo_path else None,
    }
