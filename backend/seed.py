from datetime import date, datetime, timedelta, timezone
from sqlalchemy.orm import Session

from backend.config import settings
from backend.models import (
    AuditLog,
    Club,
    Discipline,
    Event,
    FederationSetting,
    LicenseSequence,
    MemberProfile,
    User,
)
from backend.security import hash_password


DEFAULT_DISCIPLINES = [
    ("BREAKING", "Break / Breaking", "WDSF", "Discipline olympique WDSF (B-Boys & B-Girls)"),
    ("STANDARD", "Danse Standard", "WDSF", "Valse lente, Tango, Valse viennoise, Slow Fox, Quickstep"),
    ("LATINE", "Danse Latine", "WDSF", "Samba, Cha-Cha-Cha, Rumba, Paso Doble, Jive"),
    ("HIPHOP", "Hip-Hop", "Urban", "Hip-Hop Chorégraphique & Battle"),
    ("DISCO", "Disco / Disco Freestyle", "Urban", "Disco Dance sportif solo, duo et formation"),
    ("SALSA", "Salsa / Caribbean Dances", "Social", "Salsa sportive, Bachata, Merengue"),
    ("ZUMBA", "Zumba / Dance Fitness", "Fitness", "Chorégraphies fitness et démonstrations fédérales"),
    ("FREESTYLE", "Freestyle / All-Styles", "Urban", "Freestyle, Popping, Locking, Krump"),
    ("AFRO_URBAN", "Afro-Urban & Ndombolo Sportif", "Urban", "Danses urbaines africaines et contemporaines"),
]

DEFAULT_CLUBS = [
    ("FECODAS — Rattachement Direct", "Kinshasa", "Kinshasa", True, "contact.fecodas@gmail.com", "+243821738706"),
    ("Kinshasa Breaking Academy", "Kinshasa", "Kinshasa", False, None, None),
    ("Étoile Latine & Standard Gombe", "Kinshasa", "Kinshasa", False, None, None),
    ("Lubumbashi Urban Dance Club", "Lubumbashi", "Haut-Katanga", False, None, None),
    ("Goma Groove & Freestyle", "Goma", "Nord-Kivu", False, None, None),
]


def get_setting(db: Session, key: str, default: str = "") -> str:
    row = db.query(FederationSetting).filter(FederationSetting.key == key).first()
    return row.value if row else default


def set_setting(db: Session, key: str, value: str, description: str = ""):
    row = db.query(FederationSetting).filter(FederationSetting.key == key).first()
    if row:
        row.value = str(value)
    else:
        db.add(FederationSetting(key=key, value=str(value), description=description))


def seed_database(db: Session) -> None:
    """Initializes official FECODAS structure (settings, disciplines, clubs) and the 2 privileged founding accounts only (zero test accounts)."""
    # 1. Official Federation settings
    default_settings = {
        "federation_email": (settings.FEDERATION_EMAIL, "Adresse email officielle de la FECODAS"),
        "president_email": (settings.PRESIDENT_EMAIL, "Email officiel du Président (Guissy MUANGA)"),
        "president_phone": (settings.PRESIDENT_PHONE, "WhatsApp / Téléphone du Président"),
        "vice_president_email": (settings.VICE_PRESIDENT_EMAIL, "Email officiel du Vice-Président (Théo MATETA)"),
        "vice_president_phone": (settings.VICE_PRESIDENT_PHONE, "WhatsApp / Téléphone du Vice-Président"),
        "technical_director_email": (settings.TECHNICAL_DIRECTOR_EMAIL, "Email officiel du Directeur Technique (DT)"),
        "technical_director_phone": (settings.TECHNICAL_DIRECTOR_PHONE, "WhatsApp / Téléphone du Directeur Technique"),
        "sg_email": (settings.SG_EMAIL, "Email officiel du Secrétaire Général (SG)"),
        "sg_phone": (settings.SG_PHONE, "WhatsApp / Téléphone du Secrétaire Général"),
        "coach_email": ("", "Email officiel du Coach National (optionnel)"),
        "coach_phone": ("", "WhatsApp / Téléphone du Coach National (optionnel)"),
        "require_sg_step": ("false", "Circuit séquentiel : Étape 1 (DT / DT Adjoint / Coach National) → Étape 2 (Président / VP / SG) → Paiement"),
        "license_fee_usd": ("35", "Tarif annuel de la licence fédérale FECODAS (USD)"),
        "annual_membership_fee_usd": ("50", "Cotisation annuelle membre/club FECODAS (USD)"),
        "bank_name": (settings.PAYMENT_BANK_NAME, "Banque officielle de la FECODAS (EquityBCDC)"),
        "bank_holder": (settings.PAYMENT_BANK_HOLDER, "Titulaire du compte bancaire"),
        "bank_address": (settings.PAYMENT_BANK_ADDRESS, "Adresse de l'agence bancaire"),
        "bank_account": (settings.PAYMENT_BANK_ACCOUNT, "Numéro de compte courant USD"),
        "bank_iban": (settings.PAYMENT_BANK_IBAN, "RIB / Compte bancaire fédéral (USD)"),
        "bank_swift": (settings.PAYMENT_BANK_SWIFT, "Code SWIFT / BIC"),
        "bank_corresp_usd": (settings.PAYMENT_BANK_CORRESP_USD, "Banque correspondante USD"),
        "bank_corresp_eur": (settings.PAYMENT_BANK_CORRESP_EUR, "Banque correspondante EUR / ZAR / GBP / CHF"),
        "bank_online_url": (settings.PAYMENT_BANK_ONLINE_URL, "Portail en ligne EquityBCDC"),
        "mpesa_merchant": (settings.PAYMENT_MPESA_MERCHANT, "Numéro marchand M-Pesa RDC"),
        "airtel_merchant": (settings.PAYMENT_AIRTEL_MERCHANT, "Numéro marchand Airtel Money RDC"),
        "orange_merchant": (settings.PAYMENT_ORANGE_MERCHANT, "Numéro marchand Orange Money RDC"),
        "wdsf_ical_url": ("https://www.worlddancesport.org/Calendar/Competition/Calendar.ics", "Flux iCal officiel WDSF"),
        "wdsf_info_url": ("https://www.worlddancesport.org/", "Site officiel d'informations WDSF"),
        "wdsf_calendar_url": ("https://www.worlddancesport.org/Calendar/Competition", "Calendrier officiel des compétitions WDSF"),
        "google_client_id": (settings.GOOGLE_CLIENT_ID, "Client ID Google OAuth 2.0"),
    }
    for k, (val, desc) in default_settings.items():
        row = db.query(FederationSetting).filter(FederationSetting.key == k).first()
        if not row:
            db.add(FederationSetting(key=k, value=val, description=desc))
        elif k == "bank_name" and "Rawbank" in (row.value or ""):
            row.value = settings.PAYMENT_BANK_NAME
        elif k == "bank_iban" and "0510 0010 0123" in (row.value or ""):
            row.value = settings.PAYMENT_BANK_IBAN

    # 2. Official Disciplines
    for code, name, cat, desc in DEFAULT_DISCIPLINES:
        if not db.query(Discipline).filter(Discipline.code == code).first():
            db.add(Discipline(code=code, name=name, category=cat, description=desc))

    # 3. Affiliated Clubs
    for name, city, region, is_direct, email, phone in DEFAULT_CLUBS:
        if not db.query(Club).filter(Club.name == name).first():
            db.add(Club(
                name=name,
                city=city,
                region=region,
                is_federation_direct=is_direct,
                contact_email=email,
                contact_phone=phone,
            ))

    db.flush()

    # 4. Sequences (year=0 for official matricules starting at 0001 President, 0002 Vice-President)
    if not db.query(LicenseSequence).filter(LicenseSequence.year == 0).first():
        db.add(LicenseSequence(year=0, last_number=2))
    if not db.query(LicenseSequence).filter(LicenseSequence.year == 2026).first():
        db.add(LicenseSequence(year=2026, last_number=0))

    # 5. Ensure ONLY the 2 founding privileged accounts exist (President & Vice-President).
    # All other officials (SG, DT, DT Adjoint, Coach, Trésorier, Juge, Interprète, Staff Médical) and dancers register their own accounts with their own passwords!
    direct_club = db.query(Club).filter(Club.is_federation_direct == True).first()
    init_pw = hash_password("Fecodas2026!")

    def ensure_privileged_account(email, phone, role, sub_cat, first_name, last_name, function, matricule, is_admin=False):
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            return existing
        u = User(
            email=email,
            phone=phone,
            password_hash=init_pw,
            must_change_password=True,  # Each creates their own personal private password
            role=role,
            is_admin=is_admin,
            access_mode="read_write",
            account_status="active",
            validator_approved=True,
            can_validate_licenses=True,
            can_validate_member_cards=True,
            validator_approved_at=datetime.now(timezone.utc),
        )
        db.add(u)
        db.flush()
        db.add(MemberProfile(
            user_id=u.id,
            profile_category="direction",
            sub_category=sub_cat,
            first_name=first_name,
            last_name=last_name,
            nationality="Congolaise (RDC)",
            residence_city=None,  # Direction Nationale: pas de ville ni club de rattachement
            email=email,
            phone_primary=phone,
            whatsapp_number=phone,
            notification_channel="both",
            club_id=None,
            federation_function=function,
            attachment_region="Direction Nationale — RDC",
            official_matricule=matricule,
            license_status="approved",
            license_valid_until=None,  # Président, Vice-Président & SG: pas de durée de validité
            card_validation_status="approved",
            card_step2_comment="Carte Direction validée par Admin Système",
            card_presidency_validated_at=datetime.now(timezone.utc),
        ))
        return u

    u_pres = ensure_privileged_account(
        settings.PRESIDENT_EMAIL, settings.PRESIDENT_PHONE, "president",
        "Président", "Guissy", "MUANGA",
        "Président National", "FCD-MAT-0001", is_admin=False,
    )
    u_vp = ensure_privileged_account(
        settings.VICE_PRESIDENT_EMAIL, settings.VICE_PRESIDENT_PHONE, "vice_president",
        "Vice-Président", "Théo", "MATETA",
        "Vice-Président National", "FCD-MAT-0002", is_admin=True,
    )

    # Ensure Théo MATETA is ALWAYS Admin (and sync name if previously set to Toussaint)
    if u_vp:
        u_vp.is_admin = True
        if u_vp.profile and u_vp.profile.first_name == "Toussaint":
            u_vp.profile.first_name = "Théo"

    # Clean up any legacy "(Compte Privilégié)" text or club/city/validity on President/VP/SG accounts
    for top_u in db.query(User).filter(User.role.in_(["president", "vice_president", "secretaire_general"])).all():
        if top_u.role in ("president", "vice_president"):
            top_u.can_validate_licenses = True
            top_u.can_validate_member_cards = True
            top_u.validator_approved = True
        if top_u.profile:
            if top_u.role in ("president", "vice_president") and top_u.profile.card_validation_status in ("none", "", None):
                top_u.profile.card_validation_status = "approved"
                top_u.profile.card_step2_comment = "Carte Direction validée par Admin Système"
            if top_u.profile.federation_function and "Privilégié" in top_u.profile.federation_function:
                top_u.profile.federation_function = "Président National" if top_u.role == "president" else ("Vice-Président National" if top_u.role == "vice_president" else "Secrétaire Général")
            if top_u.profile.profile_category == "direction":
                top_u.profile.club_id = None
                top_u.profile.residence_city = None
            top_u.profile.license_valid_until = None

    # 6. Official FECODAS / WDSF calendar skeleton if empty
    if db.query(Event).count() == 0:
        now = datetime.now(timezone.utc)
        db.add_all([
            Event(
                title="Championnat National FECODAS — Breaking & Hip-Hop 2026",
                event_type="competition",
                source="FECODAS",
                start_date=now + timedelta(days=30),
                end_date=now + timedelta(days=32),
                registration_deadline=now + timedelta(days=20),
                location="Palais du Peuple, Kinshasa",
                country="RDC",
                disciplines_text="Break / Breaking, Hip-Hop, Freestyle / All-Styles",
                fee_amount=20.0,
                currency="USD",
                description="Compétition nationale officielle qualificative FECODAS.",
                created_by=u_pres.id,
            ),
            Event(
                title="WDSF Breaking for Gold World Series — African Qualifier",
                event_type="wdsf_international",
                source="WDSF",
                external_uid="wdsf-bfg-africa-2026",
                start_date=now + timedelta(days=75),
                end_date=now + timedelta(days=77),
                registration_deadline=now + timedelta(days=55),
                location="Rabat — Complexe Sportif",
                country="Maroc",
                disciplines_text="Break / Breaking",
                fee_amount=50.0,
                currency="USD",
                description="Étape officielle du circuit mondial WDSF Breaking for Gold.",
                created_by=u_pres.id,
            ),
        ])

    if db.query(AuditLog).count() == 0:
        db.add(AuditLog(
            actor_user_id=u_pres.id,
            actor_name="Guissy MUANGA",
            actor_role="president",
            action="SYSTEM_PRODUCTION_READY",
            target_type="system",
            target_id="init",
            details="Plateforme FECODAS initialisée en mode production (sans comptes de test). Comptes privilégiés : Guissy MUANGA (Président) & Théo MATETA (Vice-Président).",
        ))

    db.commit()
