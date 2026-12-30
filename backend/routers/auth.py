import secrets
from datetime import datetime, timedelta, timezone
from typing import Dict

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_db
from backend.models import AuditLog, MemberProfile, User
from backend.schemas import (
    ForgotPasswordRequest,
    GoogleAuthRequest,
    LoginRequest,
    PasswordChangeRequest,
    PasswordResetConfirm,
    PasswordSetupConfirm,
    PasswordSetupRequest,
    PhoneOtpRequest,
    PhoneOtpVerify,
    RegisterRequest,
)
from backend.security import (
    create_access_token,
    create_password_reset_token,
    decode_password_reset_token,
    get_current_user,
    hash_password,
    normalize_email,
    normalize_phone,
    verify_password,
)
from backend.seed import get_setting
from backend.services.notifications import (
    notify_member,
    send_email_notification,
    send_whatsapp_notification,
)

router = APIRouter(prefix="/api/auth", tags=["Authentification"])

# In-memory OTP store for phone passwordless login {normalized_phone: (code, expires_at)}
_PHONE_OTPS: Dict[str, tuple] = {}


def _get_google_client_id(db: Session) -> str:
    val = get_setting(db, "google_client_id", "").strip()
    return val or (settings.GOOGLE_CLIENT_ID or "").strip()


def serialize_user_session(user: User, db: Session) -> dict:
    p = user.profile
    is_write = user.access_mode != "read_only"
    is_admin = bool(getattr(user, "is_admin", False))
    is_sys_admin = user.role == "admin_systeme"
    is_top_lead = is_admin or user.role in ("president", "vice_president", "admin_systeme")
    is_file_writer = is_write and (is_admin or user.role in ("president", "vice_president", "secretaire_general", "admin_systeme"))
    can_val_licenses = is_write and (is_top_lead or bool(user.can_validate_licenses))
    can_val_cards = is_write and (
        is_top_lead
        or bool(user.can_validate_member_cards)
        or user.role in ("secretaire_general", "secretaire_general_adjoint", "directeur_technique", "president_ligue")
    )
    is_validator_ok = is_top_lead or bool(user.validator_approved) or can_val_licenses or can_val_cards

    permissions = {
        "is_admin": is_admin,
        "can_write": is_write,
        "is_sys_admin": is_sys_admin,
        "can_edit_members_file": is_file_writer,
        "members_file_read_only": not is_file_writer,
        "can_manage_rights": is_write and is_top_lead,
        "can_validate_licenses": can_val_licenses,
        "can_validate_member_cards": can_val_cards,
        "can_validate_presidency_cards": is_write and is_sys_admin,
        "can_invalidate_licenses": can_val_licenses,
        "validator_approved": is_validator_ok,
        "can_view_members": is_admin or can_val_licenses or can_val_cards or user.role in (
            "entraineur", "coach_national", "coach_adjoint",
            "directeur_technique", "directeur_technique_adjoint",
            "secretaire_general", "secretaire_general_adjoint",
            "president_ligue", "secretaire_ligue", "dt_ligue",
            "tresorier", "president", "vice_president", "admin_systeme",
            "observateur", "staff_medical", "interprete", "juge", "staff_technique",
        ),
        "can_view_registry": is_admin or can_val_licenses or can_val_cards or user.role in (
            "president", "vice_president", "admin_systeme",
            "secretaire_general", "secretaire_general_adjoint",
            "directeur_technique", "directeur_technique_adjoint",
            "president_ligue", "dt_ligue",
            "coach_national", "entraineur", "coach_adjoint",
        ),
        "can_validate_step1": can_val_licenses,
        "can_validate_step2": is_write and is_validator_ok and (is_admin or user.role in ("president", "vice_president", "secretaire_general", "directeur_technique")),
        "can_confirm_payment": is_write and (is_admin or user.role in ("president", "vice_president")),
        "can_validate_coach": can_val_licenses,
        "can_validate_dt": can_val_licenses,
        "can_validate_sg": is_write and is_validator_ok and (is_admin or user.role in ("secretaire_general", "president", "vice_president")),
        "can_validate_president": is_write and (is_admin or user.role in ("president", "vice_president", "secretaire_general")) and is_validator_ok,
        "can_coach_review": can_val_licenses,
        "can_manage_events": is_write and (is_admin or user.role in ("secretaire_general", "secretaire_general_adjoint", "directeur_technique", "directeur_technique_adjoint", "president", "vice_president")),
        "can_validate_competitions": is_write and is_validator_ok and (is_admin or user.role in ("president", "vice_president", "secretaire_general", "directeur_technique")),
        # Paiements & Trésorerie : Admin, Président, Vice-Président et Secrétaire Général (SG)
        "can_manage_finance": is_write and (is_admin or user.role in ("president", "vice_president")),
        "can_view_finance": is_admin or user.role in ("president", "vice_president", "secretaire_general"),
        "can_send_messages": is_write and (is_admin or user.role in ("secretaire_general", "secretaire_general_adjoint", "directeur_technique", "directeur_technique_adjoint", "president", "vice_president", "entraineur", "coach_national")),
        "can_admin": is_write and is_admin,
        "can_view_audit": is_admin or user.role in ("president", "vice_president", "secretaire_general", "secretaire_general_adjoint", "observateur"),
    }
    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "phone": user.phone,
            "role": user.role,
            "is_admin": is_admin,
            "requested_role": user.requested_role,
            "account_status": user.account_status,
            "must_change_password": bool(user.must_change_password),
            "access_mode": user.access_mode,
            "validator_approved": is_validator_ok,
            "can_validate_licenses": can_val_licenses,
            "can_validate_member_cards": can_val_cards,
            "preferred_language": user.preferred_language,
            "is_active": user.is_active,
            "google_linked": bool(user.google_sub),
            "managed_club_id": user.managed_club_id,
            "managed_discipline_id": user.managed_discipline_id,
        },
        "profile": {
            "id": p.id,
            "profile_category": p.profile_category,
            "sub_category": p.sub_category,
            "first_name": p.first_name,
            "last_name": p.last_name,
            "athlete_nickname": p.athlete_nickname,
            "photo_url": f"/api/uploads/{p.photo_path}" if p.photo_path else None,
            "license_number": p.license_number,
            "official_matricule": p.official_matricule,
            "license_status": p.license_status,
            "card_validation_status": p.card_validation_status,
            "license_valid_until": p.license_valid_until.isoformat() if p.license_valid_until else None,
            "request_national_license": p.request_national_license,
            "request_international_license": p.request_international_license,
            "notification_channel": p.notification_channel,
            "club_id": p.club_id,
            "club_name": p.club.name if p.club else None,
            "league_name": p.league_name,
            "federation_function": p.federation_function,
            "disciplines": [{"id": d.id, "code": d.code, "name": d.name} for d in (p.disciplines or [])],
        } if p else None,
        "permissions": permissions,
        "federation": {
            "require_sg_step": get_setting(db, "require_sg_step", "false").lower() == "true",
            "license_fee_usd": float(get_setting(db, "license_fee_usd", "35")),
            "annual_membership_fee_usd": float(get_setting(db, "annual_membership_fee_usd", "50")),
            "google_oauth_configured": bool(_get_google_client_id(db)),
            "google_client_id": _get_google_client_id(db) or None,
            "federation_email": get_setting(db, "federation_email", settings.FEDERATION_EMAIL),
            "wdsf_info_url": get_setting(db, "wdsf_info_url", "https://www.worlddancesport.org/"),
            "wdsf_calendar_url": get_setting(db, "wdsf_calendar_url", "https://www.worlddancesport.org/Calendar/Competition"),
        },
    }


@router.get("/config")
def get_public_auth_config(db: Session = Depends(get_db)):
    gcid = _get_google_client_id(db)
    return {
        "app_name": settings.APP_NAME,
        "federation_email": get_setting(db, "federation_email", settings.FEDERATION_EMAIL),
        "google_oauth_configured": bool(gcid),
        "google_client_id": gcid or None,
        "require_sg_step": get_setting(db, "require_sg_step", "false").lower() == "true",
        "license_fee_usd": float(get_setting(db, "license_fee_usd", "35")),
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    email = normalize_email(payload.email)
    phone = normalize_phone(payload.phone)
    if not email and not phone:
        raise HTTPException(
            status_code=400,
            detail="Au moins une adresse email ou un numéro de téléphone est obligatoire.",
        )

    if email and db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Cette adresse email est déjà enregistrée.")
    if phone and db.query(User).filter(User.phone == phone).first():
        raise HTTPException(status_code=409, detail="Ce numéro de téléphone est déjà enregistré.")

    valid_categories = ("danseur", "staff_technique", "staff_medical", "direction")
    category = payload.profile_category if payload.profile_category in valid_categories else "danseur"
    is_official_request = (category != "danseur") or bool(payload.requested_role and payload.requested_role != "danseur")

    allowed_requested = (
        "secretaire_general", "secretaire_general_adjoint",
        "directeur_technique", "directeur_technique_adjoint",
        "president_ligue", "secretaire_ligue", "dt_ligue",
        "coach_national", "coach_adjoint", "entraineur",
        "interprete", "juge", "staff_medical", "tresorier", "staff_technique", "observateur",
    )
    req_role = payload.requested_role if payload.requested_role in allowed_requested else (
        "staff_medical" if category == "staff_medical"
        else ("staff_technique" if category == "staff_technique"
              else ("observateur" if category == "direction" else None))
    )

    user = User(
        email=email,
        phone=phone,
        password_hash=hash_password(payload.password),
        role="danseur",  # Activated into official role once approved by President or Vice-President
        requested_role=req_role if is_official_request else None,
        account_status="pending_approval" if is_official_request else "active",
        validator_approved=False,
        access_mode="read_write",
        preferred_language=payload.preferred_language if payload.preferred_language in ("fr", "en") else "fr",
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()

    role_function_labels = {
        "secretaire_general": "Secrétaire Général National",
        "secretaire_general_adjoint": "Secrétaire Général Adjoint",
        "directeur_technique": "Directeur Technique National",
        "directeur_technique_adjoint": "Directeur Technique Adjoint",
        "president_ligue": f"Président de la {payload.league_name}" if payload.league_name else "Président de la Ligue",
        "secretaire_ligue": f"Secrétaire de la {payload.league_name}" if payload.league_name else "Secrétaire de la Ligue",
        "dt_ligue": f"Directeur Technique de la {payload.league_name}" if payload.league_name else "Directeur Technique de la Ligue",
        "coach_national": "Coach National",
        "coach_adjoint": "Coach Adjoint",
        "entraineur": "Entraîneur / Coach",
        "tresorier": "Trésorier Général",
        "juge": "Juge / Arbitre",
        "interprete": "Interprète Officiel",
        "staff_medical": "Staff Médical",
        "staff_technique": "Staff Technique",
    }
    # Determine initial hierarchical member card validation status
    if not is_official_request:
        initial_card_status = "none"
    elif req_role in ("secretaire_general", "secretaire_general_adjoint"):
        initial_card_status = "pending_presidency"  # SG & SG Adjoint -> validé par Président ou Vice-Président
    else:
        initial_card_status = "pending_card_step1"  # National: SG/SGA -> Prés/VP | Ligue: Prés Ligue -> SG National -> Présidence

    profile = MemberProfile(
        user_id=user.id,
        profile_category=category,
        sub_category=payload.sub_category or ("Athlète" if category == "danseur" else role_function_labels.get(req_role, req_role or "Officiel")),
        first_name=payload.first_name.strip(),
        last_name=payload.last_name.strip(),
        email=email,
        phone_primary=phone,
        whatsapp_number=phone,
        league_name=payload.league_name.strip() if payload.league_name else None,
        federation_function=role_function_labels.get(req_role) if is_official_request else (payload.sub_category or "Danseur / Athlète"),
        card_validation_status=initial_card_status,
        notification_channel="both" if (email and phone) else ("email" if email else "whatsapp"),
    )
    db.add(profile)
    db.flush()

    pres_mail = get_setting(db, "president_email", settings.PRESIDENT_EMAIL)
    pres_tel = get_setting(db, "president_phone", settings.PRESIDENT_PHONE)
    vp_mail = get_setting(db, "vice_president_email", settings.VICE_PRESIDENT_EMAIL)
    vp_tel = get_setting(db, "vice_president_phone", settings.VICE_PRESIDENT_PHONE)

    if is_official_request:
        # Notify candidate & alert President, Vice-President, SG, and DTN (and League President if league member)!
        notify_member(
            db, profile,
            "[FECODAS] Demande de Carte de Service / compte officiel reçue",
            f"Bonjour {profile.first_name}, votre demande de Carte de Service ({req_role}) a bien été enregistrée. Elle suit le circuit de validation hiérarchique (Président, Vice-Président, SG ou DTN).",
            related_entity=f"account:{user.id}",
        )
        subj = f"[FECODAS] Nouvelle demande de Carte de Service — {profile.first_name} {profile.last_name} ({req_role})"
        msg = (
            f"Une demande de Carte de Service / compte officiel a été faite pour {profile.first_name} {profile.last_name} :\n"
            f"- Fonction demandée : {role_function_labels.get(req_role, req_role)} ({category})\n"
            f"- Ligue : {profile.league_name or 'Nationale'}\n"
            f"- Contact : {email or '—'} / {phone or '—'}\n"
            f"Connectez-vous au portail FECODAS pour valider ou refuser cette Carte de Service."
        )
        for lbl, m_addr, p_addr in [("Président", pres_mail, pres_tel), ("Vice-Président", vp_mail, vp_tel)]:
            send_email_notification(db, m_addr, subj, msg, recipient_name=f"{lbl} FECODAS", related_entity=f"account:{user.id}")
            send_whatsapp_notification(db, p_addr, msg, recipient_name=f"{lbl} FECODAS", subject=subj, related_entity=f"account:{user.id}")

        # Notify Step 1 hierarchy validators (SG, DTN, or Président de Ligue for league members)
        is_league_sub_member = (req_role in ("secretaire_ligue", "dt_ligue", "entraineur", "coach_adjoint")) or (
            bool(profile.league_name) and req_role != "president_ligue" and "kinshasa" not in (profile.league_name or "").lower()
        )
        if initial_card_status == "pending_card_step1":
            if is_league_sub_member and profile.league_name:
                lps = db.query(User).join(MemberProfile).filter(
                    User.role == "president_ligue",
                    User.is_active == True,
                    MemberProfile.league_name == profile.league_name,
                ).all()
                for lp in lps:
                    if lp.profile:
                        notify_member(
                            db, lp.profile,
                            f"[FECODAS] 1ère validation Carte de Service (Ligue) requise — {profile.first_name} {profile.last_name}",
                            msg,
                            related_entity=f"member_card:{profile.id}",
                        )
            else:
                sg_mail = get_setting(db, "sg_email", settings.SG_EMAIL)
                sg_tel = get_setting(db, "sg_phone", settings.SG_PHONE)
                dt_mail = get_setting(db, "technical_director_email", settings.TECHNICAL_DIRECTOR_EMAIL)
                dt_tel = get_setting(db, "technical_director_phone", settings.TECHNICAL_DIRECTOR_PHONE)
                send_email_notification(db, sg_mail, f"[FECODAS] Validation Carte de Service (SG) — {profile.first_name} {profile.last_name}", msg, recipient_name="Secrétaire Général FECODAS", related_entity=f"member_card:{profile.id}")
                send_whatsapp_notification(db, sg_tel, msg, recipient_name="Secrétaire Général FECODAS", subject=subj, related_entity=f"member_card:{profile.id}")
                send_email_notification(db, dt_mail, f"[FECODAS] Validation Carte de Service (DTN) — {profile.first_name} {profile.last_name}", msg, recipient_name="Directeur Technique National (DTN)", related_entity=f"member_card:{profile.id}")
                send_whatsapp_notification(db, dt_tel, msg, recipient_name="Directeur Technique National (DTN)", subject=subj, related_entity=f"member_card:{profile.id}")
    else:
        notify_member(
            db, profile,
            "[FECODAS] Bienvenue ! Compte athlète créé",
            f"Bonjour {profile.first_name}, votre compte FECODAS est actif. Complétez votre profil et soumettez votre demande de licence.",
            related_entity=f"account:{user.id}",
        )
        # Always inform BOTH Presidents of any new member registration
        subj_d = f"[FECODAS] Nouvelle inscription athlète / artiste — {profile.first_name} {profile.last_name}"
        msg_d = (
            f"Une nouvelle inscription a été effectuée pour {profile.first_name} {profile.last_name} ({profile.federation_function or 'Athlète'}).\n"
            f"- Ligue : {profile.league_name or 'Kinshasa / Nationale'}\n"
            f"- Contact : {email or '—'} / {phone or '—'}"
        )
        for lbl, m_addr, p_addr in [("Président", pres_mail, pres_tel), ("Vice-Président", vp_mail, vp_tel)]:
            send_email_notification(db, m_addr, subj_d, msg_d, recipient_name=f"{lbl} FECODAS", related_entity=f"account:{user.id}")
            send_whatsapp_notification(db, p_addr, msg_d, recipient_name=f"{lbl} FECODAS", subject=subj_d, related_entity=f"account:{user.id}")

    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=f"{profile.first_name} {profile.last_name}",
        actor_role=user.role,
        action="OFFICIAL_ACCOUNT_REQUESTED" if is_official_request else "USER_REGISTERED",
        target_type="user",
        target_id=str(user.id),
        details=f"Inscription compte ({category}, rôle demandé={req_role or 'danseur'}, statut={user.account_status}).",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.role, user.access_mode)
    return {"access_token": token, "token_type": "bearer", **serialize_user_session(user, db)}


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ident = payload.identifier.strip()
    user = None
    if "@" in ident:
        user = db.query(User).filter(User.email == normalize_email(ident)).first()
    else:
        norm_phone = normalize_phone(ident)
        user = db.query(User).filter(User.phone == norm_phone).first()
        if not user:
            user = db.query(User).filter(User.phone == ident).first()

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Identifiant (email/téléphone) ou mot de passe incorrect.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Votre compte est désactivé. Contactez le Secrétariat Général.")

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.role, user.access_mode)
    return {"access_token": token, "token_type": "bearer", **serialize_user_session(user, db)}


@router.post("/google")
def google_sign_in(payload: GoogleAuthRequest, request: Request, db: Session = Depends(get_db)):
    email = None
    google_sub = None
    first_name = "Membre"
    last_name = "FECODAS"
    gcid = _get_google_client_id(db)

    if gcid and payload.id_token:
        # Live Google ID token verification via Google tokeninfo endpoint
        resp = httpx.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": payload.id_token},
            timeout=10,
        )
        if resp.status_code >= 400:
            raise HTTPException(status_code=401, detail="Jeton Google invalide ou expiré.")
        info = resp.json()
        if info.get("aud") != gcid:
            raise HTTPException(status_code=401, detail="Client Google non autorisé.")
        if str(info.get("email_verified", "true")).lower() != "true":
            raise HTTPException(status_code=401, detail="Adresse email Google non vérifiée.")
        email = normalize_email(info.get("email"))
        google_sub = info.get("sub")
        first_name = info.get("given_name") or (info.get("name", "").split(" ")[0] if info.get("name") else first_name)
        last_name = info.get("family_name") or (info.get("name", "").split(" ", 1)[1] if info.get("name") and " " in info.get("name") else last_name)
    elif payload.id_token and not gcid:
        raise HTTPException(status_code=400, detail="Google Client ID non configuré sur le serveur.")
    else:
        # Local/Demo mode when GOOGLE_CLIENT_ID is not yet configured
        email = normalize_email(payload.demo_email)
        if not email or "@" not in email:
            raise HTTPException(status_code=400, detail="Veuillez indiquer une adresse Gmail valide pour la connexion Google.")
        google_sub = f"demo-google-{email}"
        if payload.demo_name:
            parts = payload.demo_name.strip().split(" ", 1)
            first_name = parts[0]
            last_name = parts[1] if len(parts) > 1 else "FECODAS"

    user = db.query(User).filter((User.google_sub == google_sub) | (User.email == email)).first()
    if not user:
        user = User(
            email=email,
            google_sub=google_sub,
            role="danseur",
            access_mode="read_write",
            last_login_at=datetime.now(timezone.utc),
        )
        db.add(user)
        db.flush()
        db.add(MemberProfile(
            user_id=user.id,
            profile_category="danseur",
            sub_category="Athlète",
            first_name=first_name,
            last_name=last_name,
            email=email,
            notification_channel="email",
        ))
        db.add(AuditLog(
            actor_user_id=user.id,
            actor_name=f"{first_name} {last_name}",
            actor_role="danseur",
            action="USER_REGISTERED_GOOGLE",
            target_type="user",
            target_id=str(user.id),
            details=f"Création de compte via Google Sign-In ({email}).",
            ip_address=request.client.host if request.client else None,
        ))
    else:
        if not user.is_active:
            raise HTTPException(status_code=403, detail="Compte désactivé.")
        if not user.google_sub:
            user.google_sub = google_sub
        user.last_login_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.role, user.access_mode)
    return {"access_token": token, "token_type": "bearer", **serialize_user_session(user, db)}


@router.post("/phone-otp/request")
def request_phone_otp(payload: PhoneOtpRequest, db: Session = Depends(get_db)):
    phone = normalize_phone(payload.phone)
    if not phone:
        raise HTTPException(status_code=400, detail="Numéro de téléphone invalide.")
    user = db.query(User).filter(User.phone == phone).first()
    if not user:
        raise HTTPException(status_code=404, detail="Aucun compte associé à ce numéro. Veuillez d'abord vous inscrire.")

    code = f"{secrets.randbelow(900000) + 100000}"
    _PHONE_OTPS[phone] = (code, datetime.now(timezone.utc) + timedelta(minutes=10))

    wa_log = send_whatsapp_notification(
        db,
        phone,
        f"Votre code de connexion FECODAS est : {code} (valide 10 minutes).",
        recipient_name=f"{user.profile.first_name} {user.profile.last_name}" if user.profile else phone,
        subject="Code de connexion FECODAS",
        related_entity=f"auth_otp:{user.id}",
    )
    db.commit()
    response = {
        "message": "Code de vérification envoyé par WhatsApp / SMS.",
        "phone": phone,
        "whatsapp_link": wa_log.whatsapp_link if wa_log else None,
    }
    if settings.ENVIRONMENT == "development" and not settings.WHATSAPP_API_TOKEN:
        response["demo_code"] = code
    return response


@router.post("/phone-otp/verify")
def verify_phone_otp(payload: PhoneOtpVerify, db: Session = Depends(get_db)):
    phone = normalize_phone(payload.phone)
    entry = _PHONE_OTPS.get(phone)
    if not entry:
        raise HTTPException(status_code=400, detail="Aucun code actif pour ce numéro. Demandez un nouveau code.")
    code, expires_at = entry
    if datetime.now(timezone.utc) > expires_at or payload.code.strip() != code:
        raise HTTPException(status_code=401, detail="Code invalide ou expiré.")

    _PHONE_OTPS.pop(phone, None)
    user = db.query(User).filter(User.phone == phone).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Compte introuvable ou désactivé.")

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.role, user.access_mode)
    return {"access_token": token, "token_type": "bearer", **serialize_user_session(user, db)}


@router.get("/me")
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return serialize_user_session(user, db)


def _find_user_by_identifier(db: Session, identifier: str) -> User:
    ident = identifier.strip()
    user = None
    if "@" in ident:
        user = db.query(User).filter(User.email == normalize_email(ident)).first()
    else:
        norm = normalize_phone(ident)
        user = db.query(User).filter(User.phone == norm).first()
        if not user:
            user = db.query(User).filter(User.phone == ident).first()
    return user


@router.post("/setup-password/request")
def request_password_setup_code(payload: PasswordSetupRequest, db: Session = Depends(get_db)):
    """Allows President, Vice-President, or any official/member to receive a code on Email + WhatsApp to create their own personal password."""
    user = _find_user_by_identifier(db, payload.identifier)
    if not user or not user.is_active:
        raise HTTPException(status_code=404, detail="Aucun compte actif trouvé pour cet email ou numéro de téléphone.")

    code = f"{secrets.randbelow(900000) + 100000}"
    key = f"pwsetup:{user.id}"
    _PHONE_OTPS[key] = (code, datetime.now(timezone.utc) + timedelta(minutes=15))

    full_name = f"{user.profile.first_name} {user.profile.last_name}".strip() if user.profile else (user.email or user.phone)
    msg = (
        f"Bonjour {full_name},\n\n"
        f"Votre code d'activation FECODAS pour créer votre mot de passe personnel est : {code} (valide 15 minutes)."
    )
    wa_link = None
    if user.email:
        send_email_notification(db, user.email, "[FECODAS] Code pour créer votre mot de passe personnel", msg, recipient_name=full_name, related_entity=f"pw_setup:{user.id}")
    if user.phone:
        wa_log = send_whatsapp_notification(db, user.phone, msg, recipient_name=full_name, subject="Code mot de passe FECODAS", related_entity=f"pw_setup:{user.id}")
        if wa_log:
            wa_link = wa_log.whatsapp_link
    db.commit()

    resp = {
        "message": "Code d'activation envoyé sur votre Email et/ou WhatsApp.",
        "account_name": full_name,
        "role": user.role,
        "whatsapp_link": wa_link,
    }
    if not settings.SMTP_HOST and not settings.WHATSAPP_API_TOKEN:
        resp["demo_code"] = code
    return resp


@router.post("/setup-password/confirm")
def confirm_password_setup(payload: PasswordSetupConfirm, request: Request, db: Session = Depends(get_db)):
    """Validates the activation code and saves the user's own private password, then logs them into their personal workspace."""
    user = _find_user_by_identifier(db, payload.identifier)
    if not user or not user.is_active:
        raise HTTPException(status_code=404, detail="Compte introuvable ou désactivé.")

    entry = _PHONE_OTPS.get(f"pwsetup:{user.id}")
    if not entry:
        raise HTTPException(status_code=400, detail="Aucun code actif. Veuillez d'abord demander un code.")
    code, expires_at = entry
    if datetime.now(timezone.utc) > expires_at or payload.code.strip() != code:
        raise HTTPException(status_code=401, detail="Code invalide ou expiré.")

    _PHONE_OTPS.pop(f"pwsetup:{user.id}", None)
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    user.last_login_at = datetime.now(timezone.utc)

    actor_name = f"{user.profile.first_name} {user.profile.last_name}".strip() if user.profile else (user.email or user.phone)
    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=actor_name,
        actor_role=user.role,
        action="PERSONAL_PASSWORD_CREATED",
        target_type="user",
        target_id=str(user.id),
        details=f"Création du mot de passe personnel par {actor_name} ({user.role}).",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.role, user.access_mode)
    return {"access_token": token, "token_type": "bearer", **serialize_user_session(user, db)}


@router.post("/change-password")
def change_my_password(
    payload: PasswordChangeRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Allows any signed-in user (especially President & Vice-President on first login) to set/change their own private password."""
    if not user.must_change_password and user.password_hash:
        if not payload.current_password or not verify_password(payload.current_password, user.password_hash):
            raise HTTPException(status_code=401, detail="Mot de passe actuel incorrect.")

    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    actor_name = f"{user.profile.first_name} {user.profile.last_name}".strip() if user.profile else (user.email or user.phone)
    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=actor_name,
        actor_role=user.role,
        action="PASSWORD_CHANGED",
        target_type="user",
        target_id=str(user.id),
        details=f"Mot de passe personnel mis à jour par {actor_name} ({user.role}).",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {"message": "Votre mot de passe personnel a été enregistré avec succès.", "must_change_password": False}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    """Sends a secure password reset link (Email and/or WhatsApp) valid for 1 hour."""
    user = _find_user_by_identifier(db, payload.identifier)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=404,
            detail="Aucun compte FECODAS trouvé pour cet email ou numéro de téléphone.",
        )

    token = create_password_reset_token(user.id, payload.identifier.strip(), expires_minutes=60)
    reset_url = f"{settings.APP_BASE_URL}/#/reset-password/{token}"
    full_name = f"{user.profile.first_name} {user.profile.last_name}".strip() if user.profile else (user.email or user.phone)

    msg = (
        f"Bonjour {full_name},\n\n"
        f"Vous avez demandé la réinitialisation de votre mot de passe sur le portail FECODAS.\n"
        f"Cliquez sur ce lien sécurisé (valable 1 heure) pour choisir un nouveau mot de passe :\n"
        f"{reset_url}\n\n"
        f"Si vous n'êtes pas à l'origine de cette demande, ignorez simplement ce message."
    )
    wa_link = None
    if user.email:
        send_email_notification(
            db, user.email,
            "[FECODAS] Lien de réinitialisation de votre mot de passe",
            msg,
            recipient_name=full_name,
            action_url=reset_url,
            related_entity=f"pw_reset:{user.id}",
        )
    if user.phone:
        wa_log = send_whatsapp_notification(
            db, user.phone, msg,
            recipient_name=full_name,
            subject="Réinitialisation mot de passe FECODAS",
            action_url=reset_url,
            related_entity=f"pw_reset:{user.id}",
        )
        if wa_log:
            wa_link = wa_log.whatsapp_link

    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=full_name,
        actor_role=user.role,
        action="PASSWORD_RESET_REQUESTED",
        target_type="user",
        target_id=str(user.id),
        details=f"Lien de réinitialisation demandé pour {user.email or user.phone}.",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()

    resp = {
        "message": "Un lien sécurisé de réinitialisation de mot de passe a été envoyé par Email et/ou WhatsApp (valable 1 heure).",
        "account_name": full_name,
        "whatsapp_link": wa_link,
    }
    if not settings.SMTP_HOST:
        # Expose direct link when SMTP server is not configured (local/test mode)
        resp["reset_link"] = reset_url
        resp["reset_token"] = token
    return resp


@router.get("/reset-password/{token}")
def verify_reset_password_token(token: str, db: Session = Depends(get_db)):
    data = decode_password_reset_token(token)
    user = db.query(User).filter(User.id == int(data["sub"])).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=404, detail="Compte introuvable ou désactivé.")
    full_name = f"{user.profile.first_name} {user.profile.last_name}".strip() if user.profile else (user.email or user.phone)
    return {"valid": True, "account_name": full_name, "identifier": data.get("identifier", "")}


@router.post("/reset-password")
def confirm_reset_password(payload: PasswordResetConfirm, request: Request, db: Session = Depends(get_db)):
    data = decode_password_reset_token(payload.token)
    user = db.query(User).filter(User.id == int(data["sub"])).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=404, detail="Compte introuvable ou désactivé.")

    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    user.last_login_at = datetime.now(timezone.utc)

    actor_name = f"{user.profile.first_name} {user.profile.last_name}".strip() if user.profile else (user.email or user.phone)
    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=actor_name,
        actor_role=user.role,
        action="PASSWORD_RESET_COMPLETED",
        target_type="user",
        target_id=str(user.id),
        details=f"Mot de passe réinitialisé via lien sécurisé par {actor_name}.",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    db.refresh(user)

    access_token = create_access_token(user.id, user.role, user.access_mode)
    return {"access_token": access_token, "token_type": "bearer", **serialize_user_session(user, db)}
