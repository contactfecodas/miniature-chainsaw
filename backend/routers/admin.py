from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.config import BACKUPS_DIR
from backend.database import get_db
from backend.models import (
    AuditLog,
    Event,
    Expense,
    FederationSetting,
    LicenseApplication,
    MemberProfile,
    Payment,
    User,
)
from backend.schemas import FederationSettingsUpdateRequest
from backend.security import get_current_user, require_roles
from backend.seed import get_setting, set_setting
from backend.services.storage import create_database_backup

router = APIRouter(prefix="/api/admin", tags=["Administration & Audit"])


@router.get("/dashboard-stats")
def dashboard_stats(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from backend.routers.licenses import ensure_pending_license_applications_for_athletes
    ensure_pending_license_applications_for_athletes(db)
    upcoming_events = db.query(Event).filter(Event.start_date >= datetime.utcnow()).count()
    # Dancers (without delegated validation rights) ONLY see their own personal counters
    if user.role == "danseur" and not (user.can_validate_licenses or user.can_validate_member_cards or getattr(user, "is_admin", False)):
        my_pid = user.profile.id if user.profile else -1
        my_apps = db.query(LicenseApplication).filter(LicenseApplication.profile_id == my_pid).count()
        my_active = 1 if (user.profile and user.profile.license_status == "approved") else 0
        return {
            "scope": "personal",
            "members": None,
            "licenses": {"active": my_active, "my_applications": my_apps, "total_pending": 0},
            "upcoming_events": upcoming_events,
            "finance": None,
        }

    total_dancers = db.query(MemberProfile).filter(MemberProfile.profile_category == "danseur").count()
    total_staff = db.query(MemberProfile).filter(MemberProfile.profile_category == "staff_technique").count()
    total_medical = db.query(MemberProfile).filter(MemberProfile.profile_category == "staff_medical").count()
    total_direction = db.query(MemberProfile).filter(MemberProfile.profile_category == "direction").count()
    active_licenses = db.query(MemberProfile).filter(MemberProfile.license_status == "approved").count()
    pending_step1 = db.query(LicenseApplication).filter(LicenseApplication.status.in_(["pending_step1", "pending_coach", "pending_dt"])).count()
    pending_step2 = db.query(LicenseApplication).filter(LicenseApplication.status.in_(["pending_step2", "pending_sg", "pending_president"])).count()
    awaiting_payment = db.query(LicenseApplication).filter(LicenseApplication.status == "awaiting_payment").count()
    pending_accounts = db.query(User).filter(User.account_status == "pending_approval").count()
    pending_service_cards = (
        db.query(MemberProfile)
        .filter(
            MemberProfile.profile_category != "danseur",
            MemberProfile.card_validation_status.in_(["pending_card_step1", "pending_card_step2", "pending_presidency", "pending_admin_systeme"]),
        )
        .count()
    )

    confirmed_rev = sum(p.amount for p in db.query(Payment).filter(Payment.status == "confirmed").all())
    total_exp = sum(e.amount for e in db.query(Expense).all())

    return {
        "scope": "official",
        "members": {
            "total": total_dancers + total_staff + total_medical + total_direction,
            "dancers": total_dancers,
            "staff": total_staff,
            "medical": total_medical,
            "direction": total_direction,
            "pending_official_accounts": pending_accounts,
            "pending_service_cards": pending_service_cards,
        },
        "licenses": {
            "active": active_licenses,
            "pending_step1": pending_step1,
            "pending_step2": pending_step2,
            "awaiting_payment": awaiting_payment,
            "total_pending": pending_step1 + pending_step2 + awaiting_payment,
        },
        "upcoming_events": upcoming_events,
        "finance": {
            "revenue": round(confirmed_rev, 2),
            "expenses": round(total_exp, 2),
            "balance": round(confirmed_rev - total_exp, 2),
        } if (getattr(user, "is_admin", False) or user.role in ("president", "vice_president", "secretaire_general")) else None,
    }


@router.get("/settings")
def get_federation_settings(
    user: User = Depends(require_roles("president", "vice_president", "secretaire_general", "directeur_technique", "observateur")),
    db: Session = Depends(get_db),
):
    rows = db.query(FederationSetting).all()
    raw = {r.key: r.value for r in rows}
    return {
        "federation_email": raw.get("federation_email", "contact.fecodas@gmail.com"),
        "president_email": raw.get("president_email", "spdservs@gmail.com"),
        "president_phone": raw.get("president_phone", "+33753284203"),
        "vice_president_email": raw.get("vice_president_email", "tmateta.feco@gmail.com"),
        "vice_president_phone": raw.get("vice_president_phone", "+33628094966"),
        "technical_director_email": raw.get("technical_director_email", "khevinnemakengo52@gmail.com"),
        "technical_director_phone": raw.get("technical_director_phone", "+243907773402"),
        "sg_email": raw.get("sg_email", "fistondimoke@gmail.com"),
        "sg_phone": raw.get("sg_phone", "+243821738706"),
        "coach_email": raw.get("coach_email", "coach.national@fecodas.cd"),
        "coach_phone": raw.get("coach_phone", "+243810000005"),
        "require_sg_step": raw.get("require_sg_step", "false").lower() == "true",
        "license_fee_usd": float(raw.get("license_fee_usd", "35")),
        "annual_membership_fee_usd": float(raw.get("annual_membership_fee_usd", "50")),
        "bank_name": raw.get("bank_name", ""),
        "bank_holder": raw.get("bank_holder", ""),
        "bank_address": raw.get("bank_address", ""),
        "bank_account": raw.get("bank_account", ""),
        "bank_iban": raw.get("bank_iban", ""),
        "bank_swift": raw.get("bank_swift", ""),
        "bank_corresp_usd": raw.get("bank_corresp_usd", ""),
        "bank_corresp_eur": raw.get("bank_corresp_eur", ""),
        "bank_online_url": raw.get("bank_online_url", ""),
        "mpesa_merchant": raw.get("mpesa_merchant", ""),
        "airtel_merchant": raw.get("airtel_merchant", ""),
        "orange_merchant": raw.get("orange_merchant", ""),
        "wdsf_ical_url": raw.get("wdsf_ical_url", ""),
        "wdsf_info_url": raw.get("wdsf_info_url", "https://www.worlddancesport.org/"),
        "wdsf_calendar_url": raw.get("wdsf_calendar_url", "https://www.worlddancesport.org/Calendar/Competition"),
        "google_client_id": raw.get("google_client_id", ""),
    }


@router.put("/settings")
def update_federation_settings(
    payload: FederationSettingsUpdateRequest,
    request: Request,
    user: User = Depends(require_roles("president", "vice_president", write_required=True)),
    db: Session = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    for key, val in data.items():
        if val is None:
            continue
        if isinstance(val, bool):
            set_setting(db, key, "true" if val else "false")
        else:
            set_setting(db, key, str(val).strip())

    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=f"{user.profile.first_name} {user.profile.last_name}" if user.profile else "Président",
        actor_role=user.role,
        action="FEDERATION_SETTINGS_UPDATED",
        target_type="federation_settings",
        target_id="global",
        details=f"Paramètres fédéraux mis à jour : {', '.join(data.keys())}",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return get_federation_settings(user=user, db=db)


@router.get("/audit-logs")
def get_audit_logs(
    action: Optional[str] = None,
    limit: int = 80,
    user: User = Depends(require_roles("president", "vice_president", "secretaire_general", "observateur")),
    db: Session = Depends(get_db),
):
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action.ilike(f"%{action}%"))
    logs = query.order_by(AuditLog.created_at.desc()).limit(min(limit, 250)).all()
    return [
        {
            "id": l.id,
            "actor_name": l.actor_name,
            "actor_role": l.actor_role,
            "action": l.action,
            "target_type": l.target_type,
            "target_id": l.target_id,
            "details": l.details,
            "ip_address": l.ip_address,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]


@router.post("/backup")
def trigger_backup(
    request: Request,
    user: User = Depends(require_roles("president", "vice_president", write_required=True)),
    db: Session = Depends(get_db),
):
    backup_path = create_database_backup()
    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=f"{user.profile.first_name} {user.profile.last_name}" if user.profile else "Président",
        actor_role=user.role,
        action="DATABASE_BACKUP_CREATED",
        target_type="system",
        target_id=backup_path.name,
        details=f"Sauvegarde base de données créée ({backup_path.stat().st_size} octets).",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {
        "filename": backup_path.name,
        "size_bytes": backup_path.stat().st_size,
        "download_url": f"/api/admin/backups/{backup_path.name}",
    }


@router.get("/backups/{filename}")
def download_backup(
    filename: str,
    user: User = Depends(require_roles("president", "vice_president")),
):
    safe_name = Path(filename).name
    path = BACKUPS_DIR / safe_name
    if not path.exists():
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Sauvegarde introuvable.")
    return FileResponse(str(path), media_type="application/octet-stream", filename=safe_name)
