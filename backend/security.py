import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.config import DATA_DIR, settings
from backend.database import get_db

bearer_scheme = HTTPBearer(auto_error=False)


# ------------------------------------------------------------------------------
# Password Hashing (PBKDF2-HMAC-SHA256 — secure, fast, zero OS native issues)
# ------------------------------------------------------------------------------
def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return f"pbkdf2_sha256${salt}${base64.b64encode(dk).decode('ascii')}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash or "$" not in stored_hash:
        return False
    try:
        algo, salt, b64_dk = stored_hash.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
        return hmac.compare_digest(base64.b64encode(dk).decode("ascii"), b64_dk)
    except Exception:
        return False


# ------------------------------------------------------------------------------
# Encryption at rest (Fernet AES-128-CBC + HMAC-SHA256) for PII & ID scans
# ------------------------------------------------------------------------------
def _load_or_create_fernet() -> Fernet:
    if settings.ENCRYPTION_KEY:
        key_bytes = settings.ENCRYPTION_KEY.encode("utf-8")
        try:
            return Fernet(key_bytes)
        except Exception:
            derived = base64.urlsafe_b64encode(hashlib.sha256(key_bytes).digest())
            return Fernet(derived)

    key_file = DATA_DIR / ".fernet.key"
    if key_file.exists():
        key_bytes = key_file.read_bytes().strip()
    else:
        key_bytes = Fernet.generate_key()
        key_file.write_bytes(key_bytes)
    return Fernet(key_bytes)


_fernet = _load_or_create_fernet()


def encrypt_text(plaintext: Optional[str]) -> Optional[str]:
    if plaintext is None or plaintext == "":
        return None
    return _fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_text(ciphertext: Optional[str]) -> Optional[str]:
    if not ciphertext:
        return None
    try:
        return _fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken:
        return None


def encrypt_bytes(raw: bytes) -> bytes:
    return _fernet.encrypt(raw)


def decrypt_bytes(enc: bytes) -> bytes:
    return _fernet.decrypt(enc)


def mask_id_number(plain: Optional[str]) -> Optional[str]:
    if not plain:
        return None
    if len(plain) <= 4:
        return "*" * len(plain)
    return f"{plain[:2]}{'*' * (len(plain) - 4)}{plain[-2:]}"


# ------------------------------------------------------------------------------
# JWT Session Tokens & Signed Action Tokens (Email validation links)
# ------------------------------------------------------------------------------
def create_access_token(user_id: int, role: str, access_mode: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "access_mode": access_mode,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(hours=settings.JWT_EXPIRE_HOURS),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        if payload.get("type") != "access":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Type de jeton invalide.")
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expirée. Veuillez vous reconnecter.")
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Jeton d'authentification invalide.")


def create_validation_token(application_id: int, stage: str, target_email: str, expires_hours: int = 168) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "app_id": application_id,
        "stage": stage,
        "email": target_email,
        "type": "email_validation",
        "nonce": secrets.token_hex(8),
        "iat": now,
        "exp": now + timedelta(hours=expires_hours),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_validation_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        if payload.get("type") != "email_validation":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Lien de validation invalide.")
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ce lien sécurisé de validation a expiré.")
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Lien de validation corrompu ou invalide.")


def create_password_reset_token(user_id: int, identifier: str, expires_minutes: int = 60) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "identifier": identifier,
        "type": "password_reset",
        "nonce": secrets.token_hex(8),
        "iat": now,
        "exp": now + timedelta(minutes=expires_minutes),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_password_reset_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        if payload.get("type") != "password_reset":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Lien de réinitialisation invalide.")
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ce lien de réinitialisation a expiré (valable 1 heure). Veuillez en demander un nouveau.")
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Lien de réinitialisation invalide ou corrompu.")


# ------------------------------------------------------------------------------
# Normalization helpers
# ------------------------------------------------------------------------------
def normalize_phone(phone: Optional[str]) -> Optional[str]:
    if not phone:
        return None
    cleaned = "".join(ch for ch in phone.strip() if ch.isdigit() or ch == "+")
    if not cleaned:
        return None
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]
    elif cleaned.startswith(("06", "07")) and len(cleaned) == 10:
        # French mobile format 06/07 -> +33...
        cleaned = "+33" + cleaned[1:]
    elif cleaned.startswith(("08", "09")) and len(cleaned) == 10:
        # RDC local mobile format 08x/09x -> +243...
        cleaned = "+243" + cleaned[1:]
    elif cleaned.startswith("0") and len(cleaned) == 10:
        cleaned = "+243" + cleaned[1:]
    elif not cleaned.startswith("+") and len(cleaned) == 9:
        cleaned = "+243" + cleaned
    return cleaned


def normalize_email(email: Optional[str]) -> Optional[str]:
    if not email:
        return None
    cleaned = email.strip().lower()
    return cleaned or None


# ------------------------------------------------------------------------------
# FastAPI Auth & RBAC Dependencies
# ------------------------------------------------------------------------------
def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    from backend.models import User

    token = None
    if credentials and credentials.credentials:
        token = credentials.credentials
    elif "token" in request.query_params:
        # Supports direct PDF/export downloads via browser
        token = request.query_params["token"]

    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentification requise.")

    payload = decode_access_token(token)
    user_id = int(payload["sub"])
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Compte introuvable ou désactivé.")
    return user


def require_write_access(user) -> None:
    if user.access_mode == "read_only":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès en lecture seule : votre compte ne dispose pas des droits d'écriture ou de validation.",
        )


def require_approved_validator(user) -> None:
    """Any official who validates athletes or licenses must first be approved by the President or Vice-President."""
    if user.role in ("president", "vice_president"):
        return
    if not getattr(user, "validator_approved", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Habilitation requise : vous devez d'abord être validé(e) par le Président ou le Vice-Président avant de pouvoir valider des athlètes ou des licences.",
        )


def require_admin(user=Depends(get_current_user)):
    """Strictly requires an Administrator account (`is_admin=True`)."""
    if not getattr(user, "is_admin", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès strictement réservé aux Administrateurs FECODAS.",
        )
    require_write_access(user)
    return user


def require_treasury_viewer(user=Depends(get_current_user)):
    """Only Admins, Président, Vice-Président, and Secrétaire Général (SG) can view Treasury."""
    if not getattr(user, "is_admin", False) and user.role not in ("president", "vice_president", "secretaire_general"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès à la Trésorerie réservé aux Administrateurs, au Président, au Vice-Président et au Secrétaire Général (SG).",
        )
    return user


def require_treasury_manager(user=Depends(get_current_user)):
    """Only Admins, Président, and Vice-Président can record/validate Treasury payments & expenses."""
    if not getattr(user, "is_admin", False) and user.role not in ("president", "vice_president"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Modification de la Trésorerie réservée aux Administrateurs, au Président et au Vice-Président.",
        )
    require_write_access(user)
    return user


def require_roles(*allowed_roles: str, write_required: bool = False, validator_required: bool = False):
    def dependency(user=Depends(get_current_user)):
        if not getattr(user, "is_admin", False) and user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Droits insuffisants pour accéder à cette ressource.",
            )
        if write_required:
            require_write_access(user)
        if validator_required:
            require_approved_validator(user)
        return user

    return dependency
