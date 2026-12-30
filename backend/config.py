import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
ENCRYPTED_DOCS_DIR = DATA_DIR / "encrypted_docs"
GENERATED_PDFS_DIR = DATA_DIR / "generated_pdfs"
BACKUPS_DIR = DATA_DIR / "backups"

for directory in (DATA_DIR, UPLOADS_DIR, ENCRYPTED_DOCS_DIR, GENERATED_PDFS_DIR, BACKUPS_DIR):
    directory.mkdir(parents=True, exist_ok=True)


class Settings:
    APP_NAME: str = os.getenv("APP_NAME", "FECODAS — Portail Fédéral")
    APP_BASE_URL: str = (
        os.getenv("APP_BASE_URL")
        or os.getenv("RENDER_EXTERNAL_URL")
        or "http://127.0.0.1:8000"
    ).rstrip("/")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")

    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{(DATA_DIR / 'fecodas.db').as_posix()}")

    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "fecodas-dev-jwt-secret-change-in-production-2026")
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_HOURS: int = int(os.getenv("JWT_EXPIRE_HOURS", "72"))

    ENCRYPTION_KEY: str = os.getenv("ENCRYPTION_KEY", "")

    # Official federation contacts (defaults, synced into DB settings table)
    FEDERATION_EMAIL: str = os.getenv("FEDERATION_EMAIL", "contact.fecodas@gmail.com")
    PRESIDENT_EMAIL: str = os.getenv("PRESIDENT_EMAIL", "spdservs@gmail.com")
    PRESIDENT_PHONE: str = os.getenv("PRESIDENT_PHONE", "+33753284203")
    VICE_PRESIDENT_EMAIL: str = os.getenv("VICE_PRESIDENT_EMAIL", "tmateta.feco@gmail.com")
    VICE_PRESIDENT_PHONE: str = os.getenv("VICE_PRESIDENT_PHONE", "+33628094966")
    TECHNICAL_DIRECTOR_EMAIL: str = os.getenv("TECHNICAL_DIRECTOR_EMAIL", "khevinnemakengo52@gmail.com")
    TECHNICAL_DIRECTOR_PHONE: str = os.getenv("TECHNICAL_DIRECTOR_PHONE", "+243907773402")
    SG_EMAIL: str = os.getenv("SG_EMAIL", "fistondimoke@gmail.com")
    SG_PHONE: str = os.getenv("SG_PHONE", "+243821738706")

    # Google OAuth
    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET: str = os.getenv("GOOGLE_CLIENT_SECRET", "")

    # SMTP
    SMTP_HOST: str = os.getenv("SMTP_HOST", "")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USERNAME: str = os.getenv("SMTP_USERNAME", "")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM_EMAIL: str = os.getenv("SMTP_FROM_EMAIL", "contact.fecodas@gmail.com")
    SMTP_USE_TLS: bool = os.getenv("SMTP_USE_TLS", "true").lower() == "true"

    # WhatsApp Cloud API
    WHATSAPP_API_TOKEN: str = os.getenv("WHATSAPP_API_TOKEN", "")
    WHATSAPP_PHONE_NUMBER_ID: str = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")

    # Official FECODAS Bank RIB (EquityBCDC) & Mobile Money defaults
    PAYMENT_BANK_NAME: str = os.getenv("PAYMENT_BANK_NAME", "Equity Banque Commerciale Du Congo SA (EquityBCDC)")
    PAYMENT_BANK_HOLDER: str = os.getenv("PAYMENT_BANK_HOLDER", "FEDERATION CONGOLAISE DE DANSES SPORTIVES")
    PAYMENT_BANK_ADDRESS: str = os.getenv("PAYMENT_BANK_ADDRESS", "15, Boulevard du 30 juin, Commune de la Gombe, Kinshasa, RDC")
    PAYMENT_BANK_ACCOUNT: str = os.getenv("PAYMENT_BANK_ACCOUNT", "00011150-511200274619204")
    PAYMENT_BANK_IBAN: str = os.getenv("PAYMENT_BANK_IBAN", "00011150-511200274619204 (USD)")
    PAYMENT_BANK_SWIFT: str = os.getenv("PAYMENT_BANK_SWIFT", "BCDCCDKIXXX")
    PAYMENT_BANK_CORRESP_USD: str = os.getenv("PAYMENT_BANK_CORRESP_USD", "CITI BANK US — SWIFT : CITIUS33XXX")
    PAYMENT_BANK_CORRESP_EUR: str = os.getenv("PAYMENT_BANK_CORRESP_EUR", "COMMERZBANK — SWIFT : COBADEFFXXX")
    PAYMENT_BANK_ONLINE_URL: str = os.getenv("PAYMENT_BANK_ONLINE_URL", "https://equitygroupholdings.com/cd")
    PAYMENT_MPESA_MERCHANT: str = os.getenv("PAYMENT_MPESA_MERCHANT", "+243819999001")
    PAYMENT_AIRTEL_MERCHANT: str = os.getenv("PAYMENT_AIRTEL_MERCHANT", "+243999999002")
    PAYMENT_ORANGE_MERCHANT: str = os.getenv("PAYMENT_ORANGE_MERCHANT", "+243899999003")


settings = Settings()
