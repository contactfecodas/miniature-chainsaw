import io
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

from backend.config import GENERATED_PDFS_DIR, UPLOADS_DIR

NAVY = colors.HexColor("#0A2463")
ROYAL = colors.HexColor("#164293")
GOLD = colors.HexColor("#E8A317")
RED = colors.HexColor("#D62839")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
LIGHT_BG = colors.HexColor("#F1F5F9")
GREEN = colors.HexColor("#15803D")


def _make_qr_reader(data: str) -> ImageReader:
    qr = qrcode.QRCode(version=2, box_size=8, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0A2463", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf)


def generate_license_pdf(profile, application, verify_url: str) -> str:
    """Generates the official FECODAS/WDSF Federal License PDF with QR code & photo."""
    safe_code = str(application.license_number).replace("/", "_").replace(" ", "_")
    filename = f"licence_{safe_code}.pdf"
    filepath = GENERATED_PDFS_DIR / filename

    c = canvas.Canvas(str(filepath), pagesize=A4)
    w, h = A4

    # Top institutional banner
    c.setFillColor(NAVY)
    c.rect(0, h - 42 * mm, w, 42 * mm, fill=1, stroke=0)
    c.setFillColor(GOLD)
    c.rect(0, h - 44 * mm, w, 2.5 * mm, fill=1, stroke=0)
    c.setFillColor(RED)
    c.rect(0, h - 45.5 * mm, w, 1.5 * mm, fill=1, stroke=0)

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(20 * mm, h - 18 * mm, "FECODAS")
    c.setFont("Helvetica", 10.5)
    c.drawString(20 * mm, h - 25 * mm, "Fédération Congolaise de Danses Sportives")
    c.setFillColor(GOLD)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(20 * mm, h - 32 * mm, "Membre affilié à la World DanceSport Federation (WDSF) — République Démocratique du Congo")

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 14)
    c.drawRightString(w - 20 * mm, h - 18 * mm, f"LICENCE OFFICIELLE {application.season_year}")
    c.setFont("Helvetica-Bold", 12)
    c.setFillColor(GOLD)
    c.drawRightString(w - 20 * mm, h - 27 * mm, f"N° {application.license_number}")

    # Card frame
    card_top = h - 55 * mm
    card_h = 128 * mm
    c.setFillColor(LIGHT_BG)
    c.setStrokeColor(NAVY)
    c.setLineWidth(1.2)
    c.roundRect(18 * mm, card_top - card_h, w - 36 * mm, card_h, 5 * mm, fill=1, stroke=1)

    # Photo box
    photo_x = 25 * mm
    photo_y = card_top - 52 * mm
    photo_w = 38 * mm
    photo_h = 44 * mm
    c.setFillColor(colors.white)
    c.setStrokeColor(GOLD)
    c.setLineWidth(1.5)
    c.rect(photo_x, photo_y, photo_w, photo_h, fill=1, stroke=1)

    drawn_photo = False
    if profile.photo_path:
        p_file = UPLOADS_DIR / Path(profile.photo_path).name
        if p_file.exists():
            try:
                c.drawImage(str(p_file), photo_x + 1, photo_y + 1, width=photo_w - 2, height=photo_h - 2, preserveAspectRatio=True, anchor="c")
                drawn_photo = True
            except Exception:
                drawn_photo = False
    if not drawn_photo:
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", 22)
        initials = ((profile.first_name[:1] if profile.first_name else "") + (profile.last_name[:1] if profile.last_name else "")).upper() or "FC"
        c.drawCentredString(photo_x + photo_w / 2, photo_y + photo_h / 2 - 6, initials)

    # Member details next to photo
    info_x = 70 * mm
    y = card_top - 13 * mm
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 15)
    full_name = f"{profile.last_name.upper()} {profile.first_name}".strip()
    if getattr(profile, "athlete_nickname", None):
        full_name += f' "{profile.athlete_nickname}"'
    c.drawString(info_x, y, full_name[:44])

    cat_map = {
        "danseur": "Danseur / Athlète",
        "staff_technique": "Staff Technique & Officiel",
        "staff_medical": "Staff Médical",
        "direction": "Direction / Bureau Exécutif",
    }
    y -= 8 * mm
    c.setFillColor(ROYAL)
    c.setFont("Helvetica-Bold", 10.5)
    cat_label = cat_map.get(profile.profile_category, profile.profile_category)
    if profile.sub_category:
        cat_label += f" — {profile.sub_category}"
    c.drawString(info_x, y, cat_label)

    disciplines = ", ".join(d.name for d in (profile.disciplines or [])) or "Non spécifié"
    club_name = profile.club.name if profile.club else "FECODAS — Rattachement Direct"
    valid_str = profile.license_valid_until.strftime("%d/%m/%Y") if profile.license_valid_until else f"31/12/{application.season_year}"

    scope_parts = []
    if getattr(application, "request_national_license", True):
        scope_parts.append("Nationale (FECODAS)")
    if getattr(application, "request_international_license", False):
        scope_parts.append("Internationale (WDSF)")
    scope_label = " + ".join(scope_parts) or "Nationale (FECODAS)"

    rows = [
        ("Numéro Licence :", application.license_number),
        ("Portée Licence :", scope_label),
        ("Club / Groupe :", club_name),
        ("Discipline(s) :", disciplines[:55]),
        ("Niveau / Fonction :", profile.level or profile.federation_function or "Membre affilié"),
        ("Nationalité :", profile.nationality or "Congolaise (RDC)"),
        ("Date de naissance :", profile.birth_date.strftime("%d/%m/%Y") if profile.birth_date else "—"),
        ("ID WDSF :", profile.wdsf_license_id or "Non attribué"),
        ("Validité :", f"Saison {application.season_year} (jusqu'au {valid_str})"),
    ]
    y -= 8 * mm
    for label, val in rows:
        c.setFillColor(MUTED)
        c.setFont("Helvetica-Bold", 8.8)
        c.drawString(info_x, y, label)
        c.setFillColor(SLATE)
        c.setFont("Helvetica", 9.2)
        c.drawString(info_x + 34 * mm, y, str(val)[:52])
        y -= 6 * mm

    # QR Code on bottom-left inside card
    qr_reader = _make_qr_reader(verify_url)
    qr_size = 34 * mm
    c.drawImage(qr_reader, photo_x + 2 * mm, card_top - card_h + 18 * mm, width=qr_size, height=qr_size)
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 7.5)
    c.drawCentredString(photo_x + 19 * mm, card_top - card_h + 13 * mm, "Scanner pour vérifier")
    c.drawCentredString(photo_x + 19 * mm, card_top - card_h + 9 * mm, "l'authenticité FECODAS")

    # Status pill
    c.setFillColor(GREEN)
    c.roundRect(info_x, card_top - card_h + 12 * mm, 52 * mm, 8.5 * mm, 2 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawCentredString(info_x + 26 * mm, card_top - card_h + 15 * mm, "LICENCE ACTIVE & VALIDE")

    # Validation traceability block (3-step cascade)
    trace_y = card_top - card_h - 14 * mm
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(20 * mm, trace_y, "Traçabilité des validations fédérales en cascade")
    c.setStrokeColor(GOLD)
    c.setLineWidth(1)
    c.line(20 * mm, trace_y - 2.5 * mm, w - 20 * mm, trace_y - 2.5 * mm)

    coach_date = application.coach_reviewed_at.strftime("%d/%m/%Y %H:%M") if application.coach_reviewed_at else "Validé"
    dt_date = application.dt_validated_at.strftime("%d/%m/%Y %H:%M") if application.dt_validated_at else "Validé"
    pres_date = application.president_validated_at.strftime("%d/%m/%Y %H:%M") if application.president_validated_at else datetime.utcnow().strftime("%d/%m/%Y %H:%M")

    c.setFillColor(SLATE)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(20 * mm, trace_y - 12 * mm, "1. Entraîneur / Coach")
    c.setFont("Helvetica", 8.5)
    c.drawString(20 * mm, trace_y - 18 * mm, f"Date : {coach_date}")
    if application.coach_comment:
        c.drawString(20 * mm, trace_y - 24 * mm, application.coach_comment[:34])

    c.setFont("Helvetica-Bold", 9)
    c.drawString(82 * mm, trace_y - 12 * mm, "2. Directeur Technique")
    c.setFont("Helvetica", 8.5)
    c.drawString(82 * mm, trace_y - 18 * mm, f"Date : {dt_date}")
    if application.dt_comment:
        c.drawString(82 * mm, trace_y - 24 * mm, application.dt_comment[:34])

    c.setFont("Helvetica-Bold", 9)
    c.drawString(142 * mm, trace_y - 12 * mm, "3. Président FECODAS")
    c.setFont("Helvetica", 8.5)
    c.drawString(142 * mm, trace_y - 18 * mm, f"Date : {pres_date}")
    if application.president_comment:
        c.drawString(142 * mm, trace_y - 24 * mm, application.president_comment[:34])

    if application.sg_validated_at:
        c.setFont("Helvetica-Oblique", 8.5)
        c.setFillColor(MUTED)
        c.drawString(22 * mm, trace_y - 32 * mm, f"Contrôle administratif Secrétariat Général effectué le {application.sg_validated_at.strftime('%d/%m/%Y à %H:%M UTC')}.")

    # Footer
    c.setStrokeColor(colors.HexColor("#CBD5E1"))
    c.line(20 * mm, 24 * mm, w - 20 * mm, 24 * mm)
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8)
    c.drawString(20 * mm, 18 * mm, f"Vérification officielle en ligne : {verify_url}")
    c.drawString(20 * mm, 13 * mm, "FECODAS — Fédération Congolaise de Danses Sportives | Kinshasa, RDC | Contact : contact.fecodas@gmail.com")

    c.showPage()
    c.save()
    return filename


def generate_member_card_pdf(profile, verify_url: str, card_code: str) -> str:
    """Generates an official FECODAS Member / Official Card PDF with Matricule & QR Code."""
    safe_code = str(card_code).replace("/", "_").replace(" ", "_")
    filename = f"carte_membre_{safe_code}.pdf"
    filepath = GENERATED_PDFS_DIR / filename

    c = canvas.Canvas(str(filepath), pagesize=A4)
    w, h = A4

    c.setFillColor(NAVY)
    c.rect(0, h - 42 * mm, w, 42 * mm, fill=1, stroke=0)
    c.setFillColor(GOLD)
    c.rect(0, h - 44 * mm, w, 2.5 * mm, fill=1, stroke=0)
    c.setFillColor(RED)
    c.rect(0, h - 45.5 * mm, w, 1.5 * mm, fill=1, stroke=0)

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(20 * mm, h - 18 * mm, "FECODAS")
    c.setFont("Helvetica", 10.5)
    c.drawString(20 * mm, h - 25 * mm, "Fédération Congolaise de Danses Sportives — Affiliée WDSF")
    c.setFillColor(GOLD)
    c.setFont("Helvetica-Bold", 13)
    c.drawRightString(w - 20 * mm, h - 18 * mm, "CARTE OFFICIELLE DE MEMBRE")
    c.setFont("Helvetica-Bold", 11)
    c.drawRightString(w - 20 * mm, h - 27 * mm, f"MATRICULE : {card_code}")

    card_top = h - 58 * mm
    card_h = 118 * mm
    c.setFillColor(LIGHT_BG)
    c.setStrokeColor(NAVY)
    c.setLineWidth(1.2)
    c.roundRect(18 * mm, card_top - card_h, w - 36 * mm, card_h, 5 * mm, fill=1, stroke=1)

    photo_x, photo_y, photo_w, photo_h = 25 * mm, card_top - 52 * mm, 38 * mm, 44 * mm
    c.setFillColor(colors.white)
    c.setStrokeColor(GOLD)
    c.rect(photo_x, photo_y, photo_w, photo_h, fill=1, stroke=1)
    drawn = False
    if profile.photo_path:
        p_file = UPLOADS_DIR / Path(profile.photo_path).name
        if p_file.exists():
            try:
                c.drawImage(str(p_file), photo_x + 1, photo_y + 1, width=photo_w - 2, height=photo_h - 2, preserveAspectRatio=True, anchor="c")
                drawn = True
            except Exception:
                drawn = False
    if not drawn:
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", 20)
        initials = ((profile.first_name[:1] if profile.first_name else "") + (profile.last_name[:1] if profile.last_name else "")).upper() or "FC"
        c.drawCentredString(photo_x + photo_w / 2, photo_y + photo_h / 2 - 6, initials)

    info_x = 70 * mm
    y = card_top - 15 * mm
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 16)
    full_name = f"{profile.last_name.upper()} {profile.first_name}".strip()
    if getattr(profile, "athlete_nickname", None):
        full_name += f' "{profile.athlete_nickname}"'
    c.drawString(info_x, y, full_name[:44])

    cat_map = {
        "danseur": "Danseur / Athlète",
        "staff_technique": "Staff Technique & Officiel",
        "staff_medical": "Staff Médical",
        "direction": "Direction / Bureau Exécutif",
    }
    y -= 8 * mm
    c.setFillColor(ROYAL)
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(info_x, y, f"{cat_map.get(profile.profile_category, profile.profile_category)} — {profile.sub_category or ''}")

    val_ok = bool(profile.user and (profile.user.validator_approved or profile.user.role in ("president", "vice_president")))
    rows = [
        ("Matricule / Code :", card_code),
        ("Fonction :", profile.federation_function or profile.sub_category or "Membre affilié"),
        ("Club / Région :", profile.club.name if profile.club else (profile.attachment_region or "FECODAS Direct")),
        ("Ville / Pays :", f"{profile.residence_city or 'Kinshasa'} ({profile.nationality or 'RDC'})"),
        ("Habilitation :", "Validateur Habilité (Présidence)" if val_ok else "Membre / Consultation"),
        ("Validité :", profile.license_valid_until.strftime("%d/%m/%Y") if profile.license_valid_until else f"31/12/{datetime.now().year}"),
    ]
    y -= 10 * mm
    for lbl, val in rows:
        c.setFillColor(MUTED)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(info_x, y, lbl)
        c.setFillColor(SLATE)
        c.setFont("Helvetica", 9.5)
        c.drawString(info_x + 34 * mm, y, str(val)[:50])
        y -= 7 * mm

    qr_reader = _make_qr_reader(verify_url)
    c.drawImage(qr_reader, photo_x + 2 * mm, card_top - card_h + 15 * mm, width=34 * mm, height=34 * mm)
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 7.5)
    c.drawCentredString(photo_x + 19 * mm, card_top - card_h + 10 * mm, "QR de vérification FECODAS")

    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8)
    c.drawString(20 * mm, 18 * mm, f"Vérification officielle en ligne : {verify_url}")
    c.drawString(20 * mm, 13 * mm, "FECODAS — Fédération Congolaise de Danses Sportives | Kinshasa, RDC | Contact : contact.fecodas@gmail.com")
    c.showPage()
    c.save()
    return filename


def generate_receipt_pdf(payment, profile) -> str:
    """Generates an official FECODAS accounting receipt PDF."""
    filename = f"recu_{payment.receipt_number}.pdf"
    filepath = GENERATED_PDFS_DIR / filename

    c = canvas.Canvas(str(filepath), pagesize=A4)
    w, h = A4

    c.setFillColor(NAVY)
    c.rect(0, h - 34 * mm, w, 34 * mm, fill=1, stroke=0)
    c.setFillColor(GOLD)
    c.rect(0, h - 36 * mm, w, 2 * mm, fill=1, stroke=0)

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(20 * mm, h - 16 * mm, "FECODAS — REÇU OFFICIEL DE PAIEMENT")
    c.setFont("Helvetica", 10)
    c.drawString(20 * mm, h - 24 * mm, "Fédération Congolaise de Danses Sportives — Trésorerie Générale")
    c.setFillColor(GOLD)
    c.setFont("Helvetica-Bold", 12)
    c.drawRightString(w - 20 * mm, h - 20 * mm, f"N° {payment.receipt_number}")

    y = h - 52 * mm
    method_labels = {
        "mpesa": "Mobile Money — M-Pesa RDC",
        "airtel_money": "Mobile Money — Airtel Money RDC",
        "orange_money": "Mobile Money — Orange Money RDC",
        "carte_bancaire": "Carte Bancaire / Passerelle",
        "virement_bancaire": "Virement / Dépôt Bancaire",
        "especes": "Espèces (Caisse FECODAS)",
    }
    status_labels = {
        "confirmed": "PAYÉ & VALIDÉ PAR LA TRÉSORERIE",
        "pending": "EN ATTENTE DE VALIDATION TRÉSORIER",
        "rejected": "REJETÉ",
    }

    details = [
        ("Date d'émission :", payment.created_at.strftime("%d/%m/%Y à %H:%M UTC")),
        ("Membre / Payeur :", f"{profile.first_name} {profile.last_name}".strip()),
        ("Contact :", profile.email or profile.phone_primary or "—"),
        ("Catégorie de paiement :", payment.payment_type.upper()),
        ("Libellé :", payment.description),
        ("Mode de règlement :", method_labels.get(payment.method, payment.method)),
        ("Référence transaction :", payment.external_reference or "—"),
        ("Téléphone payeur :", payment.payer_phone or "—"),
        ("Statut comptable :", status_labels.get(payment.status, payment.status)),
    ]

    for lbl, val in details:
        c.setFillColor(MUTED)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(22 * mm, y, lbl)
        c.setFillColor(SLATE)
        c.setFont("Helvetica", 10.5)
        c.drawString(75 * mm, y, str(val)[:62])
        y -= 9 * mm

    # Total box
    y -= 6 * mm
    c.setFillColor(LIGHT_BG)
    c.setStrokeColor(NAVY)
    c.roundRect(22 * mm, y - 16 * mm, w - 44 * mm, 22 * mm, 3 * mm, fill=1, stroke=1)
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 13)
    c.drawString(30 * mm, y - 7 * mm, "MONTANT TOTAL :")
    c.setFillColor(GREEN if payment.status == "confirmed" else ROYAL)
    c.setFont("Helvetica-Bold", 18)
    c.drawRightString(w - 30 * mm, y - 8 * mm, f"{payment.amount:,.2f} {payment.currency}")

    if payment.treasurer_note:
        c.setFillColor(MUTED)
        c.setFont("Helvetica-Oblique", 9.5)
        c.drawString(22 * mm, y - 28 * mm, f"Note Trésorerie : {payment.treasurer_note[:90]}")

    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8.5)
    c.drawString(22 * mm, 20 * mm, "Document comptable officiel FECODAS | Contact fédération : contact.fecodas@gmail.com")
    c.showPage()
    c.save()
    return filename


def generate_calendar_pdf(events: List, title: str = "Calendrier Officiel FECODAS & WDSF") -> bytes:
    """Generates a clean institutional landscape PDF of the events calendar."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleCustom", parent=styles["Title"], textColor=NAVY, fontSize=16, spaceAfter=4)
    sub_style = ParagraphStyle("SubCustom", parent=styles["Normal"], textColor=MUTED, fontSize=9.5, spaceAfter=12)
    cell_style = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=8.5, leading=11)

    story = [
        Paragraph(f"FECODAS — {title}", title_style),
        Paragraph(f"Fédération Congolaise de Danses Sportives (Affiliée WDSF) — Contact : contact.fecodas@gmail.com — Export du {datetime.now().strftime('%d/%m/%Y')}", sub_style),
    ]

    data = [["Date", "Événement", "Type", "Source", "Lieu / Pays", "Disciplines", "Frais"]]
    for ev in events:
        d_str = ev.start_date.strftime("%d/%m/%Y")
        if ev.end_date and ev.end_date.date() != ev.start_date.date():
            d_str += f" → {ev.end_date.strftime('%d/%m/%Y')}"
        data.append([
            Paragraph(d_str, cell_style),
            Paragraph(f"<b>{ev.title}</b>", cell_style),
            Paragraph(ev.event_type, cell_style),
            Paragraph(ev.source, cell_style),
            Paragraph(f"{ev.location} ({ev.country})", cell_style),
            Paragraph(ev.disciplines_text or "Toutes", cell_style),
            Paragraph(f"{ev.fee_amount:.0f} {ev.currency}" if ev.fee_amount else "Gratuit", cell_style),
        ])

    tbl = Table(data, colWidths=[35 * mm, 72 * mm, 26 * mm, 22 * mm, 48 * mm, 44 * mm, 20 * mm], repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(tbl)
    doc.build(story)
    return buf.getvalue()


def generate_finance_report_pdf(summary: dict, payments: List, expenses: List) -> bytes:
    """Generates a financial accounting audit PDF for Treasurer / President / Ministry."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Title"], textColor=NAVY, fontSize=15, spaceAfter=4)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], textColor=ROYAL, fontSize=12, spaceBefore=12, spaceAfter=6)
    cell = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=8.5, leading=11)

    story = [
        Paragraph("FECODAS — Rapport Financier & Comptable", h1),
        Paragraph(f"Généré le {datetime.now().strftime('%d/%m/%Y à %H:%M')} — Devise principale : USD", styles["Normal"]),
        Spacer(1, 6 * mm),
    ]

    kpi_data = [
        ["Total Recettes Validées", "Paiements En Attente", "Total Dépenses", "Balance Nette"],
        [
            f"{summary['total_revenue']:,.2f} USD",
            f"{summary['pending_revenue']:,.2f} USD",
            f"{summary['total_expenses']:,.2f} USD",
            f"{summary['balance']:,.2f} USD",
        ],
    ]
    kpi_tbl = Table(kpi_data, colWidths=[45 * mm, 45 * mm, 45 * mm, 45 * mm])
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("BACKGROUND", (0, 1), (-1, 1), LIGHT_BG),
        ("TEXTCOLOR", (0, 1), (-1, 1), NAVY),
        ("GRID", (0, 0), (-1, -1), 0.5, NAVY),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(kpi_tbl)

    story.append(Paragraph("Recettes (Licences, Cotisations, Événements)", h2))
    p_rows = [["Reçu", "Date", "Type", "Libellé", "Méthode", "Statut", "Montant"]]
    for p in payments[:80]:
        p_rows.append([
            Paragraph(p.receipt_number, cell),
            Paragraph(p.created_at.strftime("%d/%m/%Y"), cell),
            Paragraph(p.payment_type, cell),
            Paragraph(p.description[:45], cell),
            Paragraph(p.method, cell),
            Paragraph(p.status, cell),
            Paragraph(f"{p.amount:,.2f} {p.currency}", cell),
        ])
    p_tbl = Table(p_rows, colWidths=[26 * mm, 20 * mm, 18 * mm, 48 * mm, 24 * mm, 20 * mm, 24 * mm], repeatRows=1)
    p_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ROYAL),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
    ]))
    story.append(p_tbl)

    story.append(Paragraph("Dépenses Fédérales", h2))
    e_rows = [["Date", "Catégorie", "Bénéficiaire", "Description", "Montant"]]
    for e in expenses[:80]:
        e_rows.append([
            Paragraph(e.expense_date.strftime("%d/%m/%Y"), cell),
            Paragraph(e.category, cell),
            Paragraph(e.beneficiary or "—", cell),
            Paragraph(e.description[:55], cell),
            Paragraph(f"{e.amount:,.2f} {e.currency}", cell),
        ])
    e_tbl = Table(e_rows, colWidths=[22 * mm, 28 * mm, 38 * mm, 66 * mm, 26 * mm], repeatRows=1)
    e_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), RED),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
    ]))
    story.append(e_tbl)

    doc.build(story)
    return buf.getvalue()


def generate_registry_pdf(athletes: List[dict], officiels: List[dict], direction: List[dict]) -> bytes:
    """Generates the official FECODAS National Registry PDF (3 Books: Athletes, Officials, Direction)."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("RegH1", parent=styles["Title"], textColor=NAVY, fontSize=16, spaceAfter=3)
    h2 = ParagraphStyle("RegH2", parent=styles["Heading2"], textColor=ROYAL, fontSize=12, spaceBefore=10, spaceAfter=5)
    sub = ParagraphStyle("RegSub", parent=styles["Normal"], textColor=MUTED, fontSize=9, spaceAfter=10)
    cell = ParagraphStyle("RegCell", parent=styles["Normal"], fontSize=8, leading=10.5)

    story = [
        Paragraph("FECODAS — REGISTRE NATIONAL OFFICIEL", h1),
        Paragraph(
            f"Fédération Congolaise de Danses Sportives (Affiliée WDSF) — Contact : contact.fecodas@gmail.com — Édition du {datetime.now().strftime('%d/%m/%Y à %H:%M')}",
            sub,
        ),
    ]

    def _add_table(title_text, headers, rows, widths):
        story.append(Paragraph(title_text, h2))
        if not rows:
            story.append(Paragraph("<i>Aucune entrée enregistrée dans cette section.</i>", cell))
            return
        data = [headers] + [[Paragraph(str(v or "—"), cell) for v in r] for r in rows]
        tbl = Table(data, colWidths=widths, repeatRows=1)
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8.5),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(tbl)

    _add_table(
        f"Livre I — Athlètes & Danseurs ({len(athletes)})",
        ["N° Licence", "Nom & Prénom", "Surnom", "Ville", "Club", "Disciplines", "Niveau / WDSF", "Statut"],
        [
            [
                a["license_number"] or "En cours", a["full_name"], a["athlete_nickname"] or "—",
                a["city"], a["club"], ", ".join(a["disciplines"]) or "—",
                f"{a['level'] or '—'} / {a['wdsf_license_id'] or '—'}", a["license_status"],
            ]
            for a in athletes
        ],
        [38 * mm, 44 * mm, 28 * mm, 24 * mm, 40 * mm, 42 * mm, 32 * mm, 21 * mm],
    )

    _add_table(
        f"Livre II — Officiels (Staff Technique & Médical) ({len(officiels)})",
        ["Matricule", "Nom & Prénom", "Catégorie", "Fonction", "Rôle", "Habilité", "Contact"],
        [
            [
                o["official_matricule"] or "En attente", o["full_name"], o["category"],
                o["function"], o["role"] or "—", "Oui" if o["validator_approved"] else "Non",
                o["email"] or o["phone"] or "—",
            ]
            for o in officiels
        ],
        [28 * mm, 48 * mm, 32 * mm, 52 * mm, 34 * mm, 18 * mm, 57 * mm],
    )

    _add_table(
        f"Livre III — Membres de la Direction ({len(direction)})",
        ["Matricule", "Nom & Prénom", "Fonction au Bureau", "Rôle", "Ville", "Contact Officiel"],
        [
            [
                d["official_matricule"] or "—", d["full_name"], d["function"],
                d["role"] or "—", d["city"], f"{d['email'] or '—'} / {d['phone'] or '—'}",
            ]
            for d in direction
        ],
        [28 * mm, 48 * mm, 64 * mm, 34 * mm, 28 * mm, 67 * mm],
    )

    doc.build(story)
    return buf.getvalue()
