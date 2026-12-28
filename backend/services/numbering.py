import re
import unicodedata
from datetime import date, datetime
from typing import Optional

from sqlalchemy.orm import Session

from backend.models import LicenseSequence

DISCIPLINE_2LETTER = {
    "BREAKING": "BR",
    "STANDARD": "ST",
    "LATINE": "LA",
    "HIPHOP": "HH",
    "DISCO": "DI",
    "SALSA": "SA",
    "ZUMBA": "ZU",
    "FREESTYLE": "FR",
    "AFRO_URBAN": "AU",
}

CITY_3LETTER = {
    "KINSHASA": "KIN",
    "LUBUMBASHI": "LUB",
    "GOMA": "GOM",
    "KISANGANI": "KIS",
    "BUKAVU": "BUK",
    "MATADI": "MAT",
    "KOLWEZI": "KOL",
    "MBUJI-MAYI": "MBM",
    "MBUJIMAYI": "MBM",
    "KANANGA": "KAN",
    "LIKASI": "LIK",
    "BOMA": "BOM",
}


def _ascii_upper(text: Optional[str]) -> str:
    if not text:
        return ""
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^A-Z0-9]", "", norm.upper())


def discipline_code_2(profile) -> str:
    if profile and profile.disciplines:
        first = profile.disciplines[0]
        if first.code in DISCIPLINE_2LETTER:
            return DISCIPLINE_2LETTER[first.code]
        cleaned = _ascii_upper(first.name)
        if len(cleaned) >= 2:
            return cleaned[:2]
    return "GN"


def city_code_3(profile) -> str:
    raw_city = None
    if profile:
        raw_city = profile.residence_city or (profile.club.city if profile.club else None) or profile.attachment_region
    cleaned = _ascii_upper(raw_city)
    if cleaned in CITY_3LETTER:
        return CITY_3LETTER[cleaned]
    if len(cleaned) >= 3:
        return cleaned[:3]
    return "RDC"


def next_official_matricule(db: Session) -> str:
    """Sequential official matricule starting at FCD-MAT-0001 (President)."""
    seq = db.query(LicenseSequence).filter(LicenseSequence.year == 0).first()
    if not seq:
        seq = LicenseSequence(year=0, last_number=0)
        db.add(seq)
        db.flush()
    seq.last_number += 1
    db.flush()
    return f"FCD-MAT-{seq.last_number:04d}"


def ensure_official_matricule(db: Session, profile) -> Optional[str]:
    if not profile:
        return None
    if profile.official_matricule:
        return profile.official_matricule
    if profile.profile_category in ("direction", "staff_technique", "staff_medical"):
        profile.official_matricule = next_official_matricule(db)
        db.flush()
        return profile.official_matricule
    return None


def next_athlete_license_number(db: Session, profile, reg_date: Optional[date] = None) -> str:
    """
    Generates an incremental athlete license number based on discipline (2 letters),
    city (3 letters), and registration date:
      FCD/<DISC2>/<VILLE3>/<YYYYMMDD>-<NNNN>
    Example: FCD/BR/KIN/20261228-0001
    """
    d = reg_date or datetime.utcnow().date()
    seq = db.query(LicenseSequence).filter(LicenseSequence.year == d.year).first()
    if not seq:
        seq = LicenseSequence(year=d.year, last_number=0)
        db.add(seq)
        db.flush()
    seq.last_number += 1
    db.flush()
    disc2 = discipline_code_2(profile)
    city3 = city_code_3(profile)
    return f"FCD/{disc2}/{city3}/{d.strftime('%Y%m%d')}-{seq.last_number:04d}"
