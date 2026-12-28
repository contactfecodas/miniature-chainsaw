from typing import List, Optional

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session, joinedload

from backend.database import get_db
from backend.models import (
    AuditLog,
    Discipline,
    EventRegistration,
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
    return [
        {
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
            "created_at": lg.created_at.isoformat() if lg.created_at else None,
        }
        for lg in logs
    ]
