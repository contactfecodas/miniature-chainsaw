from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session, joinedload

from backend.database import get_db
from backend.models import AuditLog, Club, Discipline, MemberProfile, User
from backend.schemas import ClubCreateRequest, ProfileUpdateRequest, UserRoleUpdateRequest
from backend.security import (
    decrypt_text,
    encrypt_text,
    get_current_user,
    mask_id_number,
    normalize_email,
    normalize_phone,
    require_roles,
    require_write_access,
)
from backend.services.storage import (
    load_encrypted_id_document,
    save_compressed_image,
    save_encrypted_id_document,
)

router = APIRouter(prefix="/api/members", tags=["Profils & Membres"])

CATEGORY_TAXONOMY = {
    "danseur": {
        "label": "Danseurs / Athlètes",
        "sub_categories": ["Athlète", "Solo", "Couple / Duo", "Équipe / Crew"],
    },
    "staff_technique": {
        "label": "Staff Technique & Officiels",
        "sub_categories": [
            "Directeur Technique",
            "Directeur Technique Adjoint",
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
    "directeur_technique",
    "directeur_technique_adjoint",
    "secretaire_general",
    "secretaire_general_adjoint",
    "tresorier",
    "president",
    "vice_president",
    "staff_medical",
    "interprete",
    "observateur",
)


def serialize_profile(p: MemberProfile, include_full_id: bool = False) -> dict:
    plain_id = decrypt_text(p.id_doc_number_encrypted)
    return {
        "id": p.id,
        "user_id": p.user_id,
        "role": p.user.role if p.user else None,
        "access_mode": p.user.access_mode if p.user else "read_write",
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
        "federation_function": p.federation_function,
        "attachment_region": p.attachment_region,
        "qualifications": p.qualifications,
        "license_number": p.license_number,
        "license_status": p.license_status,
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
        "federation_function", "attachment_region", "qualifications",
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


@router.get("")
def list_members(
    category: Optional[str] = None,
    club_id: Optional[int] = None,
    discipline_id: Optional[int] = None,
    license_status: Optional[str] = None,
    q: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = (
        db.query(MemberProfile)
        .options(joinedload(MemberProfile.disciplines), joinedload(MemberProfile.club), joinedload(MemberProfile.user))
    )

    # Strict RBAC isolation
    if user.role == "danseur":
        query = query.filter(MemberProfile.user_id == user.id)
    elif user.role in ("entraineur", "coach_adjoint"):
        # Club coach ONLY sees dancers of their club or discipline
        query = query.filter(MemberProfile.profile_category == "danseur")
        if user.managed_club_id:
            query = query.filter(MemberProfile.club_id == user.managed_club_id)
        elif user.managed_discipline_id:
            query = query.filter(MemberProfile.disciplines.any(Discipline.id == user.managed_discipline_id))
        else:
            my_club = user.profile.club_id if user.profile else None
            if my_club:
                query = query.filter(MemberProfile.club_id == my_club)

    if category:
        query = query.filter(MemberProfile.profile_category == category)
    if club_id:
        query = query.filter(MemberProfile.club_id == club_id)
    if discipline_id:
        query = query.filter(MemberProfile.disciplines.any(Discipline.id == discipline_id))
    if license_status:
        query = query.filter(MemberProfile.license_status == license_status)

    profiles = query.order_by(MemberProfile.last_name.asc(), MemberProfile.first_name.asc()).all()
    if q:
        ql = q.strip().lower()
        profiles = [
            p for p in profiles
            if ql in f"{p.first_name} {p.last_name} {p.athlete_nickname or ''} {p.email or ''} {p.phone_primary or ''} {p.license_number or ''}".lower()
        ]

    can_see_full_id = user.role in (
        "president", "vice_president", "secretaire_general", "secretaire_general_adjoint",
        "directeur_technique", "directeur_technique_adjoint",
    )
    return [serialize_profile(p, include_full_id=can_see_full_id) for p in profiles]


@router.get("/{profile_id}/id-document")
def download_encrypted_id_document(
    profile_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(MemberProfile).filter(MemberProfile.id == profile_id).first()
    if not profile or not profile.id_doc_file_path:
        raise HTTPException(status_code=404, detail="Pièce d'identité non fournie.")

    allowed = (profile.user_id == user.id) or (
        user.role in (
            "president", "vice_president", "secretaire_general", "secretaire_general_adjoint",
            "directeur_technique", "directeur_technique_adjoint",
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

    db.add(AuditLog(
        actor_user_id=admin.id,
        actor_name=f"{admin.profile.first_name} {admin.profile.last_name}" if admin.profile else "Président",
        actor_role=admin.role,
        action="RBAC_ROLE_UPDATED",
        target_type="user",
        target_id=str(target.id),
        details=f"Changement droits : {old_role} ({old_mode}) → {target.role} ({target.access_mode}), actif={target.is_active}.",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {
        "user_id": target.id,
        "role": target.role,
        "access_mode": target.access_mode,
        "is_active": target.is_active,
    }
