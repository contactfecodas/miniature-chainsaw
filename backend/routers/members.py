import csv
import io
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy.orm import Session, joinedload

from backend.database import get_db
from backend.models import AuditLog, Club, Discipline, EventRegistration, LicenseApplication, MemberProfile, Payment, User
from backend.schemas import (
    AdminToggleRequest,
    BanUserRequest,
    ClubCreateRequest,
    MemberRightsUpdateRequest,
    ProfileUpdateRequest,
    UserRoleUpdateRequest,
    ValidatorApprovalRequest,
)
from backend.security import (
    decrypt_text,
    encrypt_text,
    get_current_user,
    mask_id_number,
    normalize_email,
    normalize_phone,
    require_admin,
    require_roles,
    require_write_access,
)
from backend.services.notifications import notify_member
from backend.services.numbering import ensure_official_matricule
from backend.services.storage import (
    load_encrypted_id_document,
    save_compressed_image,
    save_encrypted_id_document,
)

router = APIRouter(prefix="/api/members", tags=["Profils & Membres"])

DEFAULT_LEAGUES = [
    "Ligue de Kinshasa",
    "Ligue de Lubumbashi (Haut-Katanga)",
    "Ligue de Goma (Nord-Kivu)",
    "Ligue de Bukavu (Sud-Kivu)",
    "Ligue de Kisangani (Tshopo)",
    "Ligue de Matadi (Kongo-Central)",
    "Ligue de Mbuji-Mayi (Kasaï-Oriental)",
    "Ligue de Kolwezi (Lualaba)",
]

CATEGORY_TAXONOMY = {
    "danseur": {
        "label": "Danseurs / Athlètes / Artistes",
        "sub_categories": ["Athlète", "Artiste", "Artiste Danseur", "Solo", "Couple / Duo", "Équipe / Crew"],
    },
    "staff_technique": {
        "label": "Staff Technique, Officiels & Ligues",
        "sub_categories": [
            "Directeur Technique National",
            "Directeur Technique Adjoint",
            "Directeur Technique de la Ligue",
            "Président de la Ligue",
            "Secrétaire de la Ligue",
            "Trésorier de la Ligue",
            "Coach National",
            "Coach",
            "Coach Adjoint",
            "Entraîneur",
            "Juge",
            "Arbitre",
            "Interprète",
        ],
    },
    "staff_medical": {
        "label": "Staff Médical",
        "sub_categories": [
            "Médecin fédéral",
            "Médecin du sport",
            "Kinésithérapeute",
            "Infirmier / Secouriste",
            "Préparateur physique",
            "Psychologue du sport",
            "Nutritionniste",
        ],
    },
    "direction": {
        "label": "Direction / Bureau Exécutif",
        "sub_categories": [
            "Président",
            "Vice-Président",
            "Secrétaire Général",
            "Secrétaire Général Adjoint",
            "Trésorier",
            "Responsable de commission",
            "Représentant permanent",
            "Membre du comité",
        ],
    },
}

VALID_ROLES = (
    "danseur",
    "entraineur",
    "coach_national",
    "coach_adjoint",
    "president_ligue",
    "secretaire_ligue",
    "dt_ligue",
    "directeur_technique",
    "directeur_technique_adjoint",
    "secretaire_general",
    "secretaire_general_adjoint",
    "tresorier",
    "president",
    "vice_president",
    "admin_systeme",
    "staff_technique",
    "staff_medical",
    "juge",
    "interprete",
    "observateur",
)


def serialize_profile(p: MemberProfile, include_full_id: bool = False) -> dict:
    plain_id = decrypt_text(p.id_doc_number_encrypted)
    return {
        "id": p.id,
        "user_id": p.user_id,
        "role": p.user.role if p.user else None,
        "is_admin": bool(p.user.is_admin) if p.user else False,
        "requested_role": p.user.requested_role if p.user else None,
        "account_status": p.user.account_status if p.user else "active",
        "access_mode": p.user.access_mode if p.user else "read_write",
        "members_file_write": bool(p.user and p.user.access_mode != "read_only" and p.user.role in ("president", "vice_president", "secretaire_general")),
        "validator_approved": bool(p.user.validator_approved or p.user.role in ("president", "vice_president")) if p.user else False,
        "can_validate_licenses": bool(p.user.can_validate_licenses or p.user.role in ("president", "vice_president")) if p.user else False,
        "can_validate_member_cards": bool(p.user.can_validate_member_cards or p.user.role in ("president", "vice_president")) if p.user else False,
        "validator_approved_at": p.user.validator_approved_at.isoformat() if (p.user and p.user.validator_approved_at) else None,
        "is_active": p.user.is_active if p.user else True,
        "profile_category": p.profile_category,
        "sub_category": p.sub_category,
        "photo_url": f"/api/uploads/{p.photo_path}" if p.photo_path else None,
        "last_name": p.last_name,
        "first_name": p.first_name,
        "athlete_nickname": p.athlete_nickname,
        "full_name": f"{p.first_name} {p.last_name}".strip(),
        "gender": p.gender,
        "birth_date": p.birth_date.isoformat() if p.birth_date else None,
        "birth_city": p.birth_city,
        "nationality": p.nationality,
        "id_doc_type": p.id_doc_type,
        "id_doc_number": plain_id if include_full_id else mask_id_number(plain_id),
        "has_id_scan": bool(p.id_doc_file_path),
        "residence_city": p.residence_city,
        "physical_address": p.physical_address,
        "email": p.email or (p.user.email if p.user else None),
        "phone_primary": p.phone_primary or (p.user.phone if p.user else None),
        "whatsapp_number": p.whatsapp_number,
        "notification_channel": p.notification_channel,
        "facebook_handle": p.facebook_handle,
        "tiktok_handle": p.tiktok_handle,
        "instagram_handle": p.instagram_handle,
        "club_id": p.club_id,
        "club_name": p.club.name if p.club else None,
        "disciplines": [{"id": d.id, "code": d.code, "name": d.name} for d in (p.disciplines or [])],
        "discipline_ids": [d.id for d in (p.disciplines or [])],
        "level": p.level,
        "national_ranking": p.national_ranking,
        "ranking_year": p.ranking_year,
        "international_selection": p.international_selection,
        "wdsf_license_id": p.wdsf_license_id,
        "request_national_license": p.request_national_license,
        "request_international_license": p.request_international_license,
        "league_name": p.league_name,
        "federation_function": p.federation_function,
        "attachment_region": p.attachment_region,
        "qualifications": p.qualifications,
        "license_number": p.license_number,
        "official_matricule": p.official_matricule,
        "license_status": p.license_status,
        "card_validation_status": p.card_validation_status,
        "card_visible": (p.card_validation_status == "approved" and p.license_status == "approved") if p.profile_category != "danseur" else (p.license_status == "approved"),
        "license_valid_until": p.license_valid_until.isoformat() if p.license_valid_until else None,
        "managed_club_id": p.user.managed_club_id if p.user else None,
        "managed_discipline_id": p.user.managed_discipline_id if p.user else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


@router.get("/catalog")
def get_catalog(db: Session = Depends(get_db)):
    clubs = db.query(Club).order_by(Club.is_federation_direct.desc(), Club.name.asc()).all()
    disciplines = db.query(Discipline).filter(Discipline.is_active == True).order_by(Discipline.name.asc()).all()
    return {
        "categories": CATEGORY_TAXONOMY,
        "roles": list(VALID_ROLES),
        "leagues": DEFAULT_LEAGUES,
        "levels": ["Débutant", "Intermédiaire", "Avancé", "Élite / National", "International"],
        "clubs": [
            {
                "id": c.id,
                "name": c.name,
                "city": c.city,
                "region": c.region,
                "is_federation_direct": c.is_federation_direct,
            }
            for c in clubs
        ],
        "disciplines": [
            {"id": d.id, "code": d.code, "name": d.name, "category": d.category, "description": d.description}
            for d in disciplines
        ],
    }


@router.post("/clubs")
def create_club(
    payload: ClubCreateRequest,
    user: User = Depends(require_roles("secretaire_general", "directeur_technique", "president", "vice_president", write_required=True)),
    db: Session = Depends(get_db),
):
    if db.query(Club).filter(Club.name == payload.name.strip()).first():
        raise HTTPException(status_code=409, detail="Ce club existe déjà.")
    club = Club(
        name=payload.name.strip(),
        city=payload.city.strip(),
        region=payload.region.strip(),
        is_federation_direct=payload.is_federation_direct,
        contact_email=normalize_email(payload.contact_email),
        contact_phone=normalize_phone(payload.contact_phone),
    )
    db.add(club)
    db.commit()
    db.refresh(club)
    return {"id": club.id, "name": club.name, "city": club.city, "region": club.region}


@router.get("/me")
def get_my_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.disciplines), joinedload(MemberProfile.club), joinedload(MemberProfile.user))
        .filter(MemberProfile.user_id == user.id)
        .first()
    )
    if not profile:
        raise HTTPException(status_code=404, detail="Profil introuvable.")
    return serialize_profile(profile, include_full_id=True)


@router.put("/me")
def update_my_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_write_access(user)
    profile = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.disciplines), joinedload(MemberProfile.club))
        .filter(MemberProfile.user_id == user.id)
        .first()
    )
    if not profile:
        raise HTTPException(status_code=404, detail="Profil introuvable.")

    data = payload.model_dump(exclude_unset=True)

    # Validate email/phone non-emptiness together
    new_email = normalize_email(data["email"]) if "email" in data else user.email
    new_phone = normalize_phone(data["phone_primary"]) if "phone_primary" in data else user.phone
    if not new_email and not new_phone:
        raise HTTPException(status_code=400, detail="Vous devez conserver au moins un email ou un numéro de téléphone.")

    if "email" in data and new_email and new_email != user.email:
        if db.query(User).filter(User.email == new_email, User.id != user.id).first():
            raise HTTPException(status_code=409, detail="Cette adresse email est déjà utilisée par un autre compte.")
        user.email = new_email
    if "phone_primary" in data and new_phone and new_phone != user.phone:
        if db.query(User).filter(User.phone == new_phone, User.id != user.id).first():
            raise HTTPException(status_code=409, detail="Ce numéro de téléphone est déjà utilisé par un autre compte.")
        user.phone = new_phone

    if "discipline_ids" in data and data["discipline_ids"] is not None:
        discs = db.query(Discipline).filter(Discipline.id.in_(data["discipline_ids"])).all()
        profile.disciplines = discs

    if "id_doc_number" in data:
        profile.id_doc_number_encrypted = encrypt_text(data["id_doc_number"].strip() if data["id_doc_number"] else None)

    simple_fields = (
        "profile_category", "sub_category", "last_name", "first_name", "athlete_nickname", "gender", "birth_date",
        "birth_city", "nationality", "id_doc_type", "residence_city", "physical_address",
        "notification_channel", "facebook_handle", "tiktok_handle", "instagram_handle",
        "club_id", "level", "national_ranking", "ranking_year", "international_selection",
        "wdsf_license_id", "request_national_license", "request_international_license",
        "league_name", "federation_function", "attachment_region", "qualifications",
    )
    for field in simple_fields:
        if field in data:
            setattr(profile, field, data[field])

    if "email" in data:
        profile.email = new_email
    if "phone_primary" in data:
        profile.phone_primary = new_phone
    if "whatsapp_number" in data:
        profile.whatsapp_number = normalize_phone(data["whatsapp_number"])

    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=f"{profile.first_name} {profile.last_name}",
        actor_role=user.role,
        action="PROFILE_UPDATED",
        target_type="member_profile",
        target_id=str(profile.id),
        details="Mise à jour du dossier personnel / sportif.",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    db.refresh(profile)
    return serialize_profile(profile, include_full_id=True)


@router.post("/me/photo")
async def upload_profile_photo(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_write_access(user)
    raw = await file.read()
    if len(raw) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Photo trop volumineuse (max 8 Mo).")
    filename = save_compressed_image(raw, prefix=f"photo_u{user.id}", max_size=(600, 600), quality=82)
    profile = db.query(MemberProfile).filter(MemberProfile.user_id == user.id).first()
    profile.photo_path = filename
    db.commit()
    return {"photo_url": f"/api/uploads/{filename}", "filename": filename}


@router.post("/me/id-document")
async def upload_id_document(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_write_access(user)
    raw = await file.read()
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Document trop volumineux (max 10 Mo).")
    enc_name, final_mime = save_encrypted_id_document(raw, file.content_type or "image/jpeg", prefix=f"id_u{user.id}")
    profile = db.query(MemberProfile).filter(MemberProfile.user_id == user.id).first()
    profile.id_doc_file_path = enc_name
    profile.id_doc_mime = final_mime
    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=f"{profile.first_name} {profile.last_name}",
        actor_role=user.role,
        action="ID_DOCUMENT_UPLOADED_ENCRYPTED",
        target_type="member_profile",
        target_id=str(profile.id),
        details="Pièce d'identité téléversée et chiffrée au repos (AES/Fernet).",
    ))
    db.commit()
    return {"has_id_scan": True, "encrypted": True}


def _apply_member_visibility_scope(query, user: User):
    """
    Strict dossier visibility matrix:
    - danseur: ONLY their own dossier
    - entraineur / coach_national / coach_adjoint / directeur_technique / directeur_technique_adjoint / staff_medical:
        ALL athletes/dancers (profile_category == 'danseur') + their own dossier
    - secretaire_general / secretaire_general_adjoint (SG/CG) / tresorier / observateur / interprete:
        ALL dossiers EXCEPT President & Vice-President (Direction top leadership)
    - president / vice_president (Directeur):
        ALL dossiers of everyone
    """
    if getattr(user, "is_admin", False) or user.role in ("president", "vice_president", "admin_systeme"):
        return query

    if user.role == "danseur" and not (user.can_validate_licenses or user.can_validate_member_cards):
        return query.filter(MemberProfile.user_id == user.id)

    if user.role == "danseur" and (user.can_validate_licenses or user.can_validate_member_cards):
        my_league = user.profile.league_name if user.profile else None
        if my_league:
            return query.filter(
                ((MemberProfile.league_name == my_league) & (MemberProfile.profile_category != "direction"))
                | (MemberProfile.user_id == user.id)
            )
        return query.filter((MemberProfile.profile_category != "direction") | (MemberProfile.user_id == user.id))

    if user.role in ("president_ligue", "secretaire_ligue", "dt_ligue"):
        my_league = user.profile.league_name if user.profile else None
        if my_league:
            return query.filter(
                ((MemberProfile.league_name == my_league) & (MemberProfile.profile_category != "direction"))
                | (MemberProfile.user_id == user.id)
            )
        return query.filter(
            (MemberProfile.profile_category == "danseur") | (MemberProfile.user_id == user.id)
        )

    if user.role in (
        "entraineur", "coach_national", "coach_adjoint",
        "staff_technique", "staff_medical", "juge",
    ):
        return query.filter(
            (MemberProfile.profile_category == "danseur") | (MemberProfile.user_id == user.id)
        )

    if user.role in (
        "secretaire_general", "secretaire_general_adjoint",
        "directeur_technique", "directeur_technique_adjoint",
        "tresorier", "observateur", "interprete",
    ):
        # Can see athletes, DT, coaches, medical, assistants, service cards — NEVER President or Vice-President
        return query.join(User, MemberProfile.user_id == User.id).filter(
            ~User.role.in_(["president", "vice_president"])
        )

    # president & vice_president see everyone
    return query


def _can_view_profile(user: User, target: MemberProfile) -> bool:
    if target.user_id == user.id:
        return True
    if getattr(user, "is_admin", False) or user.role in ("president", "vice_president", "admin_systeme"):
        return True
    if user.role == "danseur":
        if user.can_validate_licenses or user.can_validate_member_cards:
            if target.profile_category == "direction":
                return False
            my_league = user.profile.league_name if user.profile else None
            return (not my_league) or (target.league_name == my_league)
        return False
    target_role = target.user.role if target.user else "danseur"
    if user.role in ("secretaire_general", "secretaire_general_adjoint", "directeur_technique", "directeur_technique_adjoint", "tresorier", "observateur", "interprete"):
        return target_role not in ("president", "vice_president")
    if user.role in ("president_ligue", "secretaire_ligue", "dt_ligue"):
        my_league = user.profile.league_name if user.profile else None
        if target.profile_category == "direction":
            return False
        return (not my_league) or (target.league_name == my_league)
    if user.role in ("entraineur", "coach_national", "coach_adjoint", "directeur_technique", "directeur_technique_adjoint", "staff_medical"):
        return target.profile_category == "danseur"
    return False


@router.get("")
def list_members(
    category: Optional[str] = None,
    club_id: Optional[int] = None,
    discipline_id: Optional[int] = None,
    city: Optional[str] = None,
    license_status: Optional[str] = None,
    q: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.disciplines), joinedload(MemberProfile.club), joinedload(MemberProfile.user))
    )
    query = _apply_member_visibility_scope(query, user)

    if category:
        query = query.filter(MemberProfile.profile_category == category)
    if club_id:
        query = query.filter(MemberProfile.club_id == club_id)
    if discipline_id:
        query = query.filter(MemberProfile.disciplines.any(Discipline.id == discipline_id))
    if city:
        query = query.filter(MemberProfile.residence_city.ilike(f"%{city.strip()}%"))
    if license_status:
        query = query.filter(MemberProfile.license_status == license_status)

    profiles = query.order_by(MemberProfile.last_name.asc(), MemberProfile.first_name.asc()).all()
    if q:
        ql = q.strip().lower()
        profiles = [
            p for p in profiles
            if ql in f"{p.first_name} {p.last_name} {p.athlete_nickname or ''} {p.email or ''} {p.phone_primary or ''} {p.license_number or ''} {p.official_matricule or ''}".lower()
        ]

    can_see_full_id = user.role in (
        "president", "vice_president", "secretaire_general", "secretaire_general_adjoint",
        "directeur_technique", "directeur_technique_adjoint",
    )
    return [serialize_profile(p, include_full_id=can_see_full_id) for p in profiles]


@router.get("/rights")
def list_member_rights_file(
    q: Optional[str] = None,
    role: Optional[str] = None,
    admin: User = Depends(require_roles("president", "vice_president")),
    db: Session = Depends(get_db),
):
    """Dedicated Rights & Habilitations File for President and Vice-President only."""
    profiles = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.user), joinedload(MemberProfile.club), joinedload(MemberProfile.disciplines))
        .order_by(MemberProfile.last_name.asc(), MemberProfile.first_name.asc())
        .all()
    )
    items = []
    for p in profiles:
        u = p.user
        if not u:
            continue
        if role and u.role != role:
            continue
        full_name = f"{p.first_name} {p.last_name}".strip()
        if q and q.strip().lower() not in f"{full_name} {u.email or ''} {u.phone or ''} {p.league_name or ''} {p.federation_function or ''} {u.role}".lower():
            continue
        is_top = u.role in ("president", "vice_president")
        items.append({
            "user_id": u.id,
            "profile_id": p.id,
            "full_name": full_name,
            "email": u.email,
            "phone": u.phone,
            "profile_category": p.profile_category,
            "function": (p.federation_function or p.sub_category or u.role.replace("_", " ").title()).replace("(Compte Privilégié)", "").strip(),
            "league_name": p.league_name,
            "club_name": p.club.name if p.club else None,
            "role": u.role,
            "is_admin": bool(u.is_admin),
            "requested_role": u.requested_role,
            "account_status": u.account_status,
            "access_mode": u.access_mode,
            "members_file_write": (u.access_mode != "read_only") and (u.role in ("president", "vice_president", "secretaire_general")),
            "can_validate_licenses": True if is_top else bool(u.can_validate_licenses),
            "can_validate_member_cards": True if is_top else bool(u.can_validate_member_cards),
            "validator_approved": True if is_top else bool(u.validator_approved),
            "is_active": u.is_active,
            "official_matricule": p.official_matricule,
            "license_number": p.license_number,
            "license_status": p.license_status,
            "card_validation_status": p.card_validation_status,
        })
    return items


@router.get("/rights/export/excel")
def export_rights_file_excel(
    admin: User = Depends(require_roles("president", "vice_president")),
    db: Session = Depends(get_db),
):
    """Exports the official Rights & Validation Matrix Excel file for President / Vice-President."""
    items = list_member_rights_file(admin=admin, db=db)
    wb = Workbook()
    ws = wb.active
    ws.title = "Fichier_Droits_FECODAS"
    headers = [
        "ID", "Nom & Prénom", "Email / Tél", "Catégorie", "Fonction", "Ligue",
        "Rôle", "Écriture Fichier Membres (Prés/VP/SG)",
        "Validation / Invalidation Licences", "Validation / Invalidation Cartes Membre",
        "Statut Compte", "Matricule / Licence",
    ]
    ws.append(headers)
    header_fill = PatternFill(start_color="0A2463", end_color="0A2463", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
    for it in items:
        ws.append([
            it["user_id"],
            it["full_name"],
            it["email"] or it["phone"] or "—",
            it["profile_category"],
            it["function"],
            it["league_name"] or "National",
            it["role"],
            "ÉCRITURE AUTORISÉE" if it["members_file_write"] else "LECTURE SEULE",
            "OUI (Validateur Licences)" if it["can_validate_licenses"] else "NON",
            "OUI (Validateur Cartes)" if it["can_validate_member_cards"] else "NON",
            it["account_status"],
            it["official_matricule"] or it["license_number"] or "—",
        ])
    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="FECODAS_Fichier_Droits_Validations.xlsx"'},
    )


@router.put("/users/{user_id}/rights")
def update_member_rights(
    user_id: int,
    payload: MemberRightsUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("president", "vice_president", write_required=True)),
    db: Session = Depends(get_db),
):
    """President or Vice-President grants or revokes license validation and/or member card validation rights."""
    target = db.query(User).options(joinedload(User.profile)).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Membre introuvable.")

    if target.role in ("president", "vice_president") and target.id != admin.id:
        raise HTTPException(status_code=403, detail="Impossible de retirer les privilèges de la Présidence ou Vice-Présidence.")

    if payload.role is not None:
        if payload.role not in VALID_ROLES:
            raise HTTPException(status_code=400, detail="Rôle invalide.")
        target.role = payload.role
        target.requested_role = None
        target.account_status = "active"
    if payload.access_mode is not None:
        if payload.access_mode not in ("read_write", "read_only"):
            raise HTTPException(status_code=400, detail="Mode d'accès invalide.")
        target.access_mode = payload.access_mode
    if payload.is_active is not None:
        target.is_active = payload.is_active
    if payload.can_validate_licenses is not None:
        target.can_validate_licenses = bool(payload.can_validate_licenses)
    if payload.can_validate_member_cards is not None:
        target.can_validate_member_cards = bool(payload.can_validate_member_cards)
    if payload.league_name is not None and target.profile:
        target.profile.league_name = payload.league_name.strip() or None

    if target.role in ("president", "vice_president"):
        target.can_validate_licenses = True
        target.can_validate_member_cards = True
        target.validator_approved = True
    else:
        has_any_val = bool(target.can_validate_licenses or target.can_validate_member_cards or target.role == "secretaire_general")
        target.validator_approved = has_any_val
        target.validator_approved_by = admin.id if has_any_val else None
        target.validator_approved_at = datetime.now(timezone.utc) if has_any_val else None

    if target.profile and target.role != "danseur":
        ensure_official_matricule(db, target.profile)

    if target.profile:
        notify_member(
            db, target.profile,
            "[FECODAS] Mise à jour de vos droits de validation",
            (
                f"Bonjour {target.profile.first_name}, vos droits FECODAS ont été mis à jour par le {admin.role.replace('_', ' ')} :\n"
                f"- Validation / Invalidation Licences : {'OUI' if target.can_validate_licenses else 'NON'}\n"
                f"- Validation / Invalidation Cartes de Membre : {'OUI' if target.can_validate_member_cards else 'NON'}\n"
                f"- Accès Fichier Membres : {'Écriture autorisée' if target.role in ('president', 'vice_president', 'secretaire_general') else 'Lecture seule'}"
            ),
            related_entity=f"rights:{target.id}",
        )

    db.add(AuditLog(
        actor_user_id=admin.id,
        actor_name=f"{admin.profile.first_name} {admin.profile.last_name}" if admin.profile else admin.role,
        actor_role=admin.role,
        action="MEMBER_RIGHTS_UPDATED",
        target_type="user",
        target_id=str(target.id),
        details=(
            f"Droits mis à jour pour user#{target.id} ({target.role}) : "
            f"valider_licences={target.can_validate_licenses}, valider_cartes={target.can_validate_member_cards}, "
            f"access_mode={target.access_mode}. {payload.comment or ''}"
        ).strip(),
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {
        "user_id": target.id,
        "role": target.role,
        "access_mode": target.access_mode,
        "members_file_write": (target.access_mode != "read_only") and (target.role in ("president", "vice_president", "secretaire_general")),
        "can_validate_licenses": target.can_validate_licenses,
        "can_validate_member_cards": target.can_validate_member_cards,
        "validator_approved": target.validator_approved,
    }


@router.post("/users/{user_id}/admin")
def set_user_admin_status(
    user_id: int,
    payload: AdminToggleRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """STRICTLY Admin-only: promote a member to Admin or revoke Admin privileges."""
    target = db.query(User).options(joinedload(User.profile)).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    if target.id == admin.id and not payload.is_admin:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas vous retirer votre propre statut Administrateur.")

    target.is_admin = bool(payload.is_admin)
    if target.is_admin:
        target.validator_approved = True
        target.can_validate_licenses = True
        target.can_validate_member_cards = True
        target.access_mode = "read_write"

    t_name = f"{target.profile.first_name} {target.profile.last_name}".strip() if target.profile else (target.email or target.phone)
    db.add(AuditLog(
        actor_user_id=admin.id,
        actor_name=f"{admin.profile.first_name} {admin.profile.last_name}" if admin.profile else "Admin",
        actor_role=admin.role,
        action="USER_ADMIN_PROMOTED" if target.is_admin else "USER_ADMIN_REVOKED",
        target_type="user",
        target_id=str(target.id),
        details=f"Statut Administrateur {'octroyé à' if target.is_admin else 'retiré à'} {t_name}.",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {"user_id": target.id, "is_admin": target.is_admin}


@router.post("/users/{user_id}/ban")
def ban_or_unban_user(
    user_id: int,
    payload: BanUserRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """STRICTLY Admin-only: ban or unban a member from accessing the application."""
    target = db.query(User).options(joinedload(User.profile)).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    if target.id == admin.id:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas vous bannir vous-même.")

    target.is_active = not payload.banned
    target.account_status = "banned" if payload.banned else "active"
    t_name = f"{target.profile.first_name} {target.profile.last_name}".strip() if target.profile else (target.email or target.phone)
    reason = (payload.reason or ("Compte banni par un Administrateur." if payload.banned else "Compte réactivé.")).strip()

    if target.profile:
        notify_member(
            db, target.profile,
            "[FECODAS] Compte suspendu / banni" if payload.banned else "[FECODAS] Votre compte a été réactivé",
            f"Bonjour {target.profile.first_name}, votre accès au portail FECODAS a été {'suspendu / banni' if payload.banned else 'réactivé'}. Motif : {reason}",
            related_entity=f"account:{target.id}",
        )

    db.add(AuditLog(
        actor_user_id=admin.id,
        actor_name=f"{admin.profile.first_name} {admin.profile.last_name}" if admin.profile else "Admin",
        actor_role=admin.role,
        action="USER_BANNED" if payload.banned else "USER_UNBANNED",
        target_type="user",
        target_id=str(target.id),
        details=f"{t_name} {'banni' if payload.banned else 'débanni'}. Motif : {reason}",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {"user_id": target.id, "is_active": target.is_active, "account_status": target.account_status}


@router.delete("/users/{user_id}")
def delete_user_account(
    user_id: int,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """STRICTLY Admin-only: permanently delete a member and their profile from the database."""
    target = db.query(User).options(joinedload(User.profile)).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    if target.id == admin.id:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas supprimer votre propre compte Administrateur.")

    t_name = f"{target.profile.first_name} {target.profile.last_name}".strip() if target.profile else (target.email or target.phone)
    if target.profile:
        pid = target.profile.id
        db.query(Payment).filter(Payment.profile_id == pid).delete(synchronize_session=False)
        db.query(EventRegistration).filter(EventRegistration.profile_id == pid).delete(synchronize_session=False)
        db.query(LicenseApplication).filter(LicenseApplication.profile_id == pid).delete(synchronize_session=False)
        db.delete(target.profile)
    db.delete(target)

    db.add(AuditLog(
        actor_user_id=admin.id,
        actor_name=f"{admin.profile.first_name} {admin.profile.last_name}" if admin.profile else "Admin",
        actor_role=admin.role,
        action="USER_DELETED",
        target_type="user",
        target_id=str(user_id),
        details=f"Compte et dossier de {t_name} (user#{user_id}) supprimés définitivement par un Administrateur.",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {"deleted": True, "user_id": user_id}


@router.get("/{profile_id}")
def get_member_dossier(
    profile_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.disciplines), joinedload(MemberProfile.club), joinedload(MemberProfile.user))
        .filter(MemberProfile.id == profile_id)
        .first()
    )
    if not profile:
        raise HTTPException(status_code=404, detail="Dossier membre introuvable.")
    if not _can_view_profile(user, profile):
        raise HTTPException(status_code=403, detail="Vous n'avez pas le droit de consulter ce dossier.")

    can_see_full_id = (profile.user_id == user.id) or (
        user.role in ("president", "vice_president", "secretaire_general", "secretaire_general_adjoint", "directeur_technique", "directeur_technique_adjoint")
    )
    return serialize_profile(profile, include_full_id=can_see_full_id)


@router.put("/{profile_id}")
def update_member_in_file(
    profile_id: int,
    payload: ProfileUpdateRequest,
    request: Request,
    editor: User = Depends(require_roles("president", "vice_president", "secretaire_general", write_required=True)),
    db: Session = Depends(get_db),
):
    """STRICTLY ONLY President, Vice-President, and Secretary General (SG) can edit records in the Members File."""
    profile = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.user), joinedload(MemberProfile.disciplines), joinedload(MemberProfile.club))
        .filter(MemberProfile.id == profile_id)
        .first()
    )
    if not profile:
        raise HTTPException(status_code=404, detail="Dossier membre introuvable.")
    if editor.role == "secretaire_general" and profile.user and profile.user.role in ("president", "vice_president"):
        raise HTTPException(status_code=403, detail="Le Secrétaire Général ne peut pas modifier les dossiers de la Présidence ou Vice-Présidence.")

    data = payload.model_dump(exclude_unset=True)
    for field in (
        "profile_category", "sub_category", "last_name", "first_name", "athlete_nickname",
        "gender", "birth_date", "birth_city", "nationality", "residence_city", "physical_address",
        "phone_primary", "whatsapp_number", "club_id", "level", "league_name",
        "federation_function", "attachment_region", "qualifications", "wdsf_license_id",
    ):
        if field in data:
            setattr(profile, field, data[field])

    if "discipline_ids" in data and data["discipline_ids"] is not None:
        discs = db.query(Discipline).filter(Discipline.id.in_(data["discipline_ids"])).all()
        profile.disciplines = discs

    db.add(AuditLog(
        actor_user_id=editor.id,
        actor_name=f"{editor.profile.first_name} {editor.profile.last_name}" if editor.profile else editor.role,
        actor_role=editor.role,
        action="MEMBERS_FILE_EDITED",
        target_type="member_profile",
        target_id=str(profile.id),
        details=f"Dossier membre #{profile.id} ({profile.first_name} {profile.last_name}) modifié dans le Fichier Membres.",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    db.refresh(profile)
    return serialize_profile(profile, include_full_id=True)


@router.get("/{profile_id}/id-document")
def download_encrypted_id_document(
    profile_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.user))
        .filter(MemberProfile.id == profile_id)
        .first()
    )
    if not profile or not profile.id_doc_file_path:
        raise HTTPException(status_code=404, detail="Pièce d'identité non fournie.")

    allowed = _can_view_profile(user, profile) and (
        (profile.user_id == user.id)
        or (
            user.role in (
                "president", "vice_president", "secretaire_general", "secretaire_general_adjoint",
                "directeur_technique", "directeur_technique_adjoint",
            )
        )
    )
    if not allowed:
        raise HTTPException(status_code=403, detail="Accès non autorisé à la pièce d'identité.")

    raw = load_encrypted_id_document(profile.id_doc_file_path)
    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=f"{user.profile.first_name} {user.profile.last_name}" if user.profile else (user.email or user.phone or "User"),
        actor_role=user.role,
        action="ID_DOCUMENT_VIEWED",
        target_type="member_profile",
        target_id=str(profile.id),
        details=f"Consultation de la pièce d'identité chiffrée de {profile.first_name} {profile.last_name}.",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return Response(content=raw, media_type=profile.id_doc_mime or "image/jpeg")


@router.put("/users/{user_id}/role")
def update_user_role(
    user_id: int,
    payload: UserRoleUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("president", "vice_president", write_required=True)),
    db: Session = Depends(get_db),
):
    if payload.role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Rôle invalide. Rôles autorisés : {', '.join(VALID_ROLES)}")
    if payload.access_mode not in ("read_write", "read_only"):
        raise HTTPException(status_code=400, detail="Mode d'accès invalide (read_write ou read_only).")

    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")

    old_role, old_mode = target.role, target.access_mode
    target.role = payload.role
    target.access_mode = payload.access_mode
    target.is_active = payload.is_active
    target.managed_club_id = payload.managed_club_id
    target.managed_discipline_id = payload.managed_discipline_id

    if payload.role in ("president", "vice_president"):
        target.validator_approved = True
        target.can_validate_licenses = True
        target.can_validate_member_cards = True
        target.validator_approved_by = admin.id
        target.validator_approved_at = datetime.now(timezone.utc)
    else:
        if payload.can_validate_licenses is not None:
            target.can_validate_licenses = payload.can_validate_licenses
        if payload.can_validate_member_cards is not None:
            target.can_validate_member_cards = payload.can_validate_member_cards
        if payload.validator_approved is not None:
            target.validator_approved = payload.validator_approved
            target.validator_approved_by = admin.id if payload.validator_approved else None
            target.validator_approved_at = datetime.now(timezone.utc) if payload.validator_approved else None
        elif payload.can_validate_licenses is not None or payload.can_validate_member_cards is not None:
            target.validator_approved = bool(target.can_validate_licenses or target.can_validate_member_cards)

    # Automatically assign incremental official matricule (FCD-MAT-XXXX) if promoted to an official role
    matricule = None
    if target.profile and payload.role != "danseur":
        if target.profile.profile_category == "danseur":
            target.profile.profile_category = (
                "staff_medical" if payload.role == "staff_medical"
                else ("direction" if payload.role in ("president", "vice_president", "secretaire_general", "secretaire_general_adjoint", "tresorier", "observateur") else "staff_technique")
            )
        matricule = ensure_official_matricule(db, target.profile)

    db.add(AuditLog(
        actor_user_id=admin.id,
        actor_name=f"{admin.profile.first_name} {admin.profile.last_name}" if admin.profile else "Président",
        actor_role=admin.role,
        action="RBAC_ROLE_UPDATED",
        target_type="user",
        target_id=str(target.id),
        details=f"Changement droits : {old_role} ({old_mode}) → {target.role} ({target.access_mode}), validateur_habilité={target.validator_approved}, matricule={matricule or '—'}, actif={target.is_active}.",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {
        "user_id": target.id,
        "role": target.role,
        "access_mode": target.access_mode,
        "validator_approved": target.validator_approved,
        "official_matricule": matricule,
        "is_active": target.is_active,
    }


@router.post("/users/{user_id}/approve-validator")
@router.post("/users/{user_id}/approve-account")
def approve_validator(
    user_id: int,
    payload: ValidatorApprovalRequest,
    request: Request,
    admin: User = Depends(require_roles("president", "vice_president", write_required=True)),
    db: Session = Depends(get_db),
):
    """President or Vice-President validates an official account (SG, DT, DT Adjoint, Coach National, Coach Adjoint, Interprète, Juge, Staff Médical, Trésorier, Staff Technique) and grants validator habilitation."""
    target = db.query(User).options(joinedload(User.profile)).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")

    if payload.approved:
        final_role = payload.role or target.requested_role or target.role
        if final_role not in VALID_ROLES:
            raise HTTPException(status_code=400, detail="Rôle invalide.")
        target.role = final_role
        target.requested_role = None
        target.account_status = "active"
        target.access_mode = payload.access_mode or target.access_mode or "read_write"
        # Default granular validation rights based on approved official role (can be toggled anytime by President/VP)
        default_val_lic = final_role in (
            "president", "vice_president", "secretaire_general",
            "directeur_technique", "directeur_technique_adjoint",
            "president_ligue", "dt_ligue", "coach_national",
        )
        default_val_cards = final_role in (
            "president", "vice_president", "secretaire_general", "directeur_technique", "president_ligue",
        )
        target.can_validate_licenses = payload.can_validate_licenses if payload.can_validate_licenses is not None else default_val_lic
        target.can_validate_member_cards = payload.can_validate_member_cards if payload.can_validate_member_cards is not None else default_val_cards
        target.validator_approved = True
        target.validator_approved_by = admin.id
        target.validator_approved_at = datetime.now(timezone.utc)
    else:
        target.validator_approved = False
        target.can_validate_licenses = False
        target.can_validate_member_cards = False
        target.validator_approved_by = None
        target.validator_approved_at = None
        if target.account_status == "pending_approval":
            target.account_status = "rejected"

    matricule = None
    if payload.approved and target.profile and target.role != "danseur":
        if target.profile.profile_category == "danseur":
            target.profile.profile_category = (
                "staff_medical" if target.role == "staff_medical"
                else ("direction" if target.role in ("president", "vice_president", "secretaire_general", "secretaire_general_adjoint", "tresorier", "observateur") else "staff_technique")
            )
        target.profile.license_status = "approved"
        target.profile.card_validation_status = "approved"
        target.profile.card_presidency_validated_by = admin.id
        target.profile.card_presidency_validated_at = datetime.now(timezone.utc)
        # Validity rule: President, Vice-President & SG National have NO expiration duration; all others = 1 year
        if target.role in ("president", "vice_president", "secretaire_general"):
            target.profile.license_valid_until = None
            if target.profile.profile_category == "direction":
                target.profile.club_id = None
                target.profile.residence_city = None
        else:
            target.profile.license_valid_until = date.today() + timedelta(days=365)
        matricule = ensure_official_matricule(db, target.profile)
    elif not payload.approved and target.profile:
        target.profile.card_validation_status = "rejected"
        target.profile.license_status = "rejected"

    if target.profile:
        can_validate_step1 = target.role in ("directeur_technique", "directeur_technique_adjoint", "coach_national")
        msg = (
            f"Bonjour {target.profile.first_name}, votre compte officiel FECODAS ({target.role.replace('_', ' ')}) a été VALIDÉ et ACTIVÉ par le {admin.role.replace('_', ' ')} !"
            f"{' Matricule officiel attribué : ' + matricule + '.' if matricule else ''}"
            f"{' Vous pouvez désormais effectuer la 1ère validation des demandes de licence des danseurs/athlètes.' if can_validate_step1 else ' Votre accès officiel est désormais actif.'}"
            if payload.approved
            else f"Bonjour {target.profile.first_name}, votre demande / habilitation officielle FECODAS n'a pas été validée par la Présidence. {payload.comment or ''}"
        )
        notify_member(
            db, target.profile,
            "[FECODAS] Confirmation de création & validation de votre compte officiel" if payload.approved else "[FECODAS] Statut de votre habilitation officielle",
            msg,
            related_entity=f"validator:{target.id}",
        )

    db.add(AuditLog(
        actor_user_id=admin.id,
        actor_name=f"{admin.profile.first_name} {admin.profile.last_name}" if admin.profile else "Président",
        actor_role=admin.role,
        action="OFFICIAL_ACCOUNT_APPROVED" if payload.approved else "VALIDATOR_REVOKED",
        target_type="user",
        target_id=str(target.id),
        details=f"Validation compte officiel={payload.approved}, rôle={target.role}, matricule={matricule or '—'}. Note : {payload.comment or '—'}",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {
        "user_id": target.id,
        "role": target.role,
        "account_status": target.account_status,
        "validator_approved": target.validator_approved,
        "official_matricule": matricule,
    }


MEMBER_EXPORT_HEADERS = [
    "ID", "N° Licence Athlète", "N° Matricule Officiel", "Statut Licence", "Validité",
    "Catégorie", "Sous-catégorie", "Rôle RBAC", "Droits", "Validateur Habilité (Prés/VP)",
    "Nom", "Prénom(s)", "Surnom Athlète", "Sexe", "Date Naissance", "Ville Naissance",
    "Nationalité", "Type Pièce ID", "N° Pièce ID", "Scan ID fourni",
    "Ville Résidence", "Adresse Physique", "Email", "Téléphone", "WhatsApp", "Canal Réponse",
    "Facebook", "TikTok", "Instagram",
    "Club / Groupe", "Discipline(s)", "Niveau", "Classement National", "Année Classement",
    "Sélection Internationale", "ID WDSF", "Licence Nationale", "Licence Internationale WDSF",
    "Ligue", "Fonction Fédérale", "Région Rattachement", "Qualifications / Diplômes", "Dernière MAJ",
]


def _profile_to_export_row(p: MemberProfile, full_id: bool) -> list:
    plain_id = decrypt_text(p.id_doc_number_encrypted)
    id_val = plain_id if full_id else mask_id_number(plain_id)
    u = p.user
    val_ok = bool(u and (u.validator_approved or u.role in ("president", "vice_president")))
    return [
        p.id,
        p.license_number or "",
        p.official_matricule or "",
        p.license_status or "",
        p.license_valid_until.isoformat() if p.license_valid_until else "",
        p.profile_category or "",
        p.sub_category or "",
        u.role if u else "",
        u.access_mode if u else "",
        "Oui" if val_ok else "Non",
        p.last_name or "",
        p.first_name or "",
        p.athlete_nickname or "",
        p.gender or "",
        p.birth_date.isoformat() if p.birth_date else "",
        p.birth_city or "",
        p.nationality or "",
        p.id_doc_type or "",
        id_val or "",
        "Oui" if p.id_doc_file_path else "Non",
        p.residence_city or "",
        p.physical_address or "",
        p.email or (u.email if u else "") or "",
        p.phone_primary or (u.phone if u else "") or "",
        p.whatsapp_number or "",
        p.notification_channel or "",
        p.facebook_handle or "",
        p.tiktok_handle or "",
        p.instagram_handle or "",
        p.club.name if p.club else "FECODAS Direct",
        ", ".join(d.name for d in (p.disciplines or [])),
        p.level or "",
        p.national_ranking or "",
        p.ranking_year or "",
        "Oui" if p.international_selection else "Non",
        p.wdsf_license_id or "",
        "Oui" if p.request_national_license else "Non",
        "Oui" if p.request_international_license else "Non",
        p.league_name or "",
        p.federation_function or "",
        p.attachment_region or "",
        p.qualifications or "",
        p.updated_at.strftime("%Y-%m-%d %H:%M") if p.updated_at else "",
    ]


@router.get("/export/excel")
def export_members_excel_by_category(
    category: Optional[str] = None,
    discipline_id: Optional[int] = None,
    user: User = Depends(require_roles(
        "president", "vice_president", "secretaire_general", "secretaire_general_adjoint",
        "directeur_technique", "directeur_technique_adjoint",
        "entraineur", "coach_national", "coach_adjoint",
        "tresorier", "observateur",
    )),
    db: Session = Depends(get_db),
):
    """Generates a role-scoped multi-sheet Excel workbook grouped by category (optionally filtered)."""
    query = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.disciplines), joinedload(MemberProfile.club), joinedload(MemberProfile.user))
    )
    query = _apply_member_visibility_scope(query, user)
    if category:
        query = query.filter(MemberProfile.profile_category == category)
    if discipline_id:
        query = query.filter(MemberProfile.disciplines.any(Discipline.id == discipline_id))

    profiles = query.order_by(MemberProfile.profile_category.asc(), MemberProfile.official_matricule.asc(), MemberProfile.last_name.asc()).all()
    full_id = user.role in ("president", "vice_president", "secretaire_general", "directeur_technique")

    wb = Workbook()
    header_fill = PatternFill(start_color="0A2463", end_color="0A2463", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    # Sheet 1: Synthèse
    ws_sum = wb.active
    ws_sum.title = "Synthèse"
    ws_sum.append(["Catégorie Fédérale FECODAS", "Effectif Total", "Licences / Cartes Actives", "Validateurs Habilités"])
    for cell in ws_sum[1]:
        cell.fill = header_fill
        cell.font = header_font

    buckets = [
        ("danseur", "Danseurs_Athletes", "Danseurs / Athlètes"),
        ("staff_technique", "Staff_Technique", "Staff Technique & Officiels"),
        ("staff_medical", "Staff_Medical", "Staff Médical"),
        ("direction", "Direction_Bureau", "Direction / Bureau Exécutif"),
    ]
    for cat_key, sheet_name, label in buckets:
        items = [p for p in profiles if p.profile_category == cat_key]
        active_cnt = sum(1 for p in items if p.license_status == "approved" or p.official_matricule)
        val_cnt = sum(1 for p in items if p.user and (p.user.validator_approved or p.user.role in ("president", "vice_president")))
        ws_sum.append([label, len(items), active_cnt, val_cnt])

        ws = wb.create_sheet(sheet_name)
        ws.append(MEMBER_EXPORT_HEADERS)
        ws.freeze_panes = "A2"
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
        for p in items:
            ws.append(_profile_to_export_row(p, full_id=full_id))

    ws_sum.append(["TOTAL FÉDÉRATION", len(profiles), sum(1 for p in profiles if p.license_status == "approved" or p.official_matricule), ""])

    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="FECODAS_Fichier_Membres_Par_Categorie.xlsx"'},
    )


@router.get("/export/csv")
def export_members_csv(
    category: Optional[str] = None,
    discipline_id: Optional[int] = None,
    user: User = Depends(require_roles(
        "president", "vice_president", "secretaire_general", "secretaire_general_adjoint",
        "directeur_technique", "directeur_technique_adjoint",
        "entraineur", "coach_national", "coach_adjoint",
        "tresorier", "observateur",
    )),
    db: Session = Depends(get_db),
):
    query = db.query(MemberProfile).options(
        joinedload(MemberProfile.disciplines), joinedload(MemberProfile.club), joinedload(MemberProfile.user)
    )
    query = _apply_member_visibility_scope(query, user)
    if category:
        query = query.filter(MemberProfile.profile_category == category)
    if discipline_id:
        query = query.filter(MemberProfile.disciplines.any(Discipline.id == discipline_id))
    profiles = query.order_by(MemberProfile.profile_category.asc(), MemberProfile.last_name.asc()).all()
    full_id = user.role in ("president", "vice_president", "secretaire_general", "directeur_technique")

    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(MEMBER_EXPORT_HEADERS)
    for p in profiles:
        writer.writerow(_profile_to_export_row(p, full_id=full_id))

    suffix = f"_{category}" if category else "_complet"
    return Response(
        content=out.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="FECODAS_Membres{suffix}.csv"'},
    )
