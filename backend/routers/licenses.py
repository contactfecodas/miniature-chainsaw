import base64
import io
import urllib.parse
from datetime import date, datetime, timezone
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
    Discipline,
    LicenseApplication,
    LicenseSequence,
    MemberProfile,
    User,
)
from backend.schemas import LicenseSubmitRequest, ValidationDecisionRequest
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


def _next_license_number(db: Session, year: int) -> str:
    seq = db.query(LicenseSequence).filter(LicenseSequence.year == year).first()
    if not seq:
        seq = LicenseSequence(year=year, last_number=0)
        db.add(seq)
        db.flush()
    seq.last_number += 1
    db.flush()
    return f"FEC-{year}-{seq.last_number:04d}"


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
        "member_club": p.club.name if (p and p.club) else "FECODAS Direct",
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
        "coach_reviewed_at": app.coach_reviewed_at.isoformat() if app.coach_reviewed_at else None,
        "coach_comment": app.coach_comment,
        "dt_validated_at": app.dt_validated_at.isoformat() if app.dt_validated_at else None,
        "dt_comment": app.dt_comment,
        "sg_validated_at": app.sg_validated_at.isoformat() if app.sg_validated_at else None,
        "sg_comment": app.sg_comment,
        "president_validated_at": app.president_validated_at.isoformat() if app.president_validated_at else None,
        "president_comment": app.president_comment,
        "rejection_reason": app.rejection_reason,
        "license_number": app.license_number,
        "pdf_url": f"/api/licenses/{app.id}/pdf" if app.license_number else None,
        "qr_verify_url": app.qr_verify_url,
        "submitted_at": app.submitted_at.isoformat() if app.submitted_at else None,
        "require_sg_step": get_setting(db, "require_sg_step", "false").lower() == "true",
    }
    if include_tokens:
        data["coach_direct_link"] = f"{settings.APP_BASE_URL}/#/direct-validate/{app.coach_action_token}" if app.coach_action_token else None
        data["dt_direct_link"] = f"{settings.APP_BASE_URL}/#/direct-validate/{app.dt_action_token}" if app.dt_action_token else None
        data["president_direct_link"] = f"{settings.APP_BASE_URL}/#/direct-validate/{app.president_action_token}" if app.president_action_token else None
    return data


def _notify_dt_for_step2(db: Session, app: LicenseApplication, profile: MemberProfile):
    dt_email = get_setting(db, "technical_director_email", settings.TECHNICAL_DIRECTOR_EMAIL)
    dt_phone = get_setting(db, "technical_director_phone", settings.TECHNICAL_DIRECTOR_PHONE)
    token = create_validation_token(app.id, "dt", dt_email)
    app.dt_action_token = token
    direct_url = f"{settings.APP_BASE_URL}/#/direct-validate/{token}"

    discs = ", ".join(d.name for d in (profile.disciplines or [])) or "Non spécifié"
    scope = _license_scope_label(app)
    nick = f" « {profile.athlete_nickname} »" if profile.athlete_nickname else ""
    subject = f"[FECODAS] Étape 2 (Directeur Technique) — Licence {scope} #{app.id}"
    body = (
        f"Monsieur le Directeur Technique,\n\n"
        f"La demande de licence #{app.id} ({scope}) a été validée à l'étape 1 par l'Entraîneur / Coach et passe maintenant à votre validation (Étape 2) :\n"
        f"- Athlète / Membre : {profile.first_name} {profile.last_name}{nick}\n"
        f"- Club : {profile.club.name if profile.club else 'FECODAS Direct'}\n"
        f"- Discipline(s) : {discs}\n"
        f"- Avis Entraîneur / Coach : {app.coach_comment or 'Validé'}\n\n"
        f"Cliquez sur le lien sécurisé pour valider l'étape 2 :\n{direct_url}"
    )
    send_email_notification(db, dt_email, subject, body, recipient_name="Directeur Technique FECODAS", action_url=direct_url, related_entity=f"license:{app.id}")
    send_whatsapp_notification(db, dt_phone, body, recipient_name="Directeur Technique FECODAS", subject=subject, action_url=direct_url, related_entity=f"license:{app.id}")


def _notify_president_for_final_validation(db: Session, app: LicenseApplication, profile: MemberProfile):
    pres_email = get_setting(db, "president_email", settings.PRESIDENT_EMAIL)
    pres_phone = get_setting(db, "president_phone", settings.PRESIDENT_PHONE)
    sg_email = get_setting(db, "sg_email", settings.SG_EMAIL)

    token = create_validation_token(app.id, "president", pres_email)
    app.president_action_token = token
    direct_url = f"{settings.APP_BASE_URL}/#/direct-validate/{token}"

    discs = ", ".join(d.name for d in (profile.disciplines or [])) or "—"
    club_name = profile.club.name if profile.club else "FECODAS Direct"
    scope = _license_scope_label(app)
    nick = f" « {profile.athlete_nickname} »" if profile.athlete_nickname else ""
    subject = f"[FECODAS] Étape 3 Finale (Président) — Licence {scope} {app.season_year} ({profile.first_name} {profile.last_name})"
    body = (
        f"Monsieur le Président,\n\n"
        f"La demande de licence #{app.id} ({scope}) a passé l'Étape 1 (Entraîneur) et l'Étape 2 (Directeur Technique) et attend votre validation finale (Étape 3) :\n"
        f"- Membre : {profile.first_name} {profile.last_name}{nick}\n"
        f"- Type de licence demandé : {scope}\n"
        f"- Réponse souhaitée par : {app.response_channel}\n"
        f"- Club : {club_name}\n"
        f"- Discipline(s) : {discs}\n"
        f"- 1. Avis Entraîneur : {app.coach_comment or 'Validé'}\n"
        f"- 2. Avis Directeur Technique : {app.dt_comment or 'Validé'}\n\n"
        f"Cliquez sur le lien sécurisé pour valider définitivement et émettre la licence PDF + QR Code :\n"
        f"{direct_url}"
    )
    send_email_notification(
        db, pres_email, subject, body, recipient_name="Président FECODAS", action_url=direct_url, related_entity=f"license:{app.id}"
    )
    send_whatsapp_notification(
        db, pres_phone, body, recipient_name="Président FECODAS", subject=subject, action_url=direct_url, related_entity=f"license:{app.id}"
    )
    if sg_email:
        send_email_notification(
            db,
            sg_email,
            f"[FECODAS — Copie SG] Dossier #{app.id} transmis au Président (Étape 3)",
            f"Le dossier de {profile.first_name} {profile.last_name} a passé les validations Entraîneur et Directeur Technique et attend la signature finale du Président.",
            recipient_name="Secrétaire Général FECODAS",
            related_entity=f"license:{app.id}",
        )


def _finalize_president_approval(db: Session, app: LicenseApplication, actor_id: Optional[int], actor_name: str, actor_role: str, comment: Optional[str], ip: Optional[str] = None):
    profile = app.profile
    now = datetime.now(timezone.utc)
    reg_date = app.submitted_at.date() if app.submitted_at else now.date()

    # Athletes get FCD/<DISC2>/<VILLE3>/<YYYYMMDD>-<NNNN>; Officials also get incremental FCD-MAT-XXXX
    if profile.profile_category == "danseur":
        lic_num = next_athlete_license_number(db, profile, reg_date=reg_date)
    else:
        lic_num = ensure_official_matricule(db, profile) or next_athlete_license_number(db, profile, reg_date=reg_date)

    encoded_num = urllib.parse.quote(lic_num, safe="")
    verify_url = f"{settings.APP_BASE_URL}/#/verify/{encoded_num}"

    app.status = "approved"
    app.president_validated_by = actor_id
    app.president_validated_at = now
    app.president_comment = comment or "Validation finale approuvée par la Présidence."
    app.license_number = lic_num
    app.qr_verify_url = verify_url
    app.president_action_token = None

    profile.license_number = lic_num
    profile.license_status = "approved"
    profile.license_valid_until = date(app.season_year, 12, 31)

    pdf_filename = generate_license_pdf(profile, app, verify_url)
    app.pdf_path = pdf_filename

    db.add(AuditLog(
        actor_user_id=actor_id,
        actor_name=actor_name,
        actor_role=actor_role,
        action="LICENSE_APPROVED_PRESIDENT",
        target_type="license_application",
        target_id=str(app.id),
        details=f"Étape 3 Finale (Président) validée. Licence générée : {lic_num}. Commentaire : {app.president_comment}",
        ip_address=ip,
    ))

    scope = _license_scope_label(app)
    subject = f"[FECODAS] Félicitations ! Votre licence {scope} {lic_num} est validée"
    body = (
        f"Bonjour {profile.first_name} {profile.last_name}"
        f"{' « ' + profile.athlete_nickname + ' »' if profile.athlete_nickname else ''},\n\n"
        f"Votre demande de licence {scope} {app.season_year} a franchi les 3 étapes de validation (1. Entraîneur/Coach → 2. Directeur Technique → 3. Président).\n"
        f"- Numéro officiel de licence : {lic_num}\n"
        f"- Portée : {scope}\n"
        f"- Validité : jusqu'au 31/12/{app.season_year}\n"
        f"- Vérification QR Code : {verify_url}\n\n"
        f"Connectez-vous sur le portail FECODAS pour télécharger votre carte de licence PDF officielle avec QR Code."
    )
    notify_member(
        db,
        profile,
        subject,
        body,
        channel_override=app.response_channel or None,
        action_url=verify_url,
        related_entity=f"license:{app.id}",
    )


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
            LicenseApplication.status.in_(["pending_coach", "pending_dt", "pending_sg", "pending_president", "approved"]),
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail=f"Une demande ou licence existe déjà pour la saison {season} (statut : {existing.status}).")

    # Step 1 starts at Coach / Entraîneur!
    app = LicenseApplication(
        profile_id=profile.id,
        season_year=season,
        request_national_license=payload.request_national_license,
        request_international_license=payload.request_international_license,
        response_channel=payload.response_channel,
        status="pending_coach",
        applicant_note=payload.applicant_note,
    )
    profile.request_national_license = payload.request_national_license
    profile.request_international_license = payload.request_international_license
    profile.notification_channel = payload.response_channel
    profile.license_status = "pending_coach"
    db.add(app)
    db.flush()

    discs = ", ".join(d.name for d in (profile.disciplines or [])) or "Non spécifié"
    scope = _license_scope_label(app)
    nick = f" « {profile.athlete_nickname} »" if profile.athlete_nickname else ""
    club_name = profile.club.name if profile.club else "FECODAS Direct"

    # 1. Instant acknowledgment to the athlete (Email and/or WhatsApp)
    ack_msg = (
        f"Bonjour {profile.first_name}{nick}, votre demande de licence {scope} {season} (Dossier #{app.id}) "
        f"a bien été prise en compte instantanément ! Elle suit maintenant le circuit en 3 étapes : "
        f"1) Entraîneur / Coach → 2) Directeur Technique → 3) Président. Vous serez averti(e) à chaque étape."
    )
    ack_logs = notify_member(
        db,
        profile,
        f"[FECODAS] Demande de licence #{app.id} prise en compte ({scope})",
        ack_msg,
        channel_override=app.response_channel,
        related_entity=f"license:{app.id}",
    )

    # 2. Immediate alert to ALL chain officials (Entraîneur/Coach, Directeur Technique, SG, Président) via Email + WhatsApp!
    coach_email = get_setting(db, "coach_email", "entraineur@fecodas.cd")
    coach_phone = get_setting(db, "coach_phone", "+243810000005")
    coach_token = create_validation_token(app.id, "coach", coach_email)
    app.coach_action_token = coach_token
    coach_direct_url = f"{settings.APP_BASE_URL}/#/direct-validate/{coach_token}"

    notified_officials: List[str] = []

    coach_subject = f"[FECODAS] Nouvelle demande de licence #{app.id} — Étape 1 (Entraîneur / Coach)"
    coach_body = (
        f"Un athlète vient de soumettre une demande de licence {season} ({scope}) :\n"
        f"- Athlète : {profile.first_name} {profile.last_name}{nick} ({profile.profile_category})\n"
        f"- Club : {club_name}\n"
        f"- Discipline(s) : {discs}\n"
        f"- Niveau : {profile.level or '—'}\n\n"
        f"Étape 1 requise — Validez en tant qu'Entraîneur / Coach via ce lien sécurisé :\n{coach_direct_url}"
    )
    send_email_notification(db, coach_email, coach_subject, coach_body, recipient_name="Entraîneur / Coach FECODAS", action_url=coach_direct_url, related_entity=f"license:{app.id}")
    send_whatsapp_notification(db, coach_phone, coach_body, recipient_name="Entraîneur / Coach FECODAS", subject=coach_subject, action_url=coach_direct_url, related_entity=f"license:{app.id}")
    notified_officials.append("Entraîneur / Coach (Étape 1)")

    # Also notify club-specific coach if different from default coach_email
    if profile.club_id:
        club_coaches = db.query(User).filter(
            User.role.in_(["entraineur", "coach_national", "coach_adjoint"]),
            User.managed_club_id == profile.club_id,
            User.is_active == True,
        ).all()
        for cc in club_coaches:
            if cc.email and cc.email != coach_email:
                send_email_notification(db, cc.email, coach_subject, coach_body, recipient_name=_actor_label(cc), action_url=coach_direct_url, related_entity=f"license:{app.id}")
            if cc.phone and cc.phone != coach_phone:
                send_whatsapp_notification(db, cc.phone, coach_body, recipient_name=_actor_label(cc), subject=coach_subject, action_url=coach_direct_url, related_entity=f"license:{app.id}")

    # Alert Directeur Technique, Secrétaire Général, and Président immediately!
    dt_email = get_setting(db, "technical_director_email", settings.TECHNICAL_DIRECTOR_EMAIL)
    dt_phone = get_setting(db, "technical_director_phone", settings.TECHNICAL_DIRECTOR_PHONE)
    sg_email = get_setting(db, "sg_email", settings.SG_EMAIL)
    sg_phone = get_setting(db, "sg_phone", settings.SG_PHONE)
    pres_email = get_setting(db, "president_email", settings.PRESIDENT_EMAIL)
    pres_phone = get_setting(db, "president_phone", settings.PRESIDENT_PHONE)

    alert_subject = f"[FECODAS] Alerte nouvelle demande de licence #{app.id} — {profile.first_name} {profile.last_name}"
    alert_body = (
        f"Information Fédérale : un athlète vient de demander une licence {scope} {season} (Dossier #{app.id}).\n"
        f"- Athlète : {profile.first_name} {profile.last_name}{nick}\n"
        f"- Club : {club_name} • Discipline(s) : {discs}\n"
        f"- Statut actuel : Étape 1 en attente de validation par l'Entraîneur / Coach, puis Directeur Technique, puis Président."
    )
    for role_label, mail, phone in [
        ("Directeur Technique", dt_email, dt_phone),
        ("Secrétaire Général", sg_email, sg_phone),
        ("Président", pres_email, pres_phone),
    ]:
        send_email_notification(db, mail, alert_subject, alert_body, recipient_name=f"{role_label} FECODAS", related_entity=f"license:{app.id}")
        send_whatsapp_notification(db, phone, alert_body, recipient_name=f"{role_label} FECODAS", subject=alert_subject, related_entity=f"license:{app.id}")
        notified_officials.append(role_label)

    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=_actor_label(user),
        actor_role=user.role,
        action="LICENSE_SUBMITTED",
        target_type="license_application",
        target_id=str(app.id),
        details=f"Demande {scope} {season} soumise. Accusé instantané envoyé à l'athlète + alerte envoyée à Entraîneur, DT, SG et Président.",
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

    if user.role == "danseur":
        query = query.join(MemberProfile).filter(MemberProfile.user_id == user.id)
    elif user.role in ("entraineur", "coach_national", "coach_adjoint", "directeur_technique", "directeur_technique_adjoint"):
        # Coaches and Technical Directors see ALL athlete license applications (+ their own)
        query = query.join(MemberProfile).filter(
            (MemberProfile.profile_category == "danseur") | (MemberProfile.user_id == user.id)
        )
    elif user.role in ("secretaire_general", "secretaire_general_adjoint"):
        # SG sees all applications EXCEPT President/Vice-President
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
        "entraineur", "coach_national", "coach_adjoint",
    )
    return [serialize_application(a, db, include_tokens=show_tokens) for a in apps]


def _execute_coach_step(db: Session, app: LicenseApplication, decision: str, comment: Optional[str], actor_id: Optional[int], actor_name: str, actor_role: str, ip: Optional[str] = None):
    now = datetime.now(timezone.utc)
    profile = app.profile
    if decision == "reject":
        app.status = "rejected"
        app.rejected_by = actor_id
        app.rejected_at = now
        app.rejection_reason = comment or "Refusé à l'étape 1 par l'Entraîneur / Coach."
        app.coach_action_token = None
        profile.license_status = "rejected"
        notify_member(
            db, profile,
            f"[FECODAS] Demande de licence #{app.id} — Action requise (Étape 1)",
            f"Bonjour {profile.first_name}, votre demande de licence n'a pas été validée par l'Entraîneur / Coach. Motif : {app.rejection_reason}",
            channel_override=app.response_channel,
            related_entity=f"license:{app.id}",
        )
        db.add(AuditLog(
            actor_user_id=actor_id, actor_name=actor_name, actor_role=actor_role,
            action="LICENSE_REJECTED_COACH", target_type="license_application", target_id=str(app.id),
            details=app.rejection_reason, ip_address=ip,
        ))
        return

    app.coach_reviewed_by = actor_id
    app.coach_reviewed_at = now
    app.coach_comment = comment or "Étape 1 validée par l'Entraîneur / Coach."
    app.coach_action_token = None
    app.status = "pending_dt"
    profile.license_status = "pending_dt"

    _notify_dt_for_step2(db, app, profile)

    notify_member(
        db, profile,
        f"[FECODAS] Étape 1/3 validée — Licence #{app.id}",
        f"Bonjour {profile.first_name}, votre Entraîneur / Coach a validé l'étape 1 de votre demande de licence. Le dossier passe maintenant à l'étape 2 (Directeur Technique).",
        channel_override=app.response_channel,
        related_entity=f"license:{app.id}",
    )
    db.add(AuditLog(
        actor_user_id=actor_id, actor_name=actor_name, actor_role=actor_role,
        action="LICENSE_VALIDATED_COACH", target_type="license_application", target_id=str(app.id),
        details=f"Étape 1 (Entraîneur / Coach) validée → statut pending_dt. Commentaire : {app.coach_comment}",
        ip_address=ip,
    ))


@router.post("/{app_id}/validate-coach")
@router.post("/{app_id}/coach-review")
def validate_by_coach(
    app_id: int,
    payload: ValidationDecisionRequest,
    request: Request,
    user: User = Depends(require_roles("entraineur", "coach_national", "coach_adjoint", "directeur_technique", "directeur_technique_adjoint", "president", write_required=True, validator_required=True)),
    db: Session = Depends(get_db),
):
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
        raise HTTPException(status_code=404, detail="Demande de licence introuvable.")
    if app.status != "pending_coach":
        raise HTTPException(status_code=400, detail=f"Cette demande n'est pas en attente de validation Entraîneur/Coach (statut actuel : {app.status}).")

    _execute_coach_step(
        db, app, payload.decision, payload.comment,
        user.id, _actor_label(user), user.role,
        ip=request.client.host if request.client else None,
    )
    db.commit()
    return serialize_application(app, db, include_tokens=True)


@router.post("/{app_id}/validate-dt")
def validate_by_dt(
    app_id: int,
    payload: ValidationDecisionRequest,
    request: Request,
    user: User = Depends(require_roles("directeur_technique", "directeur_technique_adjoint", "president", write_required=True, validator_required=True)),
    db: Session = Depends(get_db),
):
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
    if app.status != "pending_dt":
        raise HTTPException(status_code=400, detail=f"La validation Directeur Technique (Étape 2) requiert d'abord la validation de l'Entraîneur/Coach (statut actuel : {app.status}).")

    now = datetime.now(timezone.utc)
    profile = app.profile

    if payload.decision == "reject":
        app.status = "rejected"
        app.rejected_by = user.id
        app.rejected_at = now
        app.rejection_reason = payload.comment or "Refusé par le Directeur Technique (Étape 2)."
        app.dt_action_token = None
        profile.license_status = "rejected"
        db.add(AuditLog(
            actor_user_id=user.id,
            actor_name=_actor_label(user),
            actor_role=user.role,
            action="LICENSE_REJECTED_DT",
            target_type="license_application",
            target_id=str(app.id),
            details=app.rejection_reason,
            ip_address=request.client.host if request.client else None,
        ))
        notify_member(
            db, profile,
            f"[FECODAS] Demande de licence #{app.id} — Action requise (Étape 2)",
            f"Bonjour {profile.first_name}, votre demande de licence n'a pas été validée par le Directeur Technique. Motif : {app.rejection_reason}",
            channel_override=app.response_channel,
            related_entity=f"license:{app.id}",
        )
        db.commit()
        return serialize_application(app, db)

    app.dt_validated_by = user.id
    app.dt_validated_at = now
    app.dt_comment = payload.comment or "Niveau sportif et discipline validés (Étape 2)."
    app.dt_action_token = None

    require_sg = get_setting(db, "require_sg_step", "false").lower() == "true"
    if require_sg:
        app.status = "pending_sg"
        profile.license_status = "pending_sg"
        sg_email = get_setting(db, "sg_email", settings.SG_EMAIL)
        sg_phone = get_setting(db, "sg_phone", settings.SG_PHONE)
        msg = f"Le dossier de licence #{app.id} ({profile.first_name} {profile.last_name}) a été validé par l'Entraîneur et le Directeur Technique et attend votre contrôle administratif (SG)."
        send_email_notification(db, sg_email, f"[FECODAS] Contrôle administratif SG requis (#{app.id})", msg, recipient_name="Secrétaire Général", related_entity=f"license:{app.id}")
        send_whatsapp_notification(db, sg_phone, msg, recipient_name="Secrétaire Général", subject=f"Contrôle SG #{app.id}", related_entity=f"license:{app.id}")
    else:
        app.status = "pending_president"
        profile.license_status = "pending_president"
        _notify_president_for_final_validation(db, app, profile)

    notify_member(
        db, profile,
        f"[FECODAS] Étape 2/3 validée — Licence #{app.id}",
        f"Bonjour {profile.first_name}, le Directeur Technique a validé l'étape 2 de votre dossier. Votre demande passe maintenant à l'étape finale ({'Secrétaire Général puis Président' if require_sg else 'Validation finale du Président'}).",
        channel_override=app.response_channel,
        related_entity=f"license:{app.id}",
    )

    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=_actor_label(user),
        actor_role=user.role,
        action="LICENSE_VALIDATED_DT",
        target_type="license_application",
        target_id=str(app.id),
        details=f"Étape 2 (Directeur Technique) validée → statut {app.status}. Commentaire : {app.dt_comment}",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return serialize_application(app, db, include_tokens=True)


@router.post("/{app_id}/validate-sg")
def validate_by_sg(
    app_id: int,
    payload: ValidationDecisionRequest,
    request: Request,
    user: User = Depends(require_roles("secretaire_general", "secretaire_general_adjoint", "president", write_required=True, validator_required=True)),
    db: Session = Depends(get_db),
):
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
    if app.status not in ("pending_sg", "pending_president"):
        raise HTTPException(status_code=400, detail=f"Contrôle administratif non applicable à ce statut ({app.status}).")

    now = datetime.now(timezone.utc)
    profile = app.profile
    if payload.decision == "reject":
        app.status = "rejected"
        app.rejected_by = user.id
        app.rejected_at = now
        app.rejection_reason = payload.comment or "Dossier administratif non conforme (Secrétaire Général)."
        profile.license_status = "rejected"
        notify_member(
            db, profile,
            f"[FECODAS] Dossier administratif #{app.id} à corriger",
            f"Bonjour {profile.first_name}, le Secrétariat Général demande une correction : {app.rejection_reason}",
            channel_override=app.response_channel,
            related_entity=f"license:{app.id}",
        )
        db.add(AuditLog(
            actor_user_id=user.id,
            actor_name=_actor_label(user),
            actor_role=user.role,
            action="LICENSE_REJECTED_SG",
            target_type="license_application",
            target_id=str(app.id),
            details=app.rejection_reason,
            ip_address=request.client.host if request.client else None,
        ))
        db.commit()
        return serialize_application(app, db)

    app.sg_validated_by = user.id
    app.sg_validated_at = now
    app.sg_comment = payload.comment or "Conformité administrative (pièce d'identité, photo, coordonnées) vérifiée."
    if app.status == "pending_sg":
        app.status = "pending_president"
        profile.license_status = "pending_president"
        _notify_president_for_final_validation(db, app, profile)

    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=_actor_label(user),
        actor_role=user.role,
        action="LICENSE_VALIDATED_SG",
        target_type="license_application",
        target_id=str(app.id),
        details=app.sg_comment,
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return serialize_application(app, db, include_tokens=True)


@router.post("/{app_id}/validate-president")
def validate_by_president(
    app_id: int,
    payload: ValidationDecisionRequest,
    request: Request,
    user: User = Depends(require_roles("president", "vice_president", write_required=True)),
    db: Session = Depends(get_db),
):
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
    if app.status != "pending_president":
        raise HTTPException(
            status_code=400,
            detail=f"La validation finale Président (Étape 3) requiert d'abord les étapes Entraîneur et Directeur Technique (statut actuel : {app.status}).",
        )

    ip = request.client.host if request.client else None
    if payload.decision == "reject":
        app.status = "rejected"
        app.rejected_by = user.id
        app.rejected_at = datetime.now(timezone.utc)
        app.rejection_reason = payload.comment or "Refusé lors de la validation finale par la Présidence."
        app.profile.license_status = "rejected"
        notify_member(
            db, app.profile,
            f"[FECODAS] Décision sur votre demande de licence #{app.id}",
            f"Bonjour {app.profile.first_name}, votre demande de licence n'a pas été approuvée par la Présidence. Motif : {app.rejection_reason}",
            channel_override=app.response_channel,
            related_entity=f"license:{app.id}",
        )
        db.add(AuditLog(
            actor_user_id=user.id,
            actor_name=_actor_label(user),
            actor_role=user.role,
            action="LICENSE_REJECTED_PRESIDENT",
            target_type="license_application",
            target_id=str(app.id),
            details=app.rejection_reason,
            ip_address=ip,
        ))
        db.commit()
        return serialize_application(app, db)

    _finalize_president_approval(db, app, user.id, _actor_label(user), user.role, payload.comment, ip=ip)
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

    if stage == "coach":
        if app.status != "pending_coach":
            raise HTTPException(status_code=400, detail="Ce dossier a déjà été traité à l'étape Entraîneur / Coach.")
        _execute_coach_step(
            db, app, payload.decision,
            payload.comment or "Validé par l'Entraîneur / Coach via lien sécurisé.",
            None, f"Entraîneur / Coach ({data['email']})", "entraineur", ip=ip,
        )
        db.commit()
        return serialize_application(app, db)

    if stage == "dt":
        if app.status != "pending_dt":
            raise HTTPException(status_code=400, detail="Ce dossier a déjà été traité à l'étape Directeur Technique.")
        if payload.decision == "reject":
            app.status = "rejected"
            app.rejected_at = datetime.now(timezone.utc)
            app.rejection_reason = payload.comment or "Refusé via lien email Directeur Technique."
            app.profile.license_status = "rejected"
            app.dt_action_token = None
            notify_member(db, app.profile, f"[FECODAS] Demande #{app.id} refusée", app.rejection_reason, channel_override=app.response_channel, related_entity=f"license:{app.id}")
        else:
            app.dt_validated_at = datetime.now(timezone.utc)
            app.dt_comment = payload.comment or "Validé par le Directeur Technique via lien sécurisé."
            app.dt_action_token = None
            require_sg = get_setting(db, "require_sg_step", "false").lower() == "true"
            app.status = "pending_sg" if require_sg else "pending_president"
            app.profile.license_status = app.status
            if not require_sg:
                _notify_president_for_final_validation(db, app, app.profile)
            db.add(AuditLog(
                actor_name=f"Directeur Technique ({data['email']})",
                actor_role="directeur_technique",
                action="LICENSE_VALIDATED_DT_EMAIL_LINK",
                target_type="license_application",
                target_id=str(app.id),
                details=app.dt_comment,
                ip_address=ip,
            ))
        db.commit()
        return serialize_application(app, db)

    if stage == "president":
        if app.status != "pending_president":
            raise HTTPException(status_code=400, detail="Ce dossier n'est plus en attente de validation finale Président.")
        if payload.decision == "reject":
            app.status = "rejected"
            app.rejected_at = datetime.now(timezone.utc)
            app.rejection_reason = payload.comment or "Refusé via lien sécurisé Président."
            app.profile.license_status = "rejected"
            app.president_action_token = None
            notify_member(db, app.profile, f"[FECODAS] Décision licence #{app.id}", app.rejection_reason, channel_override=app.response_channel, related_entity=f"license:{app.id}")
        else:
            _finalize_president_approval(
                db, app, None, f"Président FECODAS ({data['email']})", "president",
                payload.comment or "Validé par le Président via lien sécurisé email.", ip=ip,
            )
        db.commit()
        return serialize_application(app, db)

    raise HTTPException(status_code=400, detail="Étape de validation inconnue.")


@router.get("/my-card")
def get_my_mobile_card(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Returns a complete offline-cacheable mobile digital card (License + Official Member Card + inline QR PNG)."""
    profile = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.disciplines), joinedload(MemberProfile.club), joinedload(MemberProfile.user))
        .filter(MemberProfile.user_id == user.id)
        .first()
    )
    if not profile:
        raise HTTPException(status_code=404, detail="Profil introuvable.")

    card_code = profile.license_number or profile.official_matricule or f"FCD-MEM-{profile.id:04d}"
    encoded = urllib.parse.quote(card_code, safe="")
    verify_url = f"{settings.APP_BASE_URL}/#/verify/{encoded}"

    qr = qrcode.QRCode(version=2, box_size=8, border=2)
    qr.add_data(verify_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0A2463", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qr_data_uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    return {
        "card_type": "official_member" if profile.profile_category != "danseur" else "athlete_license",
        "card_code": card_code,
        "license_number": profile.license_number,
        "official_matricule": profile.official_matricule,
        "license_status": profile.license_status,
        "validator_approved": bool(user.validator_approved or user.role in ("president", "vice_president")),
        "full_name": f"{profile.first_name} {profile.last_name}".strip(),
        "athlete_nickname": profile.athlete_nickname,
        "category": profile.profile_category,
        "sub_category": profile.sub_category,
        "role": user.role,
        "function": profile.federation_function,
        "club": profile.club.name if profile.club else "FECODAS Direct",
        "city": profile.residence_city or (profile.club.city if profile.club else "RDC"),
        "nationality": profile.nationality,
        "disciplines": [d.name for d in (profile.disciplines or [])],
        "level": profile.level,
        "wdsf_license_id": profile.wdsf_license_id,
        "request_national_license": bool(profile.request_national_license),
        "request_international_license": bool(profile.request_international_license),
        "valid_until": profile.license_valid_until.isoformat() if profile.license_valid_until else f"{datetime.now().year}-12-31",
        "photo_url": f"/api/uploads/{profile.photo_path}" if profile.photo_path else None,
        "verify_url": verify_url,
        "qr_data_uri": qr_data_uri,
        "pdf_url": "/api/licenses/my-card/pdf",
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

    approved_app = (
        db.query(LicenseApplication)
        .filter(LicenseApplication.profile_id == profile.id, LicenseApplication.status == "approved")
        .order_by(LicenseApplication.president_validated_at.desc())
        .first()
    )
    if approved_app and approved_app.license_number:
        encoded = urllib.parse.quote(approved_app.license_number, safe="")
        verify_url = approved_app.qr_verify_url or f"{settings.APP_BASE_URL}/#/verify/{encoded}"
        fname = generate_license_pdf(profile, approved_app, verify_url)
        approved_app.pdf_path = fname
        db.commit()
        filepath = GENERATED_PDFS_DIR / fname
        safe_name = approved_app.license_number.replace("/", "_")
        return FileResponse(str(filepath), media_type="application/pdf", filename=f"Licence_FECODAS_{safe_name}.pdf")

    card_code = profile.official_matricule or profile.license_number or f"FCD-MEM-{profile.id:04d}"
    encoded = urllib.parse.quote(card_code, safe="")
    verify_url = f"{settings.APP_BASE_URL}/#/verify/{encoded}"
    fname = generate_member_card_pdf(profile, verify_url, card_code)
    filepath = GENERATED_PDFS_DIR / fname
    safe_name = card_code.replace("/", "_")
    return FileResponse(str(filepath), media_type="application/pdf", filename=f"Carte_Membre_FECODAS_{safe_name}.pdf")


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
        raise HTTPException(status_code=404, detail="Licence officielle non encore émise.")

    if user.role == "danseur" and app.profile.user_id != user.id:
        raise HTTPException(status_code=403, detail="Vous ne pouvez télécharger que votre propre licence.")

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
        (profile.license_status == "approved" or bool(profile.official_matricule))
        and (profile.license_valid_until is None or profile.license_valid_until >= today)
    )
    return {
        "valid": is_valid,
        "license_number": profile.license_number or profile.official_matricule,
        "official_matricule": profile.official_matricule,
        "validator_approved": bool(profile.user and (profile.user.validator_approved or profile.user.role in ("president", "vice_president"))),
        "status": "ACTIVE" if is_valid else "EXPIRÉE / INACTIVE",
        "full_name": f"{profile.first_name} {profile.last_name}".strip(),
        "athlete_nickname": profile.athlete_nickname,
        "request_national_license": bool(profile.request_national_license),
        "request_international_license": bool(profile.request_international_license),
        "category": profile.profile_category,
        "sub_category": profile.sub_category,
        "function": profile.federation_function,
        "club": profile.club.name if profile.club else "FECODAS Direct",
        "disciplines": [d.name for d in (profile.disciplines or [])],
        "level": profile.level,
        "wdsf_license_id": profile.wdsf_license_id,
        "nationality": profile.nationality,
        "valid_until": profile.license_valid_until.isoformat() if profile.license_valid_until else None,
        "photo_url": f"/api/uploads/{profile.photo_path}" if profile.photo_path else None,
    }
