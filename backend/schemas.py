import re
from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator, model_validator


def validate_strong_password(pw: str) -> str:
    """Enforces FECODAS password policy: >= 8 chars, 1 lowercase, 1 uppercase, 1 digit, 1 special char."""
    if not pw or len(pw) < 8:
        raise ValueError("Le mot de passe doit contenir au moins 8 caractères.")
    if not re.search(r"[a-z]", pw):
        raise ValueError("Le mot de passe doit contenir au moins une lettre minuscule (a-z).")
    if not re.search(r"[A-Z]", pw):
        raise ValueError("Le mot de passe doit contenir au moins une lettre majuscule (A-Z).")
    if not re.search(r"[0-9]", pw):
        raise ValueError("Le mot de passe doit contenir au moins un chiffre (0-9).")
    if not re.search(r"[^A-Za-z0-9]", pw):
        raise ValueError("Le mot de passe doit contenir au moins un caractère spécial (ex: ! @ # $ % & *).")
    return pw


# ------------------------------------------------------------------------------
# Auth Schemas
# ------------------------------------------------------------------------------
class RegisterRequest(BaseModel):
    email: Optional[str] = None
    phone: Optional[str] = None
    password: str = Field(..., min_length=8)
    first_name: str = Field(..., min_length=1)
    last_name: str = Field(..., min_length=1)
    profile_category: str = Field(default="danseur")  # danseur | staff_technique | staff_medical | direction
    sub_category: Optional[str] = None
    requested_role: Optional[str] = None  # For official registrations awaiting President/VP approval
    league_name: Optional[str] = None  # Ex: Ligue de Kinshasa, Ligue de Lubumbashi...
    preferred_language: str = Field(default="fr")

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        return validate_strong_password(v)

    @model_validator(mode="after")
    def require_email_or_phone(self):
        if not (self.email and self.email.strip()) and not (self.phone and self.phone.strip()):
            raise ValueError("Vous devez renseigner au moins une adresse email ou un numéro de téléphone.")
        return self


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=3, description="Email ou numéro de téléphone")
    password: str = Field(..., min_length=1)


class GoogleAuthRequest(BaseModel):
    id_token: Optional[str] = None
    # Local/demo mode fields when GOOGLE_CLIENT_ID is not set
    demo_email: Optional[str] = None
    demo_name: Optional[str] = None


class PhoneOtpRequest(BaseModel):
    phone: str = Field(..., min_length=6)


class PhoneOtpVerify(BaseModel):
    phone: str = Field(..., min_length=6)
    code: str = Field(..., min_length=4)


class PasswordChangeRequest(BaseModel):
    current_password: Optional[str] = None
    new_password: str = Field(..., min_length=8)

    @field_validator("new_password")
    @classmethod
    def check_new_pw(cls, v: str) -> str:
        return validate_strong_password(v)


class PasswordSetupRequest(BaseModel):
    identifier: str = Field(..., min_length=3, description="Email ou numéro de téléphone")


class PasswordSetupConfirm(BaseModel):
    identifier: str = Field(..., min_length=3)
    code: str = Field(..., min_length=4)
    new_password: str = Field(..., min_length=8)

    @field_validator("new_password")
    @classmethod
    def check_setup_pw(cls, v: str) -> str:
        return validate_strong_password(v)


class ForgotPasswordRequest(BaseModel):
    identifier: str = Field(..., min_length=3, description="Email ou numéro de téléphone")


class PasswordResetConfirm(BaseModel):
    token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=8)

    @field_validator("new_password")
    @classmethod
    def check_reset_pw(cls, v: str) -> str:
        return validate_strong_password(v)


# ------------------------------------------------------------------------------
# Profile & Members Schemas
# ------------------------------------------------------------------------------
class ProfileUpdateRequest(BaseModel):
    profile_category: Optional[str] = None
    sub_category: Optional[str] = None

    last_name: Optional[str] = None
    first_name: Optional[str] = None
    athlete_nickname: Optional[str] = None
    gender: Optional[str] = None
    birth_date: Optional[date] = None
    birth_city: Optional[str] = None
    nationality: Optional[str] = None

    id_doc_type: Optional[str] = None
    id_doc_number: Optional[str] = None

    residence_city: Optional[str] = None
    physical_address: Optional[str] = None
    email: Optional[str] = None
    phone_primary: Optional[str] = None
    whatsapp_number: Optional[str] = None
    notification_channel: Optional[str] = None
    facebook_handle: Optional[str] = None
    tiktok_handle: Optional[str] = None
    instagram_handle: Optional[str] = None

    discipline_ids: Optional[List[int]] = None
    club_id: Optional[int] = None
    level: Optional[str] = None
    national_ranking: Optional[str] = None
    ranking_year: Optional[int] = None
    international_selection: Optional[bool] = None
    wdsf_license_id: Optional[str] = None
    request_national_license: Optional[bool] = None
    request_international_license: Optional[bool] = None

    league_name: Optional[str] = None
    federation_function: Optional[str] = None
    attachment_region: Optional[str] = None
    qualifications: Optional[str] = None


class UserRoleUpdateRequest(BaseModel):
    role: str
    access_mode: str = "read_write"  # read_write | read_only
    validator_approved: Optional[bool] = None
    can_validate_licenses: Optional[bool] = None
    can_validate_member_cards: Optional[bool] = None
    is_active: bool = True
    managed_club_id: Optional[int] = None
    managed_discipline_id: Optional[int] = None


class MemberRightsUpdateRequest(BaseModel):
    can_validate_licenses: Optional[bool] = None
    can_validate_member_cards: Optional[bool] = None
    role: Optional[str] = None
    access_mode: Optional[str] = None
    is_active: Optional[bool] = None
    league_name: Optional[str] = None
    comment: Optional[str] = None


class CardValidationRequest(BaseModel):
    decision: str = Field(..., pattern="^(validate|invalidate|refuse)$")
    comment: Optional[str] = None


class LicenseInvalidateRequest(BaseModel):
    comment: Optional[str] = None


class AdminToggleRequest(BaseModel):
    is_admin: bool


class BanUserRequest(BaseModel):
    banned: bool = True
    reason: Optional[str] = None


class ValidatorApprovalRequest(BaseModel):
    approved: bool = True
    role: Optional[str] = None
    access_mode: Optional[str] = "read_write"
    can_validate_licenses: Optional[bool] = None
    can_validate_member_cards: Optional[bool] = None
    comment: Optional[str] = None


class ClubCreateRequest(BaseModel):
    name: str = Field(..., min_length=2)
    city: str = "Kinshasa"
    region: str = "Kinshasa"
    is_federation_direct: bool = False
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None


# ------------------------------------------------------------------------------
# License & Validation Schemas
# ------------------------------------------------------------------------------
class LicenseSubmitRequest(BaseModel):
    season_year: Optional[int] = None
    request_national_license: bool = True
    request_international_license: bool = False
    response_channel: str = Field(default="both", pattern="^(email|whatsapp|both)$")
    applicant_note: Optional[str] = None

    @model_validator(mode="after")
    def require_at_least_one_license_type(self):
        if not self.request_national_license and not self.request_international_license:
            raise ValueError("Veuillez cocher au moins la licence nationale (FECODAS) ou internationale (WDSF).")
        return self


class ValidationDecisionRequest(BaseModel):
    decision: str = Field(..., pattern="^(approve|reject)$")
    comment: Optional[str] = None


# ------------------------------------------------------------------------------
# Events & Calendar Schemas
# ------------------------------------------------------------------------------
class EventCreateRequest(BaseModel):
    title: str = Field(..., min_length=3)
    event_type: str = "competition"
    source: str = "FECODAS"
    start_date: datetime
    end_date: Optional[datetime] = None
    registration_deadline: Optional[datetime] = None
    location: str = "Kinshasa"
    country: str = "RDC"
    disciplines_text: Optional[str] = None
    fee_amount: float = 0.0
    currency: str = "USD"
    max_participants: Optional[int] = None
    description: Optional[str] = None
    is_public: bool = True


class EventRegistrationRequest(BaseModel):
    discipline_name: Optional[str] = None
    category_division: Optional[str] = None
    notes: Optional[str] = None


class RegistrationStatusUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(en_attente|inscrit|preselectionne|qualifie|forfait|refuse)$")
    notes: Optional[str] = None


class IcalImportUrlRequest(BaseModel):
    url: str
    source: str = "WDSF"


# ------------------------------------------------------------------------------
# Finance & Payments Schemas
# ------------------------------------------------------------------------------
class PaymentCreateRequest(BaseModel):
    payment_type: str = Field(default="licence", pattern="^(licence|cotisation|evenement|autre)$")
    event_id: Optional[int] = None
    description: str
    amount: float = Field(..., gt=0)
    currency: str = "USD"
    method: str = Field(..., pattern="^(mpesa|airtel_money|orange_money|carte_bancaire|virement_bancaire|especes)$")
    payer_phone: Optional[str] = None
    external_reference: Optional[str] = None
    profile_id: Optional[int] = None  # Treasurer can record on behalf of a member


class PaymentValidationRequest(BaseModel):
    decision: str = Field(..., pattern="^(confirm|reject)$")
    treasurer_note: Optional[str] = None


class ExpenseCreateRequest(BaseModel):
    category: str
    description: str
    beneficiary: Optional[str] = None
    amount: float = Field(..., gt=0)
    currency: str = "USD"
    expense_date: date
    payment_method: str = "virement_bancaire"
    reference: Optional[str] = None


# ------------------------------------------------------------------------------
# Messaging & Admin Schemas
# ------------------------------------------------------------------------------
class BroadcastCreateRequest(BaseModel):
    subject: str = Field(..., min_length=2)
    body: str = Field(..., min_length=2)
    channel: str = Field(default="both", pattern="^(email|whatsapp|both)$")
    target_audience: str = Field(
        default="all",
        pattern="^(all|dancers_staff|dancers|staff|medical|direction|discipline|club|event)$",
    )
    filter_value: Optional[str] = None


class FederationSettingsUpdateRequest(BaseModel):
    federation_email: Optional[str] = None
    president_email: Optional[str] = None
    president_phone: Optional[str] = None
    vice_president_email: Optional[str] = None
    vice_president_phone: Optional[str] = None
    technical_director_email: Optional[str] = None
    technical_director_phone: Optional[str] = None
    sg_email: Optional[str] = None
    sg_phone: Optional[str] = None
    coach_email: Optional[str] = None
    coach_phone: Optional[str] = None
    require_sg_step: Optional[bool] = None
    license_fee_usd: Optional[float] = None
    annual_membership_fee_usd: Optional[float] = None
    bank_name: Optional[str] = None
    bank_holder: Optional[str] = None
    bank_address: Optional[str] = None
    bank_account: Optional[str] = None
    bank_iban: Optional[str] = None
    bank_swift: Optional[str] = None
    bank_corresp_usd: Optional[str] = None
    bank_corresp_eur: Optional[str] = None
    bank_online_url: Optional[str] = None
    mpesa_merchant: Optional[str] = None
    airtel_merchant: Optional[str] = None
    orange_merchant: Optional[str] = None
    wdsf_ical_url: Optional[str] = None
    wdsf_info_url: Optional[str] = None
    wdsf_calendar_url: Optional[str] = None
    google_client_id: Optional[str] = None
