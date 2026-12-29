from datetime import date, datetime, timedelta, timezone
from sqlalchemy.orm import Session

from backend.config import settings
from backend.models import (
    AuditLog,
    Club,
    Discipline,
    Event,
    EventRegistration,
    Expense,
    FederationSetting,
    LicenseApplication,
    LicenseSequence,
    MemberProfile,
    Payment,
    User,
)
from backend.security import encrypt_text, hash_password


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
    ("FECODAS — Rattachement Direct", "Kinshasa", "Kinshasa", True, "contact.fecodas@gmail.com", "+243810000000"),
    ("Kinshasa Breaking Academy", "Kinshasa", "Kinshasa", False, "kinbreaking@fecodas.cd", "+243812223344"),
    ("Étoile Latine & Standard Gombe", "Kinshasa", "Kinshasa", False, "etoilelatine@fecodas.cd", "+243823334455"),
    ("Lubumbashi Urban Dance Club", "Lubumbashi", "Haut-Katanga", False, "lubumbashi@fecodas.cd", "+243994445566"),
    ("Goma Groove & Freestyle", "Goma", "Nord-Kivu", False, "goma@fecodas.cd", "+243895556677"),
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
    # 1. Federation settings (idempotent)
    default_settings = {
        "federation_email": (settings.FEDERATION_EMAIL, "Adresse email officielle de la FECODAS"),
        "president_email": (settings.PRESIDENT_EMAIL, "Email officiel du Président"),
        "president_phone": (settings.PRESIDENT_PHONE, "WhatsApp / Téléphone du Président"),
        "vice_president_email": (settings.VICE_PRESIDENT_EMAIL, "Email officiel du Vice-Président"),
        "vice_president_phone": (settings.VICE_PRESIDENT_PHONE, "WhatsApp / Téléphone du Vice-Président"),
        "technical_director_email": (settings.TECHNICAL_DIRECTOR_EMAIL, "Email officiel du Directeur Technique (Étape 1)"),
        "technical_director_phone": (settings.TECHNICAL_DIRECTOR_PHONE, "WhatsApp / Téléphone du Directeur Technique"),
        "sg_email": (settings.SG_EMAIL, "Email officiel du Secrétaire Général (SG)"),
        "sg_phone": (settings.SG_PHONE, "WhatsApp / Téléphone du Secrétaire Général"),
        "coach_email": ("coach.national@fecodas.cd", "Email du Coach National"),
        "coach_phone": ("+243810000005", "WhatsApp / Téléphone du Coach National"),
        "require_sg_step": ("false", "Option historique — le SG valide désormais directement à l'Étape 2 avec le Président/VP"),
        "license_fee_usd": ("35", "Tarif annuel de la licence fédérale FECODAS (USD)"),
        "annual_membership_fee_usd": ("50", "Cotisation annuelle membre/club FECODAS (USD)"),
        "bank_name": (settings.PAYMENT_BANK_NAME, "Banque de la FECODAS"),
        "bank_iban": (settings.PAYMENT_BANK_IBAN, "RIB / Compte bancaire fédéral"),
        "mpesa_merchant": (settings.PAYMENT_MPESA_MERCHANT, "Numéro marchand M-Pesa RDC"),
        "airtel_merchant": (settings.PAYMENT_AIRTEL_MERCHANT, "Numéro marchand Airtel Money RDC"),
        "orange_merchant": (settings.PAYMENT_ORANGE_MERCHANT, "Numéro marchand Orange Money RDC"),
        "wdsf_ical_url": ("https://www.worlddancesport.org/Calendar/Competition/Calendar.ics", "Flux iCal officiel WDSF"),
        "wdsf_info_url": ("https://www.worlddancesport.org/", "Site officiel d'informations WDSF"),
        "wdsf_calendar_url": ("https://www.worlddancesport.org/Calendar/Competition", "Calendrier officiel des compétitions WDSF"),
        "google_client_id": (settings.GOOGLE_CLIENT_ID, "Client ID Google OAuth 2.0 (laisser vide pour le mode local)"),
    }
    for k, (val, desc) in default_settings.items():
        if not db.query(FederationSetting).filter(FederationSetting.key == k).first():
            db.add(FederationSetting(key=k, value=val, description=desc))

    # 2. Disciplines
    for code, name, cat, desc in DEFAULT_DISCIPLINES:
        if not db.query(Discipline).filter(Discipline.code == code).first():
            db.add(Discipline(code=code, name=name, category=cat, description=desc))

    # 3. Clubs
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

    # Check if users already seeded
    if db.query(User).count() > 0:
        # Sync real official contacts into existing DB settings & official accounts
        real_setting_updates = {
            "president_email": settings.PRESIDENT_EMAIL,
            "president_phone": settings.PRESIDENT_PHONE,
            "vice_president_email": settings.VICE_PRESIDENT_EMAIL,
            "vice_president_phone": settings.VICE_PRESIDENT_PHONE,
            "sg_email": settings.SG_EMAIL,
            "sg_phone": settings.SG_PHONE,
            "technical_director_email": settings.TECHNICAL_DIRECTOR_EMAIL,
            "technical_director_phone": settings.TECHNICAL_DIRECTOR_PHONE,
        }
        old_demo_vals = {
            "president@fecodas.cd", "+243810000001", "sg@fecodas.cd", "+243810000003",
            "dt@fecodas.cd", "+243810000002", "",
        }
        for k, v in real_setting_updates.items():
            row = db.query(FederationSetting).filter(FederationSetting.key == k).first()
            if not row:
                db.add(FederationSetting(key=k, value=v))
            elif row.value in old_demo_vals:
                row.value = v

        # Migrate demo official login emails/phones/names to real official privileged accounts
        migrate_officials = [
            ("president@fecodas.cd", settings.PRESIDENT_EMAIL, settings.PRESIDENT_PHONE, "Guissy", "MUANGA", "Président National FECODAS"),
            (settings.PRESIDENT_EMAIL, settings.PRESIDENT_EMAIL, settings.PRESIDENT_PHONE, "Guissy", "MUANGA", "Président National FECODAS"),
            (settings.VICE_PRESIDENT_EMAIL, settings.VICE_PRESIDENT_EMAIL, settings.VICE_PRESIDENT_PHONE, "Théo", "MATETA", "Vice-Président National FECODAS"),
            ("sg@fecodas.cd", settings.SG_EMAIL, settings.SG_PHONE, "Fiston", "Dimoke", "Secrétaire Général FECODAS"),
            ("dt@fecodas.cd", settings.TECHNICAL_DIRECTOR_EMAIL, settings.TECHNICAL_DIRECTOR_PHONE, "Khevinne", "Makengo", "Directeur Technique National (DTN)"),
        ]
        for old_mail, new_mail, new_phone, fn, ln, func in migrate_officials:
            u_old = db.query(User).filter(User.email == old_mail).first()
            if u_old:
                if old_mail != new_mail and not db.query(User).filter(User.email == new_mail).first():
                    u_old.email = new_mail
                u_old.phone = new_phone
                if u_old.role in ("president", "vice_president"):
                    u_old.validator_approved = True
                    u_old.account_status = "active"
                    u_old.access_mode = "read_write"
                if u_old.profile:
                    u_old.profile.first_name = fn
                    u_old.profile.last_name = ln
                    u_old.profile.federation_function = func
                    u_old.profile.email = u_old.email
                    u_old.profile.phone_primary = new_phone
                    u_old.profile.whatsapp_number = new_phone

        # Ensure Vice-President privileged account (Théo MATETA) exists on existing DB
        if not db.query(User).filter(User.email == settings.VICE_PRESIDENT_EMAIL).first():
            vp_u = User(
                email=settings.VICE_PRESIDENT_EMAIL,
                phone=settings.VICE_PRESIDENT_PHONE,
                password_hash=hash_password("Fecodas2026!"),
                role="vice_president",
                access_mode="read_write",
                account_status="active",
                validator_approved=True,
                validator_approved_at=datetime.now(timezone.utc),
            )
            db.add(vp_u)
            db.flush()
            db.add(MemberProfile(
                user_id=vp_u.id,
                profile_category="direction",
                sub_category="Vice-Président",
                first_name="Théo",
                last_name="MATETA",
                nationality="Congolaise (RDC)",
                residence_city="Kinshasa",
                email=settings.VICE_PRESIDENT_EMAIL,
                phone_primary=settings.VICE_PRESIDENT_PHONE,
                whatsapp_number=settings.VICE_PRESIDENT_PHONE,
                notification_channel="both",
                federation_function="Vice-Président National FECODAS",
                license_status="approved",
                license_valid_until=date(2026, 12, 31),
            ))

        # Backfill nicknames, validator approvals, and official matricules on existing DB seamlessly
        nick_map = {
            "danseur@fecodas.cd": "B-Boy FlashKin",
            "grace.latine@fecodas.cd": "Grace Latine",
            "test@fecodas.cd": "B-Boy KinTest",
        }
        for mail, nick in nick_map.items():
            prof = db.query(MemberProfile).filter(MemberProfile.email == mail).first()
            if prof and not prof.athlete_nickname:
                prof.athlete_nickname = nick

        direct_club = db.query(Club).filter(Club.is_federation_direct == True).first()
        if direct_club and direct_club.contact_email == "contact@fecodas.cd":
            direct_club.contact_email = settings.FEDERATION_EMAIL

        # Ensure official matricule sequence starts at President = FCD-MAT-0001
        pres_user = db.query(User).filter(User.role == "president").first()
        ordered_official_roles = [
            "president", "vice_president", "secretaire_general", "secretaire_general_adjoint",
            "directeur_technique", "directeur_technique_adjoint", "tresorier",
            "coach_national", "entraineur", "coach_adjoint", "staff_medical", "interprete", "juge", "observateur",
        ]
        mat_seq = db.query(LicenseSequence).filter(LicenseSequence.year == 0).first()
        if not mat_seq:
            mat_seq = LicenseSequence(year=0, last_number=0)
            db.add(mat_seq)
            db.flush()

        for role_name in ordered_official_roles:
            role_users = db.query(User).filter(User.role == role_name).order_by(User.id.asc()).all()
            for ru in role_users:
                if ru.role in ("president", "vice_president", "directeur_technique", "secretaire_general", "tresorier", "coach_national", "entraineur") and not ru.validator_approved and ru.account_status == "active":
                    ru.validator_approved = True
                    ru.validator_approved_by = pres_user.id if pres_user else ru.id
                    ru.validator_approved_at = datetime.now(timezone.utc)
                if ru.profile and not ru.profile.official_matricule and ru.profile.profile_category != "danseur":
                    mat_seq.last_number += 1
                    ru.profile.official_matricule = f"FCD-MAT-{mat_seq.last_number:04d}"

        db.commit()
        return

    clubs = {c.name: c for c in db.query(Club).all()}
    discs = {d.code: d for d in db.query(Discipline).all()}
    pw = hash_password("Fecodas2026!")

    def make_user(
        email, phone, role, access_mode, category, sub_cat, first_name, last_name,
        gender="M", city="Kinshasa", club_name="FECODAS — Rattachement Direct",
        disc_codes=None, function=None, level=None, wdsf_id=None, id_num=None,
        managed_club=None, managed_disc=None, license_num=None, license_status="none",
        matricule=None, validator_approved=False, nickname=None
    ):
        u = User(
            email=email,
            phone=phone,
            password_hash=pw,
            role=role,
            access_mode=access_mode,
            validator_approved=validator_approved,
            validator_approved_at=datetime.now(timezone.utc) if validator_approved else None,
            managed_club_id=clubs[managed_club].id if managed_club and managed_club in clubs else None,
            managed_discipline_id=discs[managed_disc].id if managed_disc and managed_disc in discs else None,
        )
        db.add(u)
        db.flush()
        p = MemberProfile(
            user_id=u.id,
            profile_category=category,
            sub_category=sub_cat,
            first_name=first_name,
            last_name=last_name,
            athlete_nickname=nickname,
            gender=gender,
            birth_date=date(1996, 5, 14) if category == "danseur" else date(1982, 3, 22),
            birth_city=city,
            nationality="Congolaise (RDC)",
            id_doc_type="passeport",
            id_doc_number_encrypted=encrypt_text(id_num or f"OP{100000 + u.id}"),
            residence_city=city,
            physical_address=f"Av. du 30 Juin, Commune de la Gombe, {city}",
            email=email,
            phone_primary=phone,
            whatsapp_number=phone,
            notification_channel="both",
            club_id=clubs[club_name].id if club_name in clubs else None,
            level=level,
            national_ranking="Top 5" if level in ("Élite / National", "International") else None,
            ranking_year=2026 if level else None,
            international_selection=(level == "International"),
            wdsf_license_id=wdsf_id,
            federation_function=function,
            attachment_region=city,
            qualifications="Certification Fédérale FECODAS / WDSF" if category != "danseur" else None,
            license_number=license_num,
            official_matricule=matricule,
            license_status=license_status,
            license_valid_until=date(2026, 12, 31) if (license_num or matricule) else None,
        )
        if disc_codes:
            for code in disc_codes:
                if code in discs:
                    p.disciplines.append(discs[code])
        db.add(p)
        db.flush()
        return u, p

    # Privileged Leadership accounts (incremental matricules starting from President = FCD-MAT-0001)
    u_pres, p_pres = make_user(
        settings.PRESIDENT_EMAIL, settings.PRESIDENT_PHONE, "president", "read_write",
        "direction", "Président", "Guissy", "MUANGA",
        function="Président National FECODAS (Compte Privilégié)", matricule="FCD-MAT-0001",
        license_status="approved", validator_approved=True
    )
    u_vp, p_vp = make_user(
        settings.VICE_PRESIDENT_EMAIL, settings.VICE_PRESIDENT_PHONE, "vice_president", "read_write",
        "direction", "Vice-Président", "Théo", "MATETA",
        function="Vice-Président National FECODAS (Compte Privilégié)", matricule="FCD-MAT-0002",
        license_status="approved", validator_approved=True
    )
    u_sg, p_sg = make_user(
        settings.SG_EMAIL, settings.SG_PHONE, "secretaire_general", "read_write",
        "direction", "Secrétaire Général", "Fiston", "Dimoke",
        function="Secrétaire Général FECODAS", matricule="FCD-MAT-0003",
        license_status="approved", validator_approved=True
    )
    u_dt, p_dt = make_user(
        settings.TECHNICAL_DIRECTOR_EMAIL, settings.TECHNICAL_DIRECTOR_PHONE, "directeur_technique", "read_write",
        "staff_technique", "Directeur Technique", "Khevinne", "Makengo",
        disc_codes=["BREAKING", "HIPHOP", "LATINE"],
        function="Directeur Technique National (DTN)", matricule="FCD-MAT-0004",
        license_status="approved", validator_approved=True
    )
    u_tres, p_tres = make_user(
        "tresorier@fecodas.cd", "+243810000004", "tresorier", "read_write",
        "direction", "Trésorier", "Didier", "Kabila",
        function="Trésorier Général", matricule="FCD-MAT-0005",
        license_status="approved", validator_approved=True
    )
    u_coach, p_coach = make_user(
        "coach.national@fecodas.cd", "+243810000005", "coach_national", "read_write",
        "staff_technique", "Coach National", "Serge", "Tshibangu",
        club_name="Kinshasa Breaking Academy", disc_codes=["BREAKING", "HIPHOP"],
        function="Coach National Breaking", managed_club="Kinshasa Breaking Academy",
        managed_disc="BREAKING", matricule="FCD-MAT-0006",
        license_status="approved", validator_approved=True
    )
    # Read-only official account (demonstrating lecture seule requirement!)
    make_user(
        "observateur@fecodas.cd", "+243810000006", "observateur", "read_only",
        "direction", "Représentant permanent", "Nadine", "Mputu", gender="F",
        function="Représentante Permanente / Commission Juridique (Lecture seule)",
        matricule="FCD-MAT-0007", license_status="approved", validator_approved=False
    )

    # Demo dancers (new license format FCD/<DISC2>/<VILLE3>/<YYYYMMDD>-<NNNN>)
    u_d1, p_d1 = make_user(
        "danseur@fecodas.cd", "+243815551100", "danseur", "read_write",
        "danseur", "Athlète", "Junior", "Kasongo", nickname="B-Boy FlashKin",
        club_name="Kinshasa Breaking Academy", disc_codes=["BREAKING", "HIPHOP"],
        level="International", wdsf_id="MIN-10098421",
        license_num="FCD/BR/KIN/20260115-0001", license_status="approved"
    )
    u_d2, p_d2 = make_user(
        "grace.latine@fecodas.cd", "+243825552200", "danseur", "read_write",
        "danseur", "Athlète", "Grâce", "Ilunga", gender="F", nickname="Grace Latine",
        club_name="Étoile Latine & Standard Gombe", disc_codes=["LATINE", "STANDARD", "SALSA"],
        level="Élite / National", license_status="pending_step1"
    )
    # Phone-only dancer (zero email — demonstrates phone-only auth!)
    u_d3, p_d3 = make_user(
        None, "+243997773300", "danseur", "read_write",
        "danseur", "Athlète", "Cédric", "Mutombo",
        city="Lubumbashi", club_name="Lubumbashi Urban Dance Club",
        disc_codes=["BREAKING", "FREESTYLE"], level="Avancé", license_status="pending_step2"
    )
    # Dedicated test dancer account (test@fecodas.cd / +243810002026 / Test2026!)
    u_test, p_test = make_user(
        "test@fecodas.cd", "+243810002026", "danseur", "read_write",
        "danseur", "Athlète", "Alex", "Mbombo", nickname="B-Boy KinTest",
        club_name="Kinshasa Breaking Academy", disc_codes=["BREAKING", "HIPHOP"],
        level="Élite / National", license_status="none"
    )
    u_test.password_hash = hash_password("Test2026!")
    p_test.request_national_license = True
    p_test.request_international_license = True

    # Sequence counters: year=0 for official matricules (7 issued), year=2026 for athlete licenses (1 issued)
    db.add(LicenseSequence(year=0, last_number=7))
    db.add(LicenseSequence(year=2026, last_number=1))

    # Sample license applications (1 approved, 1 pending step 1, 1 pending step 2)
    now = datetime.now(timezone.utc)
    db.add(LicenseApplication(
        profile_id=p_d1.id,
        season_year=2026,
        status="approved",
        dt_validated_by=u_dt.id,
        dt_validated_at=now - timedelta(days=10),
        dt_comment="Étape 1 validée : niveau international Breaking confirmé.",
        president_validated_by=u_pres.id,
        president_validated_at=now - timedelta(days=9),
        president_comment="Étape 2 confirmée pour la saison 2026.",
        payment_confirmed_at=now - timedelta(days=9),
        payment_confirmed_by=u_tres.id,
        license_number="FCD/BR/KIN/20260115-0001",
        qr_verify_url=f"{settings.APP_BASE_URL}/#/verify/FCD%2FBR%2FKIN%2F20260115-0001",
        submitted_at=now - timedelta(days=12),
    ))
    db.add(LicenseApplication(
        profile_id=p_d2.id,
        season_year=2026,
        status="pending_step1",
        applicant_note="Demande de licence 2026 — Latine & Standard.",
        submitted_at=now - timedelta(days=2),
    ))
    db.add(LicenseApplication(
        profile_id=p_d3.id,
        season_year=2026,
        status="pending_step2",
        applicant_note="Inscription Breaking Lubumbashi (contact WhatsApp uniquement).",
        dt_validated_by=u_dt.id,
        dt_validated_at=now - timedelta(days=1),
        dt_comment="Étape 1 validée : bon niveau technique lors des qualifications régionales.",
        submitted_at=now - timedelta(days=3),
    ))

    # Sample Events (FECODAS National + WDSF International)
    ev1 = Event(
        title="Championnat National FECODAS — Breaking & Hip-Hop 2026",
        event_type="competition",
        source="FECODAS",
        start_date=now + timedelta(days=25),
        end_date=now + timedelta(days=27),
        registration_deadline=now + timedelta(days=18),
        location="Palais du Peuple, Kinshasa",
        country="RDC",
        disciplines_text="Break / Breaking, Hip-Hop, Freestyle / All-Styles",
        fee_amount=20.0,
        currency="USD",
        max_participants=120,
        description="Compétition nationale officielle qualificative pour la sélection congolaise aux championnats africains WDSF.",
        created_by=u_sg.id,
    )
    ev2 = Event(
        title="Présélections Nationales Danse Latine & Standard",
        event_type="preselection",
        source="FECODAS",
        start_date=now + timedelta(days=45),
        end_date=now + timedelta(days=46),
        registration_deadline=now + timedelta(days=38),
        location="Pullman Grand Hôtel, Kinshasa",
        country="RDC",
        disciplines_text="Danse Latine, Danse Standard, Salsa / Caribbean Dances",
        fee_amount=25.0,
        currency="USD",
        max_participants=80,
        description="Épreuves officielles de présélection pour l'équipe nationale Standard & Latine.",
        created_by=u_dt.id,
    )
    ev3 = Event(
        title="WDSF Breaking for Gold World Series — African Qualifier",
        event_type="wdsf_international",
        source="WDSF",
        external_uid="wdsf-bfg-africa-2026",
        start_date=now + timedelta(days=75),
        end_date=now + timedelta(days=77),
        registration_deadline=now + timedelta(days=55),
        location="Rabat — Complexe Sportif Prince Moulay Abdellah",
        country="Maroc",
        disciplines_text="Break / Breaking",
        fee_amount=50.0,
        currency="USD",
        description="Étape officielle du circuit mondial WDSF Breaking for Gold comptant pour le classement mondial.",
        created_by=u_sg.id,
    )
    ev4 = Event(
        title="Stage National d'Arbitrage & Jugement WDSF",
        event_type="stage",
        source="FECODAS",
        start_date=now + timedelta(days=14),
        end_date=now + timedelta(days=15),
        registration_deadline=now + timedelta(days=10),
        location="Siège FECODAS, Gombe, Kinshasa",
        country="RDC",
        disciplines_text="Break / Breaking, Danse Latine, Danse Standard",
        fee_amount=15.0,
        currency="USD",
        description="Formation continue obligatoire pour les juges, arbitres et entraîneurs affiliés.",
        created_by=u_dt.id,
    )
    db.add_all([ev1, ev2, ev3, ev4])
    db.flush()

    # Sample Registrations
    db.add(EventRegistration(
        event_id=ev1.id,
        profile_id=p_d1.id,
        discipline_name="Break / Breaking",
        category_division="Senior B-Boy 1v1",
        status="qualifie",
        validated_by=u_dt.id,
        validated_at=now - timedelta(days=2),
    ))
    db.add(EventRegistration(
        event_id=ev2.id,
        profile_id=p_d2.id,
        discipline_name="Danse Latine",
        category_division="Adult Solo / Couple",
        status="preselectionne",
        validated_by=u_dt.id,
        validated_at=now - timedelta(days=1),
    ))

    # Sample Payments & Expenses
    db.add_all([
        Payment(
            receipt_number="REC-2026-0001",
            profile_id=p_d1.id,
            payment_type="licence",
            description="Licence fédérale annuelle 2026 — Junior Kasongo",
            amount=35.0,
            currency="USD",
            method="mpesa",
            payer_phone="+243815551100",
            external_reference="MPESA-260114-8821",
            status="confirmed",
            validated_by=u_tres.id,
            validated_at=now - timedelta(days=11),
            treasurer_note="Paiement M-Pesa vérifié sur relevé marchand.",
        ),
        Payment(
            receipt_number="REC-2026-0002",
            profile_id=p_d1.id,
            payment_type="evenement",
            event_id=ev1.id,
            description="Inscription Championnat National Breaking 2026",
            amount=20.0,
            currency="USD",
            method="airtel_money",
            payer_phone="+243815551100",
            external_reference="AIRTEL-260120-5510",
            status="confirmed",
            validated_by=u_tres.id,
            validated_at=now - timedelta(days=3),
        ),
        Payment(
            receipt_number="REC-2026-0003",
            profile_id=p_d2.id,
            payment_type="licence",
            description="Licence fédérale annuelle 2026 — Grâce Ilunga",
            amount=35.0,
            currency="USD",
            method="virement_bancaire",
            external_reference="RAWBANK-VIR-99402",
            status="pending",
        ),
        Payment(
            receipt_number="REC-2026-0004",
            profile_id=p_coach.id,
            payment_type="cotisation",
            description="Cotisation annuelle Club Kinshasa Breaking Academy 2026",
            amount=50.0,
            currency="USD",
            method="orange_money",
            payer_phone="+243810000005",
            external_reference="OM-260122-3301",
            status="confirmed",
            validated_by=u_tres.id,
            validated_at=now - timedelta(days=5),
        ),
    ])

    db.add_all([
        Expense(
            category="wdsf",
            description="Cotisation annuelle affiliation internationale WDSF 2026",
            beneficiary="World DanceSport Federation (WDSF)",
            amount=450.0,
            currency="USD",
            expense_date=date.today() - timedelta(days=20),
            payment_method="virement_bancaire",
            reference="SWIFT-WDSF-2026-01",
            recorded_by=u_tres.id,
        ),
        Expense(
            category="competition",
            description="Location sonorisation & piste Breaking — Phase préparatoire",
            beneficiary="KinEvent Production SARL",
            amount=180.0,
            currency="USD",
            expense_date=date.today() - timedelta(days=6),
            payment_method="virement_bancaire",
            reference="FAC-KE-2026-44",
            recorded_by=u_tres.id,
        ),
    ])

    db.add(AuditLog(
        actor_user_id=u_pres.id,
        actor_name="Guissy MUANGA",
        actor_role="president",
        action="SYSTEM_INITIALIZED",
        target_type="system",
        target_id="seed",
        details="Initialisation de la plateforme FECODAS (Président Guissy MUANGA & Vice-Président Théo MATETA — comptes privilégiés).",
    ))

    db.commit()
