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
    GoogleAuthRequest,
    LoginRequest,
    PhoneOtpRequest,
    PhoneOtpVerify,
    RegisterRequest,
)
from backend.security import (
    create_access_token,
    get_current_user,
    hash_password,
    normalize_email,
    normalize_phone,
    verify_password,
)
from backend.seed import get_setting
from backend.services.notifications import send_whatsapp_notification

router = APIRouter(prefix="/api/auth", tags=["Authentification"])

# In-memory OTP store for phone passwordless login {normalized_phone: (code, expires_at)}
_PHONE_OTPS: Dict[str, tuple] = {}


def _get_google_client_id(db: Session) -> str:
    val = get_setting(db, "google_client_id", "").strip()
    return val or (settings.GOOGLE_CLIENT_ID or "").strip()


def serialize_user_session(user: User, db: Session) -> dict:
    p = user.profile
    is_write = user.access_mode != "read_only"
    is_validator_ok = (user.role in ("president", "vice_president")) or bool(user.validator_approved)
    permissions = {
        "can_write": is_write,
        "validator_approved": is_validator_ok,
        "can_view_members": user.role in (
            "entraineur", "coach_national", "coach_adjoint",
            "directeur_technique", "directeur_technique_adjoint",
            "secretaire_general", "secretaire_general_adjoint",
            "tresorier", "president", "vice_president",
            "observateur", "staff_medical", "interprete",
        ),
        "can_validate_coach": is_write and is_validator_ok and user.role in ("entraineur", "coach_national", "coach_adjoint", "directeur_technique", "directeur_technique_adjoint", "president"),
        "can_validate_dt": is_write and is_validator_ok and user.role in ("directeur_technique", "directeur_technique_adjoint", "president"),
        "can_validate_sg": is_write and is_validator_ok and user.role in ("secretaire_general", "secretaire_general_adjoint", "president"),
        "can_validate_president": is_write and user.role in ("president", "vice_president"),
        "can_coach_review": is_write and is_validator_ok and user.role in ("entraineur", "coach_national", "coach_adjoint", "directeur_technique", "directeur_technique_adjoint", "president"),
        "can_manage_events": is_write and user.role in ("secretaire_general", "secretaire_general_adjoint", "directeur_technique", "directeur_technique_adjoint", "president", "vice_president"),
        "can_manage_finance": is_write and user.role in ("tresorier", "president", "vice_president"),
        "can_view_finance": user.role in ("tresorier", "president", "vice_president", "secretaire_general", "secretaire_general_adjoint", "observateur"),
        "can_send_messages": is_write and user.role in ("secretaire_general", "secretaire_general_adjoint", "directeur_technique", "directeur_technique_adjoint", "president", "vice_president", "entraineur", "coach_national"),
        "can_admin": is_write and user.role in ("president", "vice_president"),
        "can_view_audit": user.role in ("president", "vice_president", "secretaire_general", "secretaire_general_adjoint", "observateur"),
    }
    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "phone": user.phone,
            "role": user.role,
            "access_mode": user.access_mode,
            "validator_approved": is_validator_ok,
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
            "license_valid_until": p.license_valid_until.isoformat() if p.license_valid_until else None,
            "request_national_license": p.request_national_license,
            "request_international_license": p.request_international_license,
            "notification_channel": p.notification_channel,
            "club_id": p.club_id,
            "club_name": p.club.name if p.club else None,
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

    user = User(
        email=email,
        phone=phone,
        password_hash=hash_password(payload.password),
        role="danseur",  # Elevated institutional roles are granted by President/Admin
        access_mode="read_write",
        preferred_language=payload.preferred_language if payload.preferred_language in ("fr", "en") else "fr",
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()

    profile = MemberProfile(
        user_id=user.id,
        profile_category=category,
        sub_category=payload.sub_category or ("Athlète" if category == "danseur" else None),
        first_name=payload.first_name.strip(),
        last_name=payload.last_name.strip(),
        email=email,
        phone_primary=phone,
        whatsapp_number=phone,
        notification_channel="both" if (email and phone) else ("email" if email else "whatsapp"),
    )
    db.add(profile)
    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=f"{profile.first_name} {profile.last_name}",
        actor_role=user.role,
        action="USER_REGISTERED",
        target_type="user",
        target_id=str(user.id),
        details=f"Inscription compte ({category}) via {'Email+Tél' if email and phone else ('Email' if email else 'Téléphone')}.",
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
