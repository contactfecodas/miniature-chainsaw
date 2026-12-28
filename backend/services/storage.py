import io
import os
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Tuple

from PIL import Image

from backend.config import BACKUPS_DIR, DATA_DIR, ENCRYPTED_DOCS_DIR, UPLOADS_DIR
from backend.security import decrypt_bytes, encrypt_bytes


def save_compressed_image(raw_bytes: bytes, prefix: str, max_size: Tuple[int, int] = (800, 800), quality: int = 82) -> str:
    """Compresses and stores a profile photo or payment proof as lightweight JPEG."""
    filename = f"{prefix}_{uuid.uuid4().hex[:12]}.jpg"
    dest = UPLOADS_DIR / filename
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        if img.mode in ("RGBA", "P", "LA"):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            if img.mode == "RGBA":
                bg.paste(img, mask=img.split()[3])
            else:
                bg.paste(img.convert("RGB"))
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")
        img.thumbnail(max_size, Image.Resampling.LANCZOS)
        img.save(dest, format="JPEG", quality=quality, optimize=True)
    except Exception:
        # Fallback if PDF or non-PIL file (e.g. payment proof PDF)
        filename = f"{prefix}_{uuid.uuid4().hex[:12]}.bin"
        dest = UPLOADS_DIR / filename
        dest.write_bytes(raw_bytes)
    return filename


def save_encrypted_id_document(raw_bytes: bytes, mime_type: str, prefix: str = "id") -> Tuple[str, str]:
    """Compresses image ID scans if image, then encrypts bytes at rest (RGPD compliance)."""
    data_to_encrypt = raw_bytes
    final_mime = mime_type or "application/octet-stream"

    if final_mime.startswith("image/"):
        try:
            img = Image.open(io.BytesIO(raw_bytes))
            if img.mode != "RGB":
                img = img.convert("RGB")
            img.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=82, optimize=True)
            data_to_encrypt = buf.getvalue()
            final_mime = "image/jpeg"
        except Exception:
            pass

    encrypted = encrypt_bytes(data_to_encrypt)
    filename = f"{prefix}_{uuid.uuid4().hex[:12]}.enc"
    dest = ENCRYPTED_DOCS_DIR / filename
    dest.write_bytes(encrypted)
    return filename, final_mime


def load_encrypted_id_document(filename: str) -> bytes:
    path = ENCRYPTED_DOCS_DIR / os.path.basename(filename)
    if not path.exists():
        raise FileNotFoundError("Pièce d'identité introuvable.")
    return decrypt_bytes(path.read_bytes())


def create_database_backup() -> Path:
    db_file = DATA_DIR / "fecodas.db"
    if not db_file.exists():
        raise FileNotFoundError("Fichier base de données SQLite introuvable.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = BACKUPS_DIR / f"fecodas_backup_{stamp}.db"
    shutil.copy2(db_file, backup_path)
    return backup_path
