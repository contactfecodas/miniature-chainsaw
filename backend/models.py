from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from backend.database import Base


def utcnow():
    return datetime.now(timezone.utc)


# Pivot table: MemberProfile <-> Discipline (multi-choice for dancers & coaches)
member_disciplines = Table(
    "member_disciplines",
    Base.metadata,
    Column("profile_id", Integer, ForeignKey("member_profiles.id", ondelete="CASCADE"), primary_key=True),
    Column("discipline_id", Integer, ForeignKey("disciplines.id", ondelete="CASCADE"), primary_key=True),
)


class Club(Base):
    __tablename__ = "clubs"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(160), unique=True, nullable=False)
    city = Column(String(100), nullable=False, default="Kinshasa")
    region = Column(String(100), nullable=False, default="Kinshasa")
    is_federation_direct = Column(Boolean, default=False, nullable=False)
    contact_email = Column(String(160), nullable=True)
    contact_phone = Column(String(40), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    members = relationship("MemberProfile", back_populates="club")


class Discipline(Base):
    __tablename__ = "disciplines"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(40), unique=True, nullable=False)
    name = Column(String(100), unique=True, nullable=False)
    category = Column(String(60), nullable=False, default="WDSF")  # WDSF, Urban, Social, Fitness
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

    members = relationship("MemberProfile", secondary=member_disciplines, back_populates="disciplines")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(180), unique=True, index=True, nullable=True)
    phone = Column(String(40), unique=True, index=True, nullable=True)
    google_sub = Column(String(180), unique=True, index=True, nullable=True)
    password_hash = Column(String(255), nullable=True)
    must_change_password = Column(Boolean, default=False, nullable=False)

    # RBAC role:
    # danseur | entraineur | directeur_technique | secretaire_general | tresorier | president | vice_president | observateur
    role = Column(String(40), nullable=False, default="danseur")
    # Explicit Admin privilege (only Toussaint MATETA starts as Admin; Admins can promote/demote, ban, delete, view Treasury)
    is_admin = Column(Boolean, default=False, nullable=False)
    # Granular write vs read-only control (requested explicitly for Direction / CG / observers)
    access_mode = Column(String(20), nullable=False, default="read_write")  # read_write | read_only
    # Validator habilitation: every official account/validator must first be approved by President or Vice-President
    requested_role = Column(String(40), nullable=True)  # Pending official role requested at registration
    account_status = Column(String(20), nullable=False, default="active")  # active | pending_approval | rejected
    validator_approved = Column(Boolean, default=False, nullable=False)
    # Granular validation permissions assigned/revoked by President or Vice-President
    can_validate_licenses = Column(Boolean, default=False, nullable=False)
    can_validate_member_cards = Column(Boolean, default=False, nullable=False)
    validator_approved_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    validator_approved_at = Column(DateTime, nullable=True)
    preferred_language = Column(String(5), nullable=False, default="fr")
    is_active = Column(Boolean, default=True, nullable=False)

    # Optional scope for coaches (Entraîneur)
    managed_club_id = Column(Integer, ForeignKey("clubs.id", ondelete="SET NULL"), nullable=True)
    managed_discipline_id = Column(Integer, ForeignKey("disciplines.id", ondelete="SET NULL"), nullable=True)

    created_at = Column(DateTime, default=utcnow, nullable=False)
    last_login_at = Column(DateTime, nullable=True)

    profile = relationship("MemberProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")


class MemberProfile(Base):
    __tablename__ = "member_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)

    # 3 strict main categories: danseur | staff_technique | direction
    profile_category = Column(String(30), nullable=False, default="danseur")
    # Sub-category (e.g. Entraîneur, Juge, Arbitre, Médecin, Préparateur physique, Président, Vice-Président, SG, Trésorier, Commission, Représentant permanent, Athlète)
    sub_category = Column(String(80), nullable=True)

    # Identité
    photo_path = Column(String(255), nullable=True)
    last_name = Column(String(100), nullable=False, default="")
    first_name = Column(String(120), nullable=False, default="")
    athlete_nickname = Column(String(100), nullable=True)  # Surnom d'athlète (B-Boy / B-Girl / Nom de scène)
    gender = Column(String(10), nullable=True)  # M | F
    birth_date = Column(Date, nullable=True)
    birth_city = Column(String(100), nullable=True)
    nationality = Column(String(80), nullable=False, default="Congolaise (RDC)")

    # Pièce d'identité (chiffrée au repos via Fernet)
    id_doc_type = Column(String(30), nullable=True)  # passeport | carte_electeur
    id_doc_number_encrypted = Column(Text, nullable=True)
    id_doc_file_path = Column(String(255), nullable=True)  # stored encrypted (.enc)
    id_doc_mime = Column(String(80), nullable=True)

    # Coordonnées & Réseaux
    residence_city = Column(String(100), nullable=True)
    physical_address = Column(String(255), nullable=True)
    email = Column(String(180), nullable=True)
    phone_primary = Column(String(40), nullable=True)
    whatsapp_number = Column(String(40), nullable=True)
    notification_channel = Column(String(20), nullable=False, default="both")  # email | whatsapp | both
    facebook_handle = Column(String(160), nullable=True)
    tiktok_handle = Column(String(160), nullable=True)
    instagram_handle = Column(String(160), nullable=True)

    # Sportif (Danseurs / Athlètes)
    club_id = Column(Integer, ForeignKey("clubs.id", ondelete="SET NULL"), nullable=True)
    level = Column(String(60), nullable=True)  # Débutant | Intermédiaire | Avancé | Élite / National | International
    national_ranking = Column(String(40), nullable=True)
    ranking_year = Column(Integer, nullable=True)
    international_selection = Column(Boolean, default=False, nullable=False)
    wdsf_license_id = Column(String(60), nullable=True)
    request_national_license = Column(Boolean, default=True, nullable=False)
    request_international_license = Column(Boolean, default=False, nullable=False)

    # Institutionnel (Staff Technique, Médical, Ligues & Direction)
    league_name = Column(String(120), nullable=True)  # Ex: Ligue de Kinshasa, Ligue de Lubumbashi, Ligue de Goma...
    federation_function = Column(String(120), nullable=True)
    attachment_region = Column(String(120), nullable=True)
    qualifications = Column(Text, nullable=True)

    # Licence officielle active (athlètes) + Numéro Matricule incrémental (officiels, commençant par le Président)
    license_number = Column(String(60), unique=True, index=True, nullable=True)
    official_matricule = Column(String(40), unique=True, index=True, nullable=True)
    license_status = Column(String(30), nullable=False, default="none")  # none | draft | pending_step1 | pending_step2 | awaiting_payment | approved | rejected | revoked
    license_valid_until = Column(Date, nullable=True)

    # Validation hiérarchique des Cartes de Membre (Nationale & Ligues)
    # none | pending_admin_systeme | pending_card_step1 | pending_card_step2 | pending_presidency | approved | rejected | revoked
    card_validation_status = Column(String(30), nullable=False, default="none")
    card_step1_by = Column(Integer, nullable=True)
    card_step1_at = Column(DateTime, nullable=True)
    card_step1_comment = Column(Text, nullable=True)
    card_step2_by = Column(Integer, nullable=True)
    card_step2_at = Column(DateTime, nullable=True)
    card_step2_comment = Column(Text, nullable=True)
    card_presidency_validated_by = Column(Integer, nullable=True)
    card_presidency_validated_at = Column(DateTime, nullable=True)

    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="profile")
    club = relationship("Club", back_populates="members")
    disciplines = relationship("Discipline", secondary=member_disciplines, back_populates="members")
    license_applications = relationship("LicenseApplication", back_populates="profile", cascade="all, delete-orphan")


class LicenseSequence(Base):
    __tablename__ = "license_sequences"

    year = Column(Integer, primary_key=True)
    last_number = Column(Integer, nullable=False, default=0)


class LicenseApplication(Base):
    __tablename__ = "license_applications"

    id = Column(Integer, primary_key=True, index=True)
    profile_id = Column(Integer, ForeignKey("member_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    season_year = Column(Integer, nullable=False)
    request_national_license = Column(Boolean, default=True, nullable=False)
    request_international_license = Column(Boolean, default=False, nullable=False)
    response_channel = Column(String(20), nullable=False, default="both")  # email | whatsapp | both
    # Status cascade:
    # pending_dt -> (optional pending_sg) -> pending_president -> approved | rejected
    status = Column(String(30), nullable=False, default="pending_dt", index=True)
    applicant_note = Column(Text, nullable=True)

    # Optional Coach (Entraîneur) pre-check / recommendation
    coach_reviewed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    coach_reviewed_at = Column(DateTime, nullable=True)
    coach_comment = Column(Text, nullable=True)

    # Step 1 (Mandatory): Directeur Technique (DT)
    dt_validated_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    dt_validated_at = Column(DateTime, nullable=True)
    dt_comment = Column(Text, nullable=True)

    # Optional/Configurable Admin Control: Secrétaire Général (SG)
    sg_validated_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    sg_validated_at = Column(DateTime, nullable=True)
    sg_comment = Column(Text, nullable=True)

    # Step 2 (Final, Mandatory): Président
    president_validated_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    president_validated_at = Column(DateTime, nullable=True)
    president_comment = Column(Text, nullable=True)

    rejection_reason = Column(Text, nullable=True)
    rejected_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    rejected_at = Column(DateTime, nullable=True)

    # Direct email validation tokens (hashed or stored nonce)
    coach_action_token = Column(Text, nullable=True)
    dt_action_token = Column(Text, nullable=True)
    president_action_token = Column(Text, nullable=True)

    # Payment confirmation step (after Step 2 approval -> awaiting_payment -> paid/approved)
    payment_id = Column(Integer, ForeignKey("payments.id", ondelete="SET NULL"), nullable=True)
    payment_confirmed_at = Column(DateTime, nullable=True)
    payment_confirmed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    # Generated official license
    license_number = Column(String(60), unique=True, nullable=True, index=True)
    pdf_path = Column(String(255), nullable=True)
    qr_verify_url = Column(String(255), nullable=True)

    submitted_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    profile = relationship("MemberProfile", back_populates="license_applications")


class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    event_type = Column(String(40), nullable=False, default="competition")  # competition | preselection | qualification | stage | assemblee | wdsf_international
    source = Column(String(30), nullable=False, default="FECODAS")  # FECODAS | WDSF
    external_uid = Column(String(180), unique=True, nullable=True)
    start_date = Column(DateTime, nullable=False, index=True)
    end_date = Column(DateTime, nullable=True)
    registration_deadline = Column(DateTime, nullable=True)
    location = Column(String(200), nullable=False, default="Kinshasa")
    country = Column(String(80), nullable=False, default="RDC")
    disciplines_text = Column(String(255), nullable=True)  # Comma-separated discipline names
    fee_amount = Column(Float, nullable=False, default=0.0)
    currency = Column(String(10), nullable=False, default="USD")
    max_participants = Column(Integer, nullable=True)
    description = Column(Text, nullable=True)
    is_public = Column(Boolean, default=True, nullable=False)
    status = Column(String(30), nullable=False, default="open")  # open | closed | completed | cancelled
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    registrations = relationship("EventRegistration", back_populates="event", cascade="all, delete-orphan")


class EventRegistration(Base):
    __tablename__ = "event_registrations"
    __table_args__ = (UniqueConstraint("event_id", "profile_id", name="uq_event_profile"),)

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(Integer, ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True)
    profile_id = Column(Integer, ForeignKey("member_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    discipline_name = Column(String(120), nullable=True)
    category_division = Column(String(80), nullable=True)
    # Statuts de participation: inscrit | preselectionne | qualifie | forfait | refuse
    status = Column(String(30), nullable=False, default="inscrit")
    notes = Column(Text, nullable=True)
    validated_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    validated_at = Column(DateTime, nullable=True)
    registered_at = Column(DateTime, default=utcnow, nullable=False)

    event = relationship("Event", back_populates="registrations")
    profile = relationship("MemberProfile")


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    receipt_number = Column(String(40), unique=True, index=True, nullable=False)
    profile_id = Column(Integer, ForeignKey("member_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    # licence | cotisation | evenement | autre
    payment_type = Column(String(30), nullable=False, default="licence")
    event_id = Column(Integer, ForeignKey("events.id", ondelete="SET NULL"), nullable=True)
    description = Column(String(255), nullable=False)
    amount = Column(Float, nullable=False)
    currency = Column(String(10), nullable=False, default="USD")

    # mpesa | airtel_money | orange_money | carte_bancaire | virement_bancaire | especes
    method = Column(String(30), nullable=False)
    payer_phone = Column(String(40), nullable=True)
    external_reference = Column(String(120), nullable=True)
    proof_file_path = Column(String(255), nullable=True)

    # pending | confirmed | rejected
    status = Column(String(20), nullable=False, default="pending", index=True)
    validated_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    validated_at = Column(DateTime, nullable=True)
    treasurer_note = Column(Text, nullable=True)
    receipt_pdf_path = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    profile = relationship("MemberProfile")
    event = relationship("Event")


class Expense(Base):
    __tablename__ = "expenses"

    id = Column(Integer, primary_key=True, index=True)
    category = Column(String(80), nullable=False)  # competition | deplacement | administration | materiel | wdsf | communication | autre
    description = Column(String(255), nullable=False)
    beneficiary = Column(String(160), nullable=True)
    amount = Column(Float, nullable=False)
    currency = Column(String(10), nullable=False, default="USD")
    expense_date = Column(Date, nullable=False)
    payment_method = Column(String(40), nullable=False, default="virement_bancaire")
    reference = Column(String(100), nullable=True)
    proof_file_path = Column(String(255), nullable=True)
    recorded_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class MessageBroadcast(Base):
    __tablename__ = "message_broadcasts"

    id = Column(Integer, primary_key=True, index=True)
    sender_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    subject = Column(String(200), nullable=False)
    body = Column(Text, nullable=False)
    channel = Column(String(20), nullable=False, default="both")  # email | whatsapp | both
    target_audience = Column(String(60), nullable=False)  # all | dancers_staff | dancers | staff | direction | discipline | club | event
    filter_value = Column(String(120), nullable=True)
    recipient_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class NotificationLog(Base):
    __tablename__ = "notification_logs"

    id = Column(Integer, primary_key=True, index=True)
    channel = Column(String(20), nullable=False)  # email | whatsapp
    recipient_name = Column(String(160), nullable=True)
    recipient_address = Column(String(180), nullable=False)
    subject = Column(String(220), nullable=True)
    body = Column(Text, nullable=False)
    whatsapp_link = Column(Text, nullable=True)
    action_url = Column(Text, nullable=True)
    status = Column(String(30), nullable=False, default="simulated")  # sent | simulated | failed
    error_detail = Column(Text, nullable=True)
    related_entity = Column(String(80), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_name = Column(String(160), nullable=False)
    actor_role = Column(String(40), nullable=False)
    action = Column(String(100), nullable=False, index=True)
    target_type = Column(String(60), nullable=False)
    target_id = Column(String(60), nullable=True)
    details = Column(Text, nullable=True)
    ip_address = Column(String(60), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)


class FederationSetting(Base):
    __tablename__ = "federation_settings"

    key = Column(String(80), primary_key=True)
    value = Column(Text, nullable=False)
    description = Column(String(255), nullable=True)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)
