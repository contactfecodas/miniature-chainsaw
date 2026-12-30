import io
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy.orm import Session, joinedload

from backend.database import get_db
from backend.models import Discipline, MemberProfile, User
from backend.routers.members import _apply_member_visibility_scope
from backend.security import require_roles
from backend.services.pdf_generator import generate_registry_pdf

router = APIRouter(prefix="/api/registry", tags=["Registre Officiel FECODAS"])

# Roles currently authorized to access the official FECODAS Registry
# (Other roles can be added here later as needed)
REGISTRY_ALLOWED_ROLES = (
    "president",
    "vice_president",
    "secretaire_general",
    "secretaire_general_adjoint",
    "directeur_technique",
    "directeur_technique_adjoint",
    "president_ligue",
    "dt_ligue",
    "coach_national",
    "entraineur",
    "coach_adjoint",
)


def _serialize_registry_entry(p: MemberProfile) -> dict:
    u = p.user
    return {
        "profile_id": p.id,
        "user_id": p.user_id,
        "registration_code": p.license_number or p.official_matricule or f"FCD-MEM-{p.id:04d}",
        "license_number": p.license_number,
        "official_matricule": p.official_matricule,
        "category": p.profile_category,
        "sub_category": p.sub_category,
        "role": u.role if u else None,
        "account_status": u.account_status if u else "active",
        "validator_approved": bool(u and (u.validator_approved or u.role in ("president", "vice_president"))),
        "full_name": f"{p.last_name.upper()} {p.first_name}".strip(),
        "first_name": p.first_name,
        "last_name": p.last_name,
        "athlete_nickname": p.athlete_nickname,
        "gender": p.gender,
        "nationality": p.nationality,
        "city": "Direction Nationale" if p.profile_category == "direction" else (p.residence_city or (p.club.city if p.club else "—")),
        "club": "Direction Nationale" if p.profile_category == "direction" else (p.club.name if p.club else "FECODAS Direct"),
        "league_name": p.league_name,
        "disciplines": [d.name for d in (p.disciplines or [])],
        "level": p.level,
        "wdsf_license_id": p.wdsf_license_id,
        "function": p.federation_function or p.sub_category or "—",
        "qualifications": p.qualifications,
        "email": p.email or (u.email if u else None),
        "phone": p.whatsapp_number or p.phone_primary or (u.phone if u else None),
        "license_status": p.license_status,
        "valid_until": p.license_valid_until.isoformat() if p.license_valid_until else None,
        "photo_url": f"/api/uploads/{p.photo_path}" if p.photo_path else None,
    }


def _query_registry_profiles(
    db: Session,
    user: User,
    section: Optional[str] = None,
    discipline_id: Optional[int] = None,
    club_id: Optional[int] = None,
    city: Optional[str] = None,
    license_status: Optional[str] = None,
    q: Optional[str] = None,
):
    query = db.query(MemberProfile).options(
        joinedload(MemberProfile.disciplines),
        joinedload(MemberProfile.club),
        joinedload(MemberProfile.user),
    )
    query = _apply_member_visibility_scope(query, user)

    if section == "athletes":
        query = query.filter(MemberProfile.profile_category == "danseur")
    elif section == "officiels":
        query = query.filter(MemberProfile.profile_category.in_(["staff_technique", "staff_medical"]))
    elif section == "direction":
        query = query.filter(MemberProfile.profile_category == "direction")

    if discipline_id:
        query = query.filter(MemberProfile.disciplines.any(Discipline.id == discipline_id))
    if club_id:
        query = query.filter(MemberProfile.club_id == club_id)
    if city:
        query = query.filter(MemberProfile.residence_city.ilike(f"%{city.strip()}%"))
    if license_status:
        query = query.filter(MemberProfile.license_status == license_status)

    profiles = query.order_by(
        MemberProfile.official_matricule.asc(),
        MemberProfile.license_number.asc(),
        MemberProfile.last_name.asc(),
        MemberProfile.first_name.asc(),
    ).all()

    if q:
        ql = q.strip().lower()
        profiles = [
            p for p in profiles
            if ql in f"{p.first_name} {p.last_name} {p.athlete_nickname or ''} {p.license_number or ''} {p.official_matricule or ''} {p.residence_city or ''} {p.federation_function or ''}".lower()
        ]
    return profiles


@router.get("")
def get_fecodas_registry(
    section: Optional[str] = None,
    discipline_id: Optional[int] = None,
    club_id: Optional[int] = None,
    city: Optional[str] = None,
    license_status: Optional[str] = None,
    q: Optional[str] = None,
    user: User = Depends(require_roles(*REGISTRY_ALLOWED_ROLES)),
    db: Session = Depends(get_db),
):
    profiles = _query_registry_profiles(db, user, section, discipline_id, club_id, city, license_status, q)

    athletes = [_serialize_registry_entry(p) for p in profiles if p.profile_category == "danseur"]
    officiels = [_serialize_registry_entry(p) for p in profiles if p.profile_category in ("staff_technique", "staff_medical")]
    direction = [_serialize_registry_entry(p) for p in profiles if p.profile_category == "direction"]

    disc_counts = {}
    city_counts = {}
    for a in athletes:
        for d in a["disciplines"]:
            disc_counts[d] = disc_counts.get(d, 0) + 1
        c = a["city"] or "Non précisée"
        city_counts[c] = city_counts.get(c, 0) + 1

    return {
        "generated_at": datetime.utcnow().isoformat(),
        "viewer_role": user.role,
        "summary": {
            "total": len(athletes) + len(officiels) + len(direction),
            "athletes_count": len(athletes),
            "officiels_count": len(officiels),
            "direction_count": len(direction),
            "active_licenses": sum(1 for a in athletes if a["license_status"] == "approved"),
            "approved_validators": sum(1 for o in (officiels + direction) if o["validator_approved"]),
            "by_discipline": disc_counts,
            "by_city": city_counts,
        },
        "books": {
            "athletes": athletes,
            "officiels": officiels,
            "direction": direction,
        },
    }


@router.get("/export/pdf")
def export_registry_pdf(
    section: Optional[str] = None,
    discipline_id: Optional[int] = None,
    club_id: Optional[int] = None,
    user: User = Depends(require_roles(*REGISTRY_ALLOWED_ROLES)),
    db: Session = Depends(get_db),
):
    profiles = _query_registry_profiles(db, user, section, discipline_id, club_id)
    athletes = [_serialize_registry_entry(p) for p in profiles if p.profile_category == "danseur"]
    officiels = [_serialize_registry_entry(p) for p in profiles if p.profile_category in ("staff_technique", "staff_medical")]
    direction = [_serialize_registry_entry(p) for p in profiles if p.profile_category == "direction"]

    pdf_bytes = generate_registry_pdf(athletes, officiels, direction)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="Registre_Officiel_FECODAS.pdf"'},
    )


@router.get("/export/excel")
def export_registry_excel(
    section: Optional[str] = None,
    discipline_id: Optional[int] = None,
    club_id: Optional[int] = None,
    user: User = Depends(require_roles(*REGISTRY_ALLOWED_ROLES)),
    db: Session = Depends(get_db),
):
    profiles = _query_registry_profiles(db, user, section, discipline_id, club_id)
    athletes = [_serialize_registry_entry(p) for p in profiles if p.profile_category == "danseur"]
    officiels = [_serialize_registry_entry(p) for p in profiles if p.profile_category in ("staff_technique", "staff_medical")]
    direction = [_serialize_registry_entry(p) for p in profiles if p.profile_category == "direction"]

    wb = Workbook()
    navy_fill = PatternFill(start_color="0A2463", end_color="0A2463", fill_type="solid")
    white_bold = Font(color="FFFFFF", bold=True)

    ws_sum = wb.active
    ws_sum.title = "Synthese_Registre"
    ws_sum.append(["Livre du Registre Officiel FECODAS", "Effectif", "Actifs / Habilités"])
    for c in ws_sum[1]:
        c.fill = navy_fill
        c.font = white_bold
    ws_sum.append(["Livre I — Athlètes & Danseurs", len(athletes), sum(1 for a in athletes if a["license_status"] == "approved")])
    ws_sum.append(["Livre II — Officiels (Staff Technique & Médical)", len(officiels), sum(1 for o in officiels if o["validator_approved"])])
    ws_sum.append(["Livre III — Membres de la Direction", len(direction), sum(1 for d in direction if d["validator_approved"])])

    # Livre I: Athletes
    ws1 = wb.create_sheet("Livre1_Athletes_Danseurs")
    ws1.append(["N° Licence", "Nom & Prénom", "Surnom", "Sexe", "Ville", "Club", "Disciplines", "Niveau", "ID WDSF", "Statut", "Validité", "Email", "WhatsApp"])
    ws1.freeze_panes = "A2"
    for c in ws1[1]:
        c.fill = navy_fill
        c.font = white_bold
    for a in athletes:
        ws1.append([
            a["license_number"] or "En cours", a["full_name"], a["athlete_nickname"] or "",
            a["gender"] or "", a["city"], a["club"], ", ".join(a["disciplines"]),
            a["level"] or "", a["wdsf_license_id"] or "", a["license_status"],
            a["valid_until"] or "", a["email"] or "", a["phone"] or "",
        ])

    # Livre II: Officiels
    ws2 = wb.create_sheet("Livre2_Officiels")
    ws2.append(["N° Matricule", "Nom & Prénom", "Catégorie", "Fonction", "Rôle", "Habilité", "Club / Région", "Qualifications", "Email", "WhatsApp"])
    ws2.freeze_panes = "A2"
    for c in ws2[1]:
        c.fill = navy_fill
        c.font = white_bold
    for o in officiels:
        ws2.append([
            o["official_matricule"] or "En attente", o["full_name"], o["category"], o["function"],
            o["role"] or "", "Oui" if o["validator_approved"] else "Non",
            o["club"], o["qualifications"] or "", o["email"] or "", o["phone"] or "",
        ])

    # Livre III: Direction
    ws3 = wb.create_sheet("Livre3_Direction")
    ws3.append(["N° Matricule", "Nom & Prénom", "Fonction Bureau Exécutif", "Rôle", "Habilité", "Ville", "Email", "WhatsApp"])
    ws3.freeze_panes = "A2"
    for c in ws3[1]:
        c.fill = navy_fill
        c.font = white_bold
    for d in direction:
        ws3.append([
            d["official_matricule"] or "En attente", d["full_name"], d["function"], d["role"] or "",
            "Oui" if d["validator_approved"] else "Non", d["city"], d["email"] or "", d["phone"] or "",
        ])

    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="Registre_Officiel_FECODAS.xlsx"'},
    )
