from typing import List, Optional

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session, joinedload

from backend.database import get_db
from backend.models import (
    AuditLog,
    Discipline,
    EventRegistration,
    LicenseApplication,
    MemberProfile,
    MessageBroadcast,
    NotificationLog,
    User,
)
from backend.schemas import BroadcastCreateRequest
from backend.security import get_current_user, require_roles
from backend.services.notifications import notify_member

router = APIRouter(prefix="/api/messaging", tags=["Messagerie & Communications"])


def _query_target_profiles(db: Session, audience: str, filter_value: Optional[str]) -> List[MemberProfile]:
    query = db.query(MemberProfile).options(
        joinedload(MemberProfile.user),
        joinedload(MemberProfile.disciplines),
        joinedload(MemberProfile.club),
    )

    if audience == "dancers_staff":
        query = query.filter(MemberProfile.profile_category.in_(["danseur", "staff_technique", "staff_medical"]))
    elif audience == "dancers":
        query = query.filter(MemberProfile.profile_category == "danseur")
    elif audience == "staff":
        query = query.filter(MemberProfile.profile_category == "staff_technique")
    elif audience == "medical":
        query = query.filter(MemberProfile.profile_category == "staff_medical")
    elif audience == "direction":
        query = query.filter(MemberProfile.profile_category == "direction")
    elif audience == "discipline" and filter_value:
        if filter_value.isdigit():
            query = query.filter(MemberProfile.disciplines.any(Discipline.id == int(filter_value)))
        else:
            query = query.filter(MemberProfile.disciplines.any(Discipline.name.ilike(f"%{filter_value}%")))
    elif audience == "club" and filter_value and filter_value.isdigit():
        query = query.filter(MemberProfile.club_id == int(filter_value))
    elif audience == "event" and filter_value and filter_value.isdigit():
        reg_pids = [
            r.profile_id
            for r in db.query(EventRegistration).filter(EventRegistration.event_id == int(filter_value)).all()
        ]
        if not reg_pids:
            return []
        query = query.filter(MemberProfile.id.in_(reg_pids))

    return query.all()


@router.get("/preview")
def preview_audience(
    target_audience: str = "all",
    filter_value: Optional[str] = None,
    user: User = Depends(require_roles("secretaire_general", "secretaire_general_adjoint", "directeur_technique", "directeur_technique_adjoint", "president", "vice_president", "entraineur", "coach_national", "observateur")),
    db: Session = Depends(get_db),
):
    profiles = _query_target_profiles(db, target_audience, filter_value)
    return {
        "count": len(profiles),
        "sample": [
            {
                "id": p.id,
                "name": f"{p.first_name} {p.last_name}".strip(),
                "category": p.profile_category,
                "email": p.email or (p.user.email if p.user else None),
                "whatsapp": p.whatsapp_number or p.phone_primary or (p.user.phone if p.user else None),
            }
            for p in profiles[:15]
        ],
    }


@router.post("/broadcast")
def send_broadcast(
    payload: BroadcastCreateRequest,
    request: Request,
    user: User = Depends(require_roles("secretaire_general", "secretaire_general_adjoint", "directeur_technique", "directeur_technique_adjoint", "president", "vice_president", "entraineur", "coach_national", write_required=True)),
    db: Session = Depends(get_db),
):
    profiles = _query_target_profiles(db, payload.target_audience, payload.filter_value)
    broadcast = MessageBroadcast(
        sender_id=user.id,
        subject=payload.subject.strip(),
        body=payload.body.strip(),
        channel=payload.channel,
        target_audience=payload.target_audience,
        filter_value=payload.filter_value,
        recipient_count=len(profiles),
    )
    db.add(broadcast)
    db.flush()

    wa_links = []
    for p in profiles:
        logs = notify_member(
            db,
            p,
            subject=f"[FECODAS] {payload.subject.strip()}",
            body=payload.body.strip(),
            channel_override=payload.channel,
            related_entity=f"broadcast:{broadcast.id}",
        )
        for lg in logs:
            if lg.channel == "whatsapp" and lg.whatsapp_link:
                wa_links.append({
                    "recipient": lg.recipient_name or lg.recipient_address,
                    "phone": lg.recipient_address,
                    "whatsapp_link": lg.whatsapp_link,
                })

    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=f"{user.profile.first_name} {user.profile.last_name}" if user.profile else user.role,
        actor_role=user.role,
        action="BROADCAST_SENT",
        target_type="message_broadcast",
        target_id=str(broadcast.id),
        details=f"Communication groupée '{payload.subject}' ({payload.channel}) vers {payload.target_audience} ({len(profiles)} destinataires).",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {
        "id": broadcast.id,
        "recipient_count": len(profiles),
        "channel": payload.channel,
        "whatsapp_links": wa_links[:30],
    }


@router.get("/history")
def list_broadcasts(
    user: User = Depends(require_roles("secretaire_general", "secretaire_general_adjoint", "directeur_technique", "directeur_technique_adjoint", "president", "vice_president", "entraineur", "coach_national", "observateur")),
    db: Session = Depends(get_db),
):
    items = db.query(MessageBroadcast).order_by(MessageBroadcast.created_at.desc()).limit(50).all()
    return [
        {
            "id": b.id,
            "subject": b.subject,
            "body": b.body,
            "channel": b.channel,
            "target_audience": b.target_audience,
            "filter_value": b.filter_value,
            "recipient_count": b.recipient_count,
            "created_at": b.created_at.isoformat() if b.created_at else None,
        }
        for b in items
    ]


@router.get("/outbox")
def list_notification_outbox(
    channel: Optional[str] = None,
    limit: int = 40,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(NotificationLog)
    # Dancers only see notifications sent to their own email or phone
    if user.role == "danseur":
        addrs = [a for a in (user.email, user.phone, user.profile.email if user.profile else None, user.profile.whatsapp_number if user.profile else None) if a]
        if not addrs:
            return []
        query = query.filter(NotificationLog.recipient_address.in_(addrs))
    if channel:
        query = query.filter(NotificationLog.channel == channel)
    logs = query.order_by(NotificationLog.created_at.desc()).limit(min(limit, 100)).all()
    is_write = user.access_mode != "read_only"
    is_top = user.role in ("president", "vice_president")
    can_val_lic = is_write and (is_top or bool(user.can_validate_licenses))
    can_val_step2 = is_write and (is_top or (user.role in ("secretaire_general", "directeur_technique") and bool(user.validator_approved)))
    can_val_cards = is_write and (is_top or bool(user.can_validate_member_cards) or (user.role in ("secretaire_general", "directeur_technique") and bool(user.validator_approved)))

    # Preload related license applications, accounts, service cards & event registrations referenced in outbox
    lic_ids, acc_ids, card_pids, ev_reg_ids = set(), set(), set(), set()
    for lg in logs:
        rel = lg.related_entity or ""
        if rel.startswith("license:") and rel.split(":", 1)[1].isdigit():
            lic_ids.add(int(rel.split(":", 1)[1]))
        elif rel.startswith("account:") and rel.split(":", 1)[1].isdigit():
            acc_ids.add(int(rel.split(":", 1)[1]))
        elif rel.startswith("member_card:") and rel.split(":", 1)[1].isdigit():
            card_pids.add(int(rel.split(":", 1)[1]))
        elif rel.startswith("event_reg:") and rel.split(":", 1)[1].isdigit():
            ev_reg_ids.add(int(rel.split(":", 1)[1]))

    lic_map = {}
    if lic_ids:
        for a in (
            db.query(LicenseApplication)
            .options(joinedload(LicenseApplication.profile))
            .filter(LicenseApplication.id.in_(lic_ids))
            .all()
        ):
            lic_map[a.id] = a

    acc_map = {}
    if acc_ids:
        for u in (
            db.query(User)
            .options(joinedload(User.profile))
            .filter(User.id.in_(acc_ids))
            .all()
        ):
            acc_map[u.id] = u

    card_map = {}
    if card_pids:
        for p in (
            db.query(MemberProfile)
            .options(joinedload(MemberProfile.user))
            .filter(MemberProfile.id.in_(card_pids))
            .all()
        ):
            card_map[p.id] = p

    ev_reg_map = {}
    if ev_reg_ids:
        for r in (
            db.query(EventRegistration)
            .options(joinedload(EventRegistration.profile), joinedload(EventRegistration.event))
            .filter(EventRegistration.id.in_(ev_reg_ids))
            .all()
        ):
            ev_reg_map[r.id] = r

    is_sg_level = user.role in ("secretaire_general", "secretaire_general_adjoint")
    is_dtn = user.role == "directeur_technique" and bool(user.validator_approved)
    is_league_pres = user.role == "president_ligue"
    is_sys_admin = user.role == "admin_systeme"
    can_val_event_reg = is_write and (
        bool(getattr(user, "is_admin", False))
        or user.role in ("president", "vice_president")
        or (user.role in ("secretaire_general", "directeur_technique") and bool(user.validator_approved))
    )

    result = []
    for lg in logs:
        action_ctx = None
        rel = lg.related_entity or ""
        if rel.startswith("license:") and rel.split(":", 1)[1].isdigit():
            app = lic_map.get(int(rel.split(":", 1)[1]))
            if app:
                m_name = f"{app.profile.first_name} {app.profile.last_name}".strip() if app.profile else f"Dossier #{app.id}"
                if app.status in ("pending_step1", "pending_coach", "pending_dt") and can_val_lic:
                    action_ctx = {
                        "type": "license_step1",
                        "target_id": app.id,
                        "profile_id": app.profile_id,
                        "status": app.status,
                        "member_name": m_name,
                        "label": "Validation Licence (Étape 1)",
                    }
                elif app.status in ("pending_step2", "pending_president", "pending_sg") and can_val_step2:
                    action_ctx = {
                        "type": "license_step2",
                        "target_id": app.id,
                        "profile_id": app.profile_id,
                        "status": app.status,
                        "member_name": m_name,
                        "label": "Validation Licence (Étape 2 — Nationale)",
                    }
        elif rel.startswith("member_card:") and rel.split(":", 1)[1].isdigit():
            prof = card_map.get(int(rel.split(":", 1)[1]))
            if prof and prof.user and prof.card_validation_status not in ("approved", "rejected", "revoked", "none"):
                m_name = f"{prof.first_name} {prof.last_name}".strip()
                c_st = prof.card_validation_status
                if c_st == "pending_card_step1" and (is_sg_level or is_dtn or is_league_pres or is_top or can_val_cards):
                    action_ctx = {
                        "type": "member_card_step1",
                        "target_id": prof.id,
                        "profile_id": prof.id,
                        "status": c_st,
                        "member_name": m_name,
                        "label": "Carte de Service — 1ère Validation",
                    }
                elif c_st in ("pending_card_step2", "pending_presidency") and (is_top or is_sg_level or can_val_cards):
                    action_ctx = {
                        "type": "member_card_step2",
                        "target_id": prof.id,
                        "profile_id": prof.id,
                        "status": c_st,
                        "member_name": m_name,
                        "label": "Carte de Service — 2ème Validation / Présidence",
                    }
                elif c_st == "pending_admin_systeme" and is_sys_admin:
                    action_ctx = {
                        "type": "member_card_presidency",
                        "target_id": prof.id,
                        "profile_id": prof.id,
                        "status": c_st,
                        "member_name": m_name,
                        "label": "Validation Admin Système (Carte de Service Présidence)",
                    }
        elif rel.startswith("account:") and rel.split(":", 1)[1].isdigit():
            target_u = acc_map.get(int(rel.split(":", 1)[1]))
            if target_u and target_u.account_status == "pending_approval" and (is_top or is_sg_level or is_dtn or is_league_pres or can_val_cards):
                m_name = f"{target_u.profile.first_name} {target_u.profile.last_name}".strip() if target_u.profile else (target_u.email or target_u.phone)
                c_st = target_u.profile.card_validation_status if target_u.profile else "pending_presidency"
                if c_st == "pending_card_step1" and (is_sg_level or is_dtn or is_league_pres) and not is_top:
                    action_ctx = {
                        "type": "member_card_step1",
                        "target_id": target_u.profile.id,
                        "profile_id": target_u.profile.id,
                        "status": c_st,
                        "member_name": m_name,
                        "label": "Carte de Service — 1ère Validation",
                    }
                elif is_top or is_sys_admin:
                    action_ctx = {
                        "type": "official_account",
                        "target_id": target_u.id,
                        "profile_id": target_u.profile.id if target_u.profile else None,
                        "requested_role": target_u.requested_role or target_u.role,
                        "status": target_u.account_status,
                        "member_name": m_name,
                        "label": f"Validation Compte & Carte de Service ({target_u.requested_role or target_u.role})",
                    }
        elif rel.startswith("event_reg:") and rel.split(":", 1)[1].isdigit():
            reg = ev_reg_map.get(int(rel.split(":", 1)[1]))
            if reg and reg.status == "en_attente" and can_val_event_reg:
                m_name = f"{reg.profile.first_name} {reg.profile.last_name}".strip() if reg.profile else f"Inscription #{reg.id}"
                ev_title = reg.event.title if reg.event else "Compétition"
                action_ctx = {
                    "type": "event_reg",
                    "target_id": reg.id,
                    "event_id": reg.event_id,
                    "status": reg.status,
                    "member_name": m_name,
                    "event_title": ev_title,
                    "label": f"Validation Compétition — {ev_title}",
                }

        result.append({
            "id": lg.id,
            "channel": lg.channel,
            "recipient_name": lg.recipient_name,
            "recipient_address": lg.recipient_address,
            "subject": lg.subject,
            "body": lg.body,
            "whatsapp_link": lg.whatsapp_link,
            "action_url": lg.action_url,
            "status": lg.status,
            "related_entity": lg.related_entity,
            "action_context": action_ctx,
            "created_at": lg.created_at.isoformat() if lg.created_at else None,
        })
    return result
