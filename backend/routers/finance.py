import csv
import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from openpyxl import Workbook
from sqlalchemy.orm import Session, joinedload

from backend.config import GENERATED_PDFS_DIR, settings
from backend.database import get_db
from backend.models import AuditLog, Expense, LicenseApplication, MemberProfile, Payment, User
from backend.schemas import ExpenseCreateRequest, PaymentCreateRequest, PaymentValidationRequest
from backend.security import get_current_user, normalize_phone, require_roles, require_write_access
from backend.seed import get_setting
from backend.services.notifications import notify_member
from backend.services.pdf_generator import generate_finance_report_pdf, generate_receipt_pdf, generate_rib_pdf
from backend.services.storage import save_compressed_image

router = APIRouter(prefix="/api/finance", tags=["Paiements & Comptabilité"])


def _auto_issue_awaiting_license(db: Session, payment: Payment, actor: User, ip: Optional[str] = None):
    """When a 'licence' payment is confirmed, automatically issue any awaiting_payment license for that dancer."""
    if payment.payment_type != "licence" or payment.status != "confirmed":
        return None
    app = (
        db.query(LicenseApplication)
        .options(
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.disciplines),
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.club),
            joinedload(LicenseApplication.profile).joinedload(MemberProfile.user),
        )
        .filter(
            LicenseApplication.profile_id == payment.profile_id,
            LicenseApplication.status == "awaiting_payment",
        )
        .order_by(LicenseApplication.submitted_at.desc())
        .first()
    )
    if not app:
        return None
    from backend.routers.licenses import issue_license_after_payment
    actor_name = f"{actor.profile.first_name} {actor.profile.last_name}".strip() if actor.profile else actor.role
    return issue_license_after_payment(
        db, app, actor.id, actor_name, actor.role,
        payment_id=payment.id,
        comment=f"Paiement {payment.receipt_number} ({payment.method}) confirmé.",
        ip=ip,
    )


def _next_receipt_number(db: Session) -> str:
    year = datetime.now().year
    count = db.query(Payment).count() + 1
    while True:
        cand = f"REC-{year}-{count:04d}"
        if not db.query(Payment).filter(Payment.receipt_number == cand).first():
            return cand
        count += 1


def serialize_payment(p: Payment) -> dict:
    return {
        "id": p.id,
        "receipt_number": p.receipt_number,
        "profile_id": p.profile_id,
        "member_name": f"{p.profile.first_name} {p.profile.last_name}".strip() if p.profile else "—",
        "payment_type": p.payment_type,
        "event_id": p.event_id,
        "description": p.description,
        "amount": p.amount,
        "currency": p.currency,
        "method": p.method,
        "payer_phone": p.payer_phone,
        "external_reference": p.external_reference,
        "proof_url": f"/api/uploads/{p.proof_file_path}" if p.proof_file_path else None,
        "status": p.status,
        "validated_at": p.validated_at.isoformat() if p.validated_at else None,
        "treasurer_note": p.treasurer_note,
        "receipt_pdf_url": f"/api/finance/payments/{p.id}/receipt",
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


def _compute_summary(db: Session) -> dict:
    payments = db.query(Payment).all()
    expenses = db.query(Expense).all()
    confirmed = [p for p in payments if p.status == "confirmed"]
    pending = [p for p in payments if p.status == "pending"]

    total_revenue = round(sum(p.amount for p in confirmed), 2)
    pending_revenue = round(sum(p.amount for p in pending), 2)
    total_expenses = round(sum(e.amount for e in expenses), 2)

    by_type = {"licence": 0.0, "cotisation": 0.0, "evenement": 0.0, "autre": 0.0}
    by_method = {}
    for p in confirmed:
        by_type[p.payment_type] = round(by_type.get(p.payment_type, 0.0) + p.amount, 2)
        by_method[p.method] = round(by_method.get(p.method, 0.0) + p.amount, 2)

    return {
        "total_revenue": total_revenue,
        "pending_revenue": pending_revenue,
        "pending_count": len(pending),
        "total_expenses": total_expenses,
        "balance": round(total_revenue - total_expenses, 2),
        "revenue_by_type": by_type,
        "revenue_by_method": by_method,
        "currency": "USD",
    }


@router.get("/payment-info")
def get_payment_info(db: Session = Depends(get_db)):
    bank_info = {
        "bank_name": get_setting(db, "bank_name", settings.PAYMENT_BANK_NAME),
        "bank_holder": get_setting(db, "bank_holder", settings.PAYMENT_BANK_HOLDER),
        "bank_address": get_setting(db, "bank_address", settings.PAYMENT_BANK_ADDRESS),
        "bank_account": get_setting(db, "bank_account", settings.PAYMENT_BANK_ACCOUNT),
        "bank_iban": get_setting(db, "bank_iban", settings.PAYMENT_BANK_IBAN),
        "bank_swift": get_setting(db, "bank_swift", settings.PAYMENT_BANK_SWIFT),
        "bank_corresp_usd": get_setting(db, "bank_corresp_usd", settings.PAYMENT_BANK_CORRESP_USD),
        "bank_corresp_eur": get_setting(db, "bank_corresp_eur", settings.PAYMENT_BANK_CORRESP_EUR),
        "bank_online_url": get_setting(db, "bank_online_url", settings.PAYMENT_BANK_ONLINE_URL),
        "currency": "USD",
        "rib_pdf_url": "/api/finance/rib/pdf",
    }
    return {
        "license_fee_usd": float(get_setting(db, "license_fee_usd", "35")),
        "annual_membership_fee_usd": float(get_setting(db, "annual_membership_fee_usd", "50")),
        **bank_info,
        "bank": bank_info,
        "mobile_money": {
            "mpesa": get_setting(db, "mpesa_merchant", settings.PAYMENT_MPESA_MERCHANT),
            "airtel_money": get_setting(db, "airtel_merchant", settings.PAYMENT_AIRTEL_MERCHANT),
            "orange_money": get_setting(db, "orange_merchant", settings.PAYMENT_ORANGE_MERCHANT),
        },
    }


@router.get("/rib/pdf")
def download_official_rib_pdf(db: Session = Depends(get_db)):
    """Public/authenticated official FECODAS EquityBCDC Bank RIB PDF for bank transfers."""
    info = get_payment_info(db)
    pdf_bytes = generate_rib_pdf(info["bank"])
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="FECODAS_RIB_EquityBCDC.pdf"'},
    )


@router.get("/dashboard")
def finance_dashboard(
    user: User = Depends(require_roles("tresorier", "president", "vice_president", "secretaire_general", "observateur")),
    db: Session = Depends(get_db),
):
    return _compute_summary(db)


@router.get("/payments")
def list_payments(
    status_filter: Optional[str] = None,
    payment_type: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Payment).options(joinedload(Payment.profile))
    if user.role not in ("tresorier", "president", "vice_president", "secretaire_general", "observateur"):
        query = query.join(MemberProfile).filter(MemberProfile.user_id == user.id)
    if status_filter:
        query = query.filter(Payment.status == status_filter)
    if payment_type:
        query = query.filter(Payment.payment_type == payment_type)
    items = query.order_by(Payment.created_at.desc()).all()
    return [serialize_payment(p) for p in items]


@router.post("/payments")
def create_payment(
    payload: PaymentCreateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_write_access(user)
    target_profile = user.profile
    if payload.profile_id and user.role in ("tresorier", "president", "vice_president"):
        target_profile = db.query(MemberProfile).filter(MemberProfile.id == payload.profile_id).first()
    if not target_profile:
        raise HTTPException(status_code=404, detail="Profil payeur introuvable.")

    receipt_num = _next_receipt_number(db)
    # Card gateway in demo mode confirms immediately; bank transfer & mobile money wait for Treasurer verification unless recorded directly by Treasurer
    auto_confirm = (payload.method == "carte_bancaire") or (user.role in ("tresorier", "president", "vice_president") and payload.method == "especes")
    now = datetime.now(timezone.utc)

    p = Payment(
        receipt_number=receipt_num,
        profile_id=target_profile.id,
        payment_type=payload.payment_type,
        event_id=payload.event_id,
        description=payload.description.strip(),
        amount=round(payload.amount, 2),
        currency=payload.currency,
        method=payload.method,
        payer_phone=normalize_phone(payload.payer_phone),
        external_reference=payload.external_reference or (f"CARD-{receipt_num}" if payload.method == "carte_bancaire" else None),
        status="confirmed" if auto_confirm else "pending",
        validated_by=user.id if auto_confirm else None,
        validated_at=now if auto_confirm else None,
        treasurer_note="Confirmation passerelle carte bancaire (mode test/direct)." if payload.method == "carte_bancaire" else None,
    )
    db.add(p)
    db.flush()

    p.receipt_pdf_path = generate_receipt_pdf(p, target_profile)

    notify_member(
        db,
        target_profile,
        f"[FECODAS] Reçu de paiement {p.receipt_number}",
        f"Bonjour {target_profile.first_name}, votre paiement de {p.amount:.2f} {p.currency} ({p.description}) via {p.method} a été enregistré (Statut : {p.status}). Référence reçu : {p.receipt_number}.",
        related_entity=f"payment:{p.id}",
    )

    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=f"{user.profile.first_name} {user.profile.last_name}" if user.profile else user.role,
        actor_role=user.role,
        action="PAYMENT_CREATED",
        target_type="payment",
        target_id=str(p.id),
        details=f"Paiement {p.receipt_number} ({p.amount} {p.currency}, {p.method}, statut={p.status}).",
        ip_address=request.client.host if request.client else None,
    ))
    issued_app = _auto_issue_awaiting_license(db, p, user, ip=request.client.host if request.client else None)
    db.commit()
    db.refresh(p)
    res = serialize_payment(p)
    if issued_app:
        res["issued_license_number"] = issued_app.license_number
    return res


@router.post("/payments/{payment_id}/proof")
async def upload_payment_proof(
    payment_id: int,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_write_access(user)
    p = db.query(Payment).options(joinedload(Payment.profile)).filter(Payment.id == payment_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Paiement introuvable.")
    if user.role not in ("tresorier", "president", "vice_president") and p.profile.user_id != user.id:
        raise HTTPException(status_code=403, detail="Accès refusé.")

    raw = await file.read()
    filename = save_compressed_image(raw, prefix=f"proof_p{p.id}", max_size=(1200, 1200), quality=82)
    p.proof_file_path = filename
    db.commit()
    return {"proof_url": f"/api/uploads/{filename}"}


@router.post("/payments/{payment_id}/validate")
def validate_payment(
    payment_id: int,
    payload: PaymentValidationRequest,
    request: Request,
    user: User = Depends(require_roles("tresorier", "president", "vice_president", write_required=True)),
    db: Session = Depends(get_db),
):
    p = (
        db.query(Payment)
        .options(joinedload(Payment.profile).joinedload(MemberProfile.user))
        .filter(Payment.id == payment_id)
        .first()
    )
    if not p:
        raise HTTPException(status_code=404, detail="Paiement introuvable.")

    p.status = "confirmed" if payload.decision == "confirm" else "rejected"
    p.validated_by = user.id
    p.validated_at = datetime.now(timezone.utc)
    p.treasurer_note = payload.treasurer_note
    p.receipt_pdf_path = generate_receipt_pdf(p, p.profile)

    status_fr = "CONFIRMÉ par la Trésorerie" if p.status == "confirmed" else "REJETÉ par la Trésorerie"
    notify_member(
        db,
        p.profile,
        f"[FECODAS] Paiement {p.receipt_number} — {status_fr}",
        f"Bonjour {p.profile.first_name}, votre paiement de {p.amount:.2f} {p.currency} ({p.description}) est désormais {status_fr}. {payload.treasurer_note or ''}",
        related_entity=f"payment:{p.id}",
    )

    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=f"{user.profile.first_name} {user.profile.last_name}" if user.profile else user.role,
        actor_role=user.role,
        action="PAYMENT_VALIDATED",
        target_type="payment",
        target_id=str(p.id),
        details=f"Décision Trésorier sur {p.receipt_number} : {p.status}. Note : {payload.treasurer_note or '—'}",
        ip_address=request.client.host if request.client else None,
    ))
    issued_app = _auto_issue_awaiting_license(db, p, user, ip=request.client.host if request.client else None)
    db.commit()
    res = serialize_payment(p)
    if issued_app:
        res["issued_license_number"] = issued_app.license_number
    return res


@router.get("/payments/{payment_id}/receipt")
def download_receipt(
    payment_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p = db.query(Payment).options(joinedload(Payment.profile)).filter(Payment.id == payment_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Paiement introuvable.")
    if user.role not in ("tresorier", "president", "vice_president", "secretaire_general", "observateur") and p.profile.user_id != user.id:
        raise HTTPException(status_code=403, detail="Accès refusé à ce reçu.")

    filepath = GENERATED_PDFS_DIR / Path(p.receipt_pdf_path).name if p.receipt_pdf_path else None
    if not filepath or not filepath.exists():
        fname = generate_receipt_pdf(p, p.profile)
        p.receipt_pdf_path = fname
        db.commit()
        filepath = GENERATED_PDFS_DIR / fname
    return FileResponse(str(filepath), media_type="application/pdf", filename=f"Recu_{p.receipt_number}.pdf")


@router.get("/expenses")
def list_expenses(
    user: User = Depends(require_roles("tresorier", "president", "vice_president", "secretaire_general", "observateur")),
    db: Session = Depends(get_db),
):
    items = db.query(Expense).order_by(Expense.expense_date.desc()).all()
    return [
        {
            "id": e.id,
            "category": e.category,
            "description": e.description,
            "beneficiary": e.beneficiary,
            "amount": e.amount,
            "currency": e.currency,
            "expense_date": e.expense_date.isoformat(),
            "payment_method": e.payment_method,
            "reference": e.reference,
        }
        for e in items
    ]


@router.post("/expenses")
def create_expense(
    payload: ExpenseCreateRequest,
    request: Request,
    user: User = Depends(require_roles("tresorier", "president", "vice_president", write_required=True)),
    db: Session = Depends(get_db),
):
    e = Expense(
        category=payload.category,
        description=payload.description.strip(),
        beneficiary=payload.beneficiary,
        amount=round(payload.amount, 2),
        currency=payload.currency,
        expense_date=payload.expense_date,
        payment_method=payload.payment_method,
        reference=payload.reference,
        recorded_by=user.id,
    )
    db.add(e)
    db.flush()
    db.add(AuditLog(
        actor_user_id=user.id,
        actor_name=f"{user.profile.first_name} {user.profile.last_name}" if user.profile else user.role,
        actor_role=user.role,
        action="EXPENSE_RECORDED",
        target_type="expense",
        target_id=str(e.id),
        details=f"Dépense {e.category} : {e.amount} {e.currency} — {e.description}",
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {"id": e.id, "amount": e.amount, "description": e.description}


@router.get("/export/csv")
def export_finance_csv(
    user: User = Depends(require_roles("tresorier", "president", "vice_president", "secretaire_general", "observateur")),
    db: Session = Depends(get_db),
):
    payments = db.query(Payment).options(joinedload(Payment.profile)).order_by(Payment.created_at.desc()).all()
    expenses = db.query(Expense).order_by(Expense.expense_date.desc()).all()

    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(["Flux", "Référence", "Date", "Membre / Bénéficiaire", "Catégorie", "Libellé", "Méthode", "Statut", "Montant", "Devise"])
    for p in payments:
        writer.writerow([
            "RECETTE", p.receipt_number, p.created_at.strftime("%Y-%m-%d"),
            f"{p.profile.first_name} {p.profile.last_name}" if p.profile else "",
            p.payment_type, p.description, p.method, p.status, f"{p.amount:.2f}", p.currency,
        ])
    for e in expenses:
        writer.writerow([
            "DÉPENSE", e.reference or f"DEP-{e.id}", e.expense_date.isoformat(),
            e.beneficiary or "", e.category, e.description, e.payment_method, "confirmed", f"-{e.amount:.2f}", e.currency,
        ])

    return Response(
        content=out.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="FECODAS_Comptabilite.csv"'},
    )


@router.get("/export/excel")
def export_finance_excel(
    user: User = Depends(require_roles("tresorier", "president", "vice_president", "secretaire_general", "observateur")),
    db: Session = Depends(get_db),
):
    summary = _compute_summary(db)
    payments = db.query(Payment).options(joinedload(Payment.profile)).order_by(Payment.created_at.desc()).all()
    expenses = db.query(Expense).order_by(Expense.expense_date.desc()).all()

    wb = Workbook()
    ws_sum = wb.active
    ws_sum.title = "Synthèse"
    ws_sum.append(["Indicateur Comptable FECODAS", "Montant (USD)"])
    ws_sum.append(["Total Recettes Validées", summary["total_revenue"]])
    ws_sum.append(["Paiements En Attente", summary["pending_revenue"]])
    ws_sum.append(["Total Dépenses", summary["total_expenses"]])
    ws_sum.append(["Balance Nette", summary["balance"]])

    ws_rec = wb.create_sheet("Recettes")
    ws_rec.append(["Reçu", "Date", "Membre", "Type", "Description", "Méthode", "Référence", "Statut", "Montant", "Devise"])
    for p in payments:
        ws_rec.append([
            p.receipt_number, p.created_at.strftime("%Y-%m-%d %H:%M"),
            f"{p.profile.first_name} {p.profile.last_name}" if p.profile else "",
            p.payment_type, p.description, p.method, p.external_reference or "", p.status, p.amount, p.currency,
        ])

    ws_dep = wb.create_sheet("Dépenses")
    ws_dep.append(["Date", "Catégorie", "Bénéficiaire", "Description", "Méthode", "Référence", "Montant", "Devise"])
    for e in expenses:
        ws_dep.append([
            e.expense_date.isoformat(), e.category, e.beneficiary or "", e.description,
            e.payment_method, e.reference or "", e.amount, e.currency,
        ])

    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="FECODAS_Comptabilite.xlsx"'},
    )


@router.get("/export/pdf")
def export_finance_pdf(
    user: User = Depends(require_roles("tresorier", "president", "vice_president", "secretaire_general", "observateur")),
    db: Session = Depends(get_db),
):
    summary = _compute_summary(db)
    payments = db.query(Payment).options(joinedload(Payment.profile)).order_by(Payment.created_at.desc()).all()
    expenses = db.query(Expense).order_by(Expense.expense_date.desc()).all()
    pdf_bytes = generate_finance_report_pdf(summary, payments, expenses)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="FECODAS_Rapport_Financier.pdf"'},
    )
