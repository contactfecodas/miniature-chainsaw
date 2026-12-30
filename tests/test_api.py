import io
import os
import tempfile
import urllib.parse
from datetime import datetime, timedelta

_TEST_DB = os.path.join(tempfile.gettempdir(), "fecodas_pytest_isolated.db")
if os.path.exists(_TEST_DB):
    os.remove(_TEST_DB)
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB.replace(os.sep, '/')}"

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from PIL import Image

from backend.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def login(client: TestClient, identifier: str, password: str) -> dict:
    r = client.post("/api/auth/login", json={"identifier": identifier, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _make_sample_jpeg() -> bytes:
    img = Image.new("RGB", (200, 200), color=(10, 36, 99))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_clean_production_seed_only_two_privileged_accounts(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/").status_code == 200

    # President Guissy MUANGA (is_admin=False) & Vice-President Théo MATETA (ONLY Admin: is_admin=True)!
    h_pres = login(client, "07 53 28 42 03", "Fecodas2026!")
    members = client.get("/api/members", headers=h_pres).json()
    assert len(members) == 2
    roles = {m["role"] for m in members}
    assert roles == {"president", "vice_president"}
    admins = [m for m in members if m["is_admin"]]
    assert len(admins) == 1 and admins[0]["first_name"] == "Théo" and admins[0]["last_name"] == "MATETA"

    # Verify Théo MATETA creates his own private password via activation code
    r_req = client.post("/api/auth/setup-password/request", json={"identifier": "0628094966"})
    assert r_req.status_code == 200
    r_conf = client.post("/api/auth/setup-password/confirm", json={
        "identifier": "0628094966",
        "code": r_req.json()["demo_code"],
        "new_password": "TheoPrivatePassword2026!",
    })
    assert r_conf.status_code == 200
    assert r_conf.json()["user"]["must_change_password"] is False
    assert client.post("/api/auth/login", json={"identifier": "tmateta.feco@gmail.com", "password": "Fecodas2026!"}).status_code == 401
    assert client.post("/api/auth/login", json={"identifier": "tmateta.feco@gmail.com", "password": "TheoPrivatePassword2026!"}).status_code == 200


def test_self_registration_official_approval_and_sequential_validation(client):
    h_pres = login(client, "spdservs@gmail.com", "Fecodas2026!")
    h_vp = login(client, "tmateta.feco@gmail.com", "TheoPrivatePassword2026!")

    # 1. DT registers his own account with his own password -> pending_approval
    r_dt_reg = client.post("/api/auth/register", json={
        "email": "khevinnemakengo52@gmail.com",
        "phone": "+243907773402",
        "password": "DtOwnPassword2026!",
        "first_name": "Khevinne",
        "last_name": "Makengo",
        "profile_category": "staff_technique",
        "requested_role": "directeur_technique",
    })
    assert r_dt_reg.status_code == 201
    dt_uid = r_dt_reg.json()["user"]["id"]
    assert r_dt_reg.json()["user"]["account_status"] == "pending_approval"

    # 2. SG registers his own account with his own password -> pending_approval
    r_sg_reg = client.post("/api/auth/register", json={
        "email": "fistondimoke@gmail.com",
        "phone": "+243821738706",
        "password": "SgOwnPassword2026!",
        "first_name": "Fiston",
        "last_name": "Dimoke",
        "profile_category": "direction",
        "requested_role": "secretaire_general",
    })
    assert r_sg_reg.status_code == 201
    sg_uid = r_sg_reg.json()["user"]["id"]

    # 3. Trésorier registers his own account
    r_tr_reg = client.post("/api/auth/register", json={
        "email": "tresorier.real@fecodas.cd",
        "password": "TresOwnPassword2026!",
        "first_name": "Didier",
        "last_name": "Kabila",
        "profile_category": "direction",
        "requested_role": "tresorier",
    })
    assert r_tr_reg.status_code == 201
    tr_uid = r_tr_reg.json()["user"]["id"]

    # 4. Two dancers register themselves with their own passwords (phone-only + email)
    r_d1 = client.post("/api/auth/register", json={
        "phone": "+243819112233",
        "password": "Dancer1Password!",
        "first_name": "Merveille",
        "last_name": "Banza",
        "profile_category": "danseur",
    })
    assert r_d1.status_code == 201
    h_d1 = login(client, "+243819112233", "Dancer1Password!")

    r_d2 = client.post("/api/auth/register", json={
        "email": "grace@danse.cd",
        "password": "Dancer2Password!",
        "first_name": "Grâce",
        "last_name": "Ilunga",
        "profile_category": "danseur",
    })
    assert r_d2.status_code == 201
    h_d2 = login(client, "grace@danse.cd", "Dancer2Password!")

    # Dancer fills profile (Salsa + Breaking, nickname, passport encrypted, photo)
    catalog = client.get("/api/members/catalog").json()
    salsa = next(d for d in catalog["disciplines"] if d["code"] == "SALSA")
    breaking = next(d for d in catalog["disciplines"] if d["code"] == "BREAKING")
    r_upd = client.put("/api/members/me", headers=h_d1, json={
        "athlete_nickname": "B-Girl KinQueen",
        "residence_city": "Kinshasa",
        "id_doc_type": "passeport",
        "id_doc_number": "OP99887766",
        "discipline_ids": [breaking["id"], salsa["id"]],
        "level": "Élite / National",
        "request_national_license": True,
        "request_international_license": True,
    })
    assert r_upd.status_code == 200
    d1_profile_id = r_upd.json()["id"]
    jpg = _make_sample_jpeg()
    assert client.post("/api/members/me/photo", headers=h_d1, files={"file": ("p.jpg", jpg, "image/jpeg")}).status_code == 200
    assert client.post("/api/members/me/id-document", headers=h_d1, files={"file": ("id.jpg", jpg, "image/jpeg")}).status_code == 200

    # Dancer 1 submits license application -> pending_step1
    r_app = client.post("/api/licenses/apply", headers=h_d1, json={
        "season_year": 2026,
        "request_national_license": True,
        "request_international_license": True,
        "response_channel": "whatsapp",
    })
    assert r_app.status_code == 200
    app_id = r_app.json()["id"]
    assert r_app.json()["status"] == "pending_step1"

    # Unapproved DT CANNOT validate yet (403)
    h_dt_unapproved = login(client, "khevinnemakengo52@gmail.com", "DtOwnPassword2026!")
    assert client.post(f"/api/licenses/{app_id}/validate-step1", headers=h_dt_unapproved, json={"decision": "approve"}).status_code == 403

    # President cannot bypass Step 1 into Step 2 (strictly sequential!)
    assert client.post(f"/api/licenses/{app_id}/validate-step2", headers=h_pres, json={"decision": "approve"}).status_code == 400

    # President & Vice-President approve DT, SG, and Treasurer accounts!
    assert client.post(f"/api/members/users/{dt_uid}/approve-account", headers=h_vp, json={"approved": True}).status_code == 200
    assert client.post(f"/api/members/users/{sg_uid}/approve-account", headers=h_pres, json={"approved": True}).status_code == 200
    assert client.post(f"/api/members/users/{tr_uid}/approve-account", headers=h_vp, json={"approved": True}).status_code == 200

    h_dt = login(client, "khevinnemakengo52@gmail.com", "DtOwnPassword2026!")
    h_sg = login(client, "fistondimoke@gmail.com", "SgOwnPassword2026!")
    h_tr = login(client, "tresorier.real@fecodas.cd", "TresOwnPassword2026!")

    # Dossier isolation checks:
    # - Dancer 2 cannot see Dancer 1
    assert client.get(f"/api/members/{d1_profile_id}", headers=h_d2).status_code == 403
    # - SG cannot see President or VP
    sg_list = client.get("/api/members", headers=h_sg).json()
    assert not any(m["role"] in ("president", "vice_president") for m in sg_list)
    assert any(m["role"] == "directeur_technique" for m in sg_list)
    # - DT sees dancers filtered by Salsa
    salsa_list = client.get(f"/api/members?category=danseur&discipline_id={salsa['id']}", headers=h_dt).json()
    assert len(salsa_list) == 1 and salsa_list[0]["id"] == d1_profile_id

    # SEQUENTIAL VALIDATION:
    # Step 1: DT validates first -> pending_step2
    r_s1 = client.post(f"/api/licenses/{app_id}/validate-step1", headers=h_dt, json={"decision": "approve", "comment": "Validé par DT"})
    assert r_s1.status_code == 200 and r_s1.json()["status"] == "pending_step2"

    # Step 2: SG (or President/VP) validates second -> awaiting_payment + message sent to dancer!
    r_s2 = client.post(f"/api/licenses/{app_id}/validate-step2", headers=h_sg, json={"decision": "approve", "comment": "Confirmé par SG"})
    assert r_s2.status_code == 200 and r_s2.json()["status"] == "awaiting_payment"

    # Step 3: Paiements & Trésorerie visible by Admin, Président, Vice-Président, and SG ONLY!
    for allowed_fin in (h_vp, h_pres, h_sg):
        assert client.get("/api/finance/dashboard", headers=allowed_fin).status_code == 200
        assert client.get("/api/finance/payments", headers=allowed_fin).status_code == 200
    # Other non-admin roles (Dancer, DT, etc.) get 403 on /api/finance/*
    for non_fin in (h_d1, h_dt):
        assert client.get("/api/finance/dashboard", headers=non_fin).status_code == 403
        assert client.get("/api/finance/payments", headers=non_fin).status_code == 403

    # Admin (Toussaint MATETA) records & confirms dancer's payment -> license FCD/BR/KIN/... issued + PDF + QR + mobile card!
    r_pay = client.post("/api/finance/payments", headers=h_vp, json={
        "profile_id": d1_profile_id,
        "payment_type": "licence",
        "description": "Licence FECODAS 2026",
        "amount": 35.0,
        "method": "mpesa",
        "payer_phone": "+243819112233",
        "external_reference": "MPESA-PROD-001",
    })
    assert r_pay.status_code == 200
    r_pconf = client.post(f"/api/finance/payments/{r_pay.json()['id']}/validate", headers=h_vp, json={"decision": "confirm"})
    assert r_pconf.status_code == 200
    lic_num = r_pconf.json()["issued_license_number"]
    assert lic_num and lic_num.startswith(("FCD/BR/KIN/", "FCD/SA/KIN/")) and lic_num.endswith("-0001")

    # Public QR verify + Mobile Card + Categorized Excel Export
    assert client.get(f"/api/licenses/verify/{urllib.parse.quote(lic_num, safe='')}").json()["valid"] is True
    assert client.get("/api/licenses/my-card", headers=h_d1).json()["qr_data_uri"].startswith("data:image/png;base64,")
    assert client.get("/api/licenses/my-card/pdf", headers=h_d1).content.startswith(b"%PDF")
    wb = load_workbook(io.BytesIO(client.get("/api/members/export/excel", headers=h_pres).content))
    assert wb.sheetnames == ["Synthèse", "Danseurs_Athletes", "Staff_Technique", "Staff_Medical", "Direction_Bureau"]

    # Official FECODAS Registry (3 Books: Athletes, Officials, Direction)
    # Allowed: President, VP, SG, DT, Coaches
    for hdrs in (h_pres, h_vp, h_sg, h_dt):
        r_reg = client.get("/api/registry", headers=hdrs)
        assert r_reg.status_code == 200
        assert "books" in r_reg.json()
        assert len(r_reg.json()["books"]["athletes"]) >= 1

    # President sees all 3 books including Direction (President + VP + SG + Treasurer)
    pres_reg = client.get("/api/registry", headers=h_pres).json()
    assert len(pres_reg["books"]["direction"]) >= 2
    assert len(pres_reg["books"]["officiels"]) >= 1

    # Registry PDF & Excel exports
    assert client.get("/api/registry/export/pdf", headers=h_pres).content.startswith(b"%PDF")
    wb_reg = load_workbook(io.BytesIO(client.get("/api/registry/export/excel", headers=h_pres).content))
    assert wb_reg.sheetnames == ["Synthese_Registre", "Livre1_Athletes_Danseurs", "Livre2_Officiels", "Livre3_Direction"]

    # Other roles (Dancer, Treasurer) do NOT have Registry access yet (403)
    assert client.get("/api/registry", headers=h_d1).status_code == 403
    assert client.get("/api/registry", headers=h_tr).status_code == 403


def test_cards_ministry_header_validity_rules_and_league_validation(client):
    h_pres = login(client, "spdservs@gmail.com", "Fecodas2026!")
    h_sg = login(client, "fistondimoke@gmail.com", "SgOwnPassword2026!")
    h_tr = login(client, "tresorier.real@fecodas.cd", "TresOwnPassword2026!")

    # 1. President & SG cards: DRC + Ministry headers, NO "Compte Privilégié", NO club/city, NO expiry!
    for hdrs in (h_pres, h_sg):
        card = client.get("/api/licenses/my-card", headers=hdrs).json()
        assert card["country_header"] == "RÉPUBLIQUE DÉMOCRATIQUE DU CONGO"
        assert card["ministry_header"] == "MINISTÈRE DES SPORTS ET LOISIRS"
        assert "Privilégié" not in (card["function"] or "")
        assert card["is_direction_national"] is True
        assert card["club"] is None
        assert card["city"] is None
        assert card["no_expiry"] is True
        assert card["valid_until"] is None
        assert client.get("/api/licenses/my-card/pdf", headers=hdrs).content.startswith(b"%PDF")

    # 2. League President (Ligue de Lubumbashi) registers -> approved by President -> 1-year validity!
    r_pl = client.post("/api/auth/register", json={
        "email": "pres.lubumbashi@fecodas.cd",
        "phone": "+243991234567",
        "password": "LiguePassword2026!",
        "first_name": "Jean-Luc",
        "last_name": "Katumbi",
        "profile_category": "staff_technique",
        "requested_role": "president_ligue",
        "league_name": "Ligue de Lubumbashi (Haut-Katanga)",
    })
    assert r_pl.status_code == 201
    pl_uid = r_pl.json()["user"]["id"]
    assert client.post(f"/api/members/users/{pl_uid}/approve-account", headers=h_pres, json={"approved": True}).status_code == 200
    h_pl = login(client, "pres.lubumbashi@fecodas.cd", "LiguePassword2026!")

    pl_card = client.get("/api/licenses/my-card", headers=h_pl).json()
    assert pl_card["no_expiry"] is False
    assert pl_card["valid_until"] is not None
    assert pl_card["league_name"] == "Ligue de Lubumbashi (Haut-Katanga)"
    assert "Président de la Ligue" in pl_card["function"]
    assert client.get("/api/licenses/my-card/pdf", headers=h_pl).content.startswith(b"%PDF")

    # 3. Dancer / Artiste in Ligue de Lubumbashi registers & applies for license
    r_dl = client.post("/api/auth/register", json={
        "email": "danseur.lubumbashi@fecodas.cd",
        "password": "LubuDancer2026!",
        "first_name": "Cédric",
        "last_name": "Mwamba",
        "profile_category": "danseur",
        "sub_category": "Artiste",
        "league_name": "Ligue de Lubumbashi (Haut-Katanga)",
    })
    assert r_dl.status_code == 201
    h_dl = login(client, "danseur.lubumbashi@fecodas.cd", "LubuDancer2026!")
    catalog = client.get("/api/members/catalog").json()
    assert "Ligue de Lubumbashi (Haut-Katanga)" in catalog["leagues"]
    assert "Artiste" in catalog["categories"]["danseur"]["sub_categories"]

    # BEFORE PAYMENT: Dancer/Artiste CANNOT download license PDF or active QR -> hatched card + oblique bar "DEMANDE EN COURS"!
    unpaid_card = client.get("/api/licenses/my-card", headers=h_dl).json()
    assert unpaid_card["can_download_license"] is False
    assert unpaid_card["payment_required"] is True
    assert unpaid_card["hatched_card"] is True
    assert unpaid_card["oblique_bar_text"] == "DEMANDE EN COURS"
    assert unpaid_card["oblique_watermark"] is True
    assert unpaid_card["card_code"] == "DEMANDE EN COURS"
    assert unpaid_card["pdf_url"] is None
    assert unpaid_card["qr_data_uri"] is None
    assert unpaid_card["function"] == "Artiste"
    assert client.get("/api/licenses/my-card/pdf", headers=h_dl).status_code == 403

    hiphop = next(d for d in catalog["disciplines"] if d["code"] == "HIPHOP")
    assert client.put("/api/members/me", headers=h_dl, json={
        "residence_city": "Lubumbashi",
        "league_name": "Ligue de Lubumbashi (Haut-Katanga)",
        "discipline_ids": [hiphop["id"]],
        "level": "Régional",
    }).status_code == 200

    r_app = client.post("/api/licenses/apply", headers=h_dl, json={
        "season_year": 2026,
        "request_national_license": True,
        "request_international_license": False,
        "response_channel": "email",
    })
    assert r_app.status_code == 200
    app_id = r_app.json()["id"]

    # Step 1 in Province (Lubumbashi): DT (Kinshasa) CANNOT bypass Président de la Ligue -> 403!
    h_dt = login(client, "khevinnemakengo52@gmail.com", "DtOwnPassword2026!")
    assert client.post(f"/api/licenses/{app_id}/validate-step1", headers=h_dt, json={"decision": "approve"}).status_code == 403

    # Step 1 validated by Président de la Ligue (Ligue de Lubumbashi)!
    r_s1 = client.post(f"/api/licenses/{app_id}/validate-step1", headers=h_pl, json={"decision": "approve", "comment": "OK Ligue Lubumbashi"})
    assert r_s1.status_code == 200 and r_s1.json()["status"] == "pending_step2"

    # Step 2 validated by SG -> awaiting_payment (still BLOCKED from downloading before payment!)
    r_s2 = client.post(f"/api/licenses/{app_id}/validate-step2", headers=h_sg, json={"decision": "approve", "comment": "Validé SG National"})
    assert r_s2.status_code == 200 and r_s2.json()["status"] == "awaiting_payment"
    assert client.get("/api/licenses/my-card/pdf", headers=h_dl).status_code == 403
    assert client.get(f"/api/licenses/{app_id}/pdf", headers=h_dl).status_code == 403

    # Payment confirmed by Admin (Toussaint MATETA) -> 1-year license issued with Lubumbashi city code & league
    h_vp = login(client, "tmateta.feco@gmail.com", "TheoPrivatePassword2026!")
    dl_pid_pay = client.get("/api/members/me", headers=h_dl).json()["id"]
    r_pay = client.post("/api/finance/payments", headers=h_vp, json={
        "profile_id": dl_pid_pay,
        "payment_type": "licence",
        "description": "Licence Ligue Lubumbashi 2026",
        "amount": 35.0,
        "method": "airtel_money",
        "external_reference": "AIRTEL-LUB-001",
    })
    assert r_pay.status_code == 200
    r_conf = client.post(f"/api/finance/payments/{r_pay.json()['id']}/validate", headers=h_vp, json={"decision": "confirm"})
    assert r_conf.status_code == 200
    assert r_conf.json()["issued_license_number"].startswith("FCD/HH/LUB/")

    dl_card = client.get("/api/licenses/my-card", headers=h_dl).json()
    assert dl_card["country_header"] == "RÉPUBLIQUE DÉMOCRATIQUE DU CONGO"
    assert dl_card["ministry_header"] == "MINISTÈRE DES SPORTS ET LOISIRS"
    assert dl_card["is_direction_national"] is False
    assert dl_card["league_name"] == "Ligue de Lubumbashi (Haut-Katanga)"
    assert dl_card["club"] is not None and dl_card["city"] == "Lubumbashi"
    assert dl_card["no_expiry"] is False and dl_card["valid_until"] is not None
    assert client.get("/api/licenses/my-card/pdf", headers=h_dl).content.startswith(b"%PDF")

    # 4. Official EquityBCDC Bank RIB + PDF + FECODAS Stamp Assets
    pay_info = client.get("/api/finance/payment-info").json()
    assert "Equity" in pay_info["bank_name"]
    assert pay_info["bank_account"] == "00011150-511200274619204"
    assert pay_info["bank_swift"] == "BCDCCDKIXXX"
    assert "CITIUS33XXX" in pay_info["bank_corresp_usd"]
    assert "COBADEFFXXX" in pay_info["bank_corresp_eur"]
    assert client.get("/api/finance/rib/pdf").content.startswith(b"%PDF")
    assert client.get("/static/icons/fecodas-stamp.png").status_code == 200
    assert client.get("/static/icons/fecodas-stamp-light.png").status_code == 200

    # 5. Governance Rights File (President/VP ONLY) + Members File Write (Pres/VP/SG ONLY) + Card/License Invalidation
    h_vp = login(client, "tmateta.feco@gmail.com", "TheoPrivatePassword2026!")
    assert client.get("/api/members/rights", headers=h_pres).status_code == 200
    assert client.get("/api/members/rights", headers=h_vp).status_code == 200
    assert client.get("/api/members/rights", headers=h_sg).status_code == 403
    assert client.get("/api/members/rights", headers=h_dt).status_code == 403
    wb_rights = load_workbook(io.BytesIO(client.get("/api/members/rights/export/excel", headers=h_vp).content))
    assert wb_rights.sheetnames == ["Fichier_Droits_FECODAS"]

    # Members File modification: ONLY President, VP, SG can edit; DT, League Pres, Treasurer = 403 (read-only)!
    dl_pid = client.get("/api/members/me", headers=h_dl).json()["id"]
    assert client.put(f"/api/members/{dl_pid}", headers=h_sg, json={"level": "National"}).status_code == 200
    assert client.put(f"/api/members/{dl_pid}", headers=h_vp, json={"level": "Élite"}).status_code == 200
    assert client.put(f"/api/members/{dl_pid}", headers=h_dt, json={"level": "Interdit"}).status_code == 403
    assert client.put(f"/api/members/{dl_pid}", headers=h_pl, json={"level": "Interdit"}).status_code == 403
    assert client.put(f"/api/members/{dl_pid}", headers=h_tr, json={"level": "Interdit"}).status_code == 403

    # SG, President, VP, and DT can ALL validate/invalidate service & member cards; non-validators (Treasurer) get 403!
    dt_uid = client.get("/api/members/me", headers=h_dt).json()["user_id"]
    assert client.post(f"/api/licenses/member/{dl_pid}/card-decision", headers=h_tr, json={"decision": "invalidate"}).status_code == 403
    assert client.post(f"/api/licenses/member/{dl_pid}/card-decision", headers=h_sg, json={"decision": "validate"}).status_code == 200
    assert client.post(f"/api/licenses/member/{dl_pid}/card-decision", headers=h_dt, json={"decision": "invalidate", "comment": "Test suspension"}).status_code == 200
    lic_lub = r_conf.json()["issued_license_number"]
    assert client.get(f"/api/licenses/verify/{urllib.parse.quote(lic_lub, safe='')}").json()["valid"] is False
    # Re-validate card by DT -> active again
    assert client.post(f"/api/licenses/member/{dl_pid}/card-decision", headers=h_dt, json={"decision": "validate"}).status_code == 200
    assert client.get(f"/api/licenses/verify/{urllib.parse.quote(lic_lub, safe='')}").json()["valid"] is True

    # President revokes DT's license validation right -> DT can no longer invalidate licenses (403)
    assert client.put(f"/api/members/users/{dt_uid}/rights", headers=h_pres, json={"can_validate_licenses": False}).status_code == 200
    assert client.post(f"/api/licenses/{app_id}/invalidate", headers=h_dt, json={"comment": "Tentative sans droit"}).status_code == 403
    # President re-grants license right -> DT can invalidate license
    assert client.put(f"/api/members/users/{dt_uid}/rights", headers=h_pres, json={"can_validate_licenses": True}).status_code == 200
    assert client.post(f"/api/licenses/{app_id}/invalidate", headers=h_dt, json={"comment": "Invalidation autorisée"}).status_code == 200


def test_strong_password_policy_forgot_password_and_inbox_actions(client):
    # 1. Weak passwords rejected (must have >=8 chars, lowercase, uppercase, digit, special char)
    for weak in ("Ab1!xyz", "alllowercase1!", "ALLUPPERCASE1!", "NoDigitsHere!", "NoSpecialChar1"):
        r = client.post("/api/auth/register", json={
            "email": f"weak_{abs(hash(weak))}@fecodas.cd",
            "password": weak,
            "first_name": "Test",
            "last_name": "Faible",
            "profile_category": "danseur",
        })
        assert r.status_code == 422, f"Weak password '{weak}' should have been rejected!"

    # Strong password accepted
    r_ok = client.post("/api/auth/register", json={
        "email": "strong.user@fecodas.cd",
        "phone": "+243819554433",
        "password": "StrongPass2026!",
        "first_name": "Esther",
        "last_name": "Kanku",
        "profile_category": "staff_technique",
        "requested_role": "juge",
    })
    assert r_ok.status_code == 201

    # 2. Forgot password -> reset link -> verify token -> set new strong password
    r_fp = client.post("/api/auth/forgot-password", json={"identifier": "strong.user@fecodas.cd"})
    assert r_fp.status_code == 200
    token = r_fp.json()["reset_token"]
    assert "#/reset-password/" in r_fp.json()["reset_link"]
    assert client.get(f"/api/auth/reset-password/{token}").json()["valid"] is True

    # Reject weak password on reset
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": "weakpassword"}).status_code == 422
    # Accept strong password on reset
    r_rst = client.post("/api/auth/reset-password", json={"token": token, "new_password": "NewStrongPass2026@"})
    assert r_rst.status_code == 200
    assert client.post("/api/auth/login", json={"identifier": "strong.user@fecodas.cd", "password": "StrongPass2026!"}).status_code == 401
    assert client.post("/api/auth/login", json={"identifier": "strong.user@fecodas.cd", "password": "NewStrongPass2026@"}).status_code == 200

    # 3. President inbox contains direct action_context for pending official account & member card refusal sends reason
    h_pres = login(client, "spdservs@gmail.com", "Fecodas2026!")
    outbox = client.get("/api/messaging/outbox?limit=40", headers=h_pres).json()
    acc_actions = [n for n in outbox if n.get("action_context") and n["action_context"]["type"] == "official_account"]
    assert len(acc_actions) >= 1

    # Refuse member card with explicit reason -> member notified with that reason
    esther_pid = r_ok.json()["profile"]["id"]
    r_ref = client.post(
        f"/api/licenses/member/{esther_pid}/card-decision",
        headers=h_pres,
        json={"decision": "refuse", "comment": "Photo d'identité floue, merci de renvoyer."},
    )
    assert r_ref.status_code == 200 and r_ref.json()["license_status"] == "rejected"
    outbox2 = client.get("/api/messaging/outbox?limit=10", headers=h_pres).json()
    assert any("Photo d'identité floue" in (n.get("body") or "") for n in outbox2)


def test_member_card_4_tier_hierarchy_and_visibility_lock(client):
    h_pres = login(client, "spdservs@gmail.com", "Fecodas2026!")
    h_vp = login(client, "tmateta.feco@gmail.com", "TheoPrivatePassword2026!")
    h_sg = login(client, "fistondimoke@gmail.com", "SgOwnPassword2026!")
    h_pl = login(client, "pres.lubumbashi@fecodas.cd", "LiguePassword2026!")

    # TIER 1: President / VP card can ONLY be validated/invalidated by Admin Système (`admin_systeme`)!
    pres_pid = client.get("/api/members/me", headers=h_pres).json()["id"]
    # SG, VP, and even President himself cannot validate/invalidate Presidency card -> 403!
    assert client.post(f"/api/licenses/member/{pres_pid}/card-decision", headers=h_sg, json={"decision": "validate"}).status_code == 403
    assert client.post(f"/api/licenses/member/{pres_pid}/card-decision", headers=h_vp, json={"decision": "validate"}).status_code == 403

    # Create an Admin Système account and verify it CAN validate President card!
    r_sa = client.post("/api/auth/register", json={
        "email": "sysadmin@fecodas.cd",
        "password": "SysAdmin2026!",
        "first_name": "Admin",
        "last_name": "Systeme",
        "profile_category": "direction",
        "requested_role": "observateur",
    })
    assert r_sa.status_code == 201
    sa_uid = r_sa.json()["user"]["id"]
    assert client.put(f"/api/members/users/{sa_uid}/role", headers=h_pres, json={"role": "admin_systeme", "access_mode": "read_write", "is_active": True}).status_code == 200
    h_sa = login(client, "sysadmin@fecodas.cd", "SysAdmin2026!")
    assert client.post(f"/api/licenses/member/{pres_pid}/card-decision", headers=h_sa, json={"decision": "validate"}).status_code == 200

    # TIER 2: SG Adjoint card -> validated ONLY by President or Vice-President (NOT by SG!)
    r_sga = client.post("/api/auth/register", json={
        "email": "sga@fecodas.cd",
        "password": "SgaPass2026!",
        "first_name": "Patrick",
        "last_name": "Sga",
        "profile_category": "direction",
        "requested_role": "secretaire_general_adjoint",
    })
    assert r_sga.status_code == 201
    sga_pid = r_sga.json()["profile"]["id"]
    h_sga = login(client, "sga@fecodas.cd", "SgaPass2026!")
    # Card NOT visible before hierarchy validates -> hatched card + oblique bar "EN COURS" + 403 on PDF!
    sga_card_before = client.get("/api/licenses/my-card", headers=h_sga).json()
    assert sga_card_before["card_visible"] is False
    assert sga_card_before["hatched_card"] is True
    assert sga_card_before["oblique_watermark"] is True
    assert sga_card_before["oblique_bar_text"] == "EN COURS"
    assert sga_card_before["card_code"] == "EN COURS"
    assert client.get("/api/licenses/my-card/pdf", headers=h_sga).status_code == 403
    # SG cannot validate SG Adjoint card -> 403!
    assert client.post(f"/api/licenses/member/{sga_pid}/card-decision", headers=h_sg, json={"decision": "validate"}).status_code == 403
    # Vice-President validates SG Adjoint card -> visible!
    assert client.post(f"/api/licenses/member/{sga_pid}/card-step2", headers=h_vp, json={"decision": "approve"}).status_code == 200
    assert client.get("/api/licenses/my-card", headers=h_sga).json()["card_visible"] is True

    # TIER 3: National Official (Staff Médical / Coach National / DTN / Président de Ligue):
    # Step 1: SG or SG Adjoint -> Step 2: President or Vice-President!
    r_med = client.post("/api/auth/register", json={
        "email": "medecin@fecodas.cd",
        "password": "MedPass2026!",
        "first_name": "Dr. Sarah",
        "last_name": "Mukendi",
        "profile_category": "staff_medical",
        "requested_role": "staff_medical",
    })
    assert r_med.status_code == 201
    med_pid = r_med.json()["profile"]["id"]
    h_med = login(client, "medecin@fecodas.cd", "MedPass2026!")
    # Before validation: card NOT visible!
    assert client.get("/api/licenses/my-card", headers=h_med).json()["card_visible"] is False
    assert client.get("/api/licenses/my-card/pdf", headers=h_med).status_code == 403
    # President cannot skip Step 1 in card-step2 before SG/SG Adjoint validates Step 1 -> 400!
    assert client.post(f"/api/licenses/member/{med_pid}/card-step2", headers=h_pres, json={"decision": "approve"}).status_code == 400
    # Step 1 by SG Adjoint -> pending_card_step2 (still NOT visible until Presidency validates!)
    h_sga_active = login(client, "sga@fecodas.cd", "SgaPass2026!")
    r_m1 = client.post(f"/api/licenses/member/{med_pid}/card-step1", headers=h_sga_active, json={"decision": "approve"})
    assert r_m1.status_code == 200 and r_m1.json()["card_validation_status"] == "pending_card_step2"
    assert client.get("/api/licenses/my-card", headers=h_med).json()["card_visible"] is False
    # Step 2 by President -> card visible & downloadable!
    r_m2 = client.post(f"/api/licenses/member/{med_pid}/card-step2", headers=h_pres, json={"decision": "approve"})
    assert r_m2.status_code == 200 and r_m2.json()["card_visible"] is True
    assert client.get("/api/licenses/my-card", headers=h_med).json()["card_visible"] is True
    assert client.get("/api/licenses/my-card/pdf", headers=h_med).content.startswith(b"%PDF")

    # TIER 4: League Member Card (Secrétaire de la Ligue de Lubumbashi):
    # Step 1: Président de la Ligue -> Step 2: SG National (notifies Presidency) -> Visa Présidence for visibility!
    r_sl = client.post("/api/auth/register", json={
        "email": "sec.lubumbashi@fecodas.cd",
        "password": "SecLig2026!",
        "first_name": "Blaise",
        "last_name": "Kasongo",
        "profile_category": "staff_technique",
        "requested_role": "secretaire_ligue",
        "league_name": "Ligue de Lubumbashi (Haut-Katanga)",
    })
    assert r_sl.status_code == 201
    sl_pid = r_sl.json()["profile"]["id"]
    h_sl = login(client, "sec.lubumbashi@fecodas.cd", "SecLig2026!")
    assert client.get("/api/licenses/my-card", headers=h_sl).json()["card_visible"] is False
    # SG cannot do Step 1 on a league member card -> 403 (must be Président de la Ligue!)
    assert client.post(f"/api/licenses/member/{sl_pid}/card-step1", headers=h_sg, json={"decision": "approve"}).status_code == 403
    # Step 1 by Président de la Ligue de Lubumbashi -> pending_card_step2
    r_l1 = client.post(f"/api/licenses/member/{sl_pid}/card-step1", headers=h_pl, json={"decision": "approve"})
    assert r_l1.status_code == 200 and r_l1.json()["card_validation_status"] == "pending_card_step2"
    # Step 2 by SG National -> pending_presidency + Presidency notified!
    r_l2 = client.post(f"/api/licenses/member/{sl_pid}/card-step2", headers=h_sg, json={"decision": "approve"})
    assert r_l2.status_code == 200 and r_l2.json()["card_validation_status"] == "pending_presidency"
    assert client.get("/api/licenses/my-card", headers=h_sl).json()["card_visible"] is False
    # Final visa by Vice-President -> card becomes visible!
    r_l3 = client.post(f"/api/licenses/member/{sl_pid}/card-step2", headers=h_vp, json={"decision": "approve"})
    assert r_l3.status_code == 200 and r_l3.json()["card_visible"] is True
    assert client.get("/api/licenses/my-card", headers=h_sl).json()["card_visible"] is True

    # Confirm BOTH Presidents received notifications for the new requests
    outbox_all = client.get("/api/messaging/outbox?limit=40", headers=h_pres).json()
    assert any("Blaise Kasongo" in (n.get("subject") or "") and n.get("recipient_address") == "spdservs@gmail.com" for n in outbox_all)
    assert any("Blaise Kasongo" in (n.get("subject") or "") and n.get("recipient_address") == "tmateta.feco@gmail.com" for n in outbox_all)


def test_admin_only_promote_ban_and_delete(client):
    h_vp = login(client, "tmateta.feco@gmail.com", "TheoPrivatePassword2026!")  # ONLY initial Admin
    h_pres = login(client, "spdservs@gmail.com", "Fecodas2026!")  # President (not Admin yet)

    # Register a disposable test user
    r_tmp = client.post("/api/auth/register", json={
        "email": "temp.member@fecodas.cd",
        "password": "TempUser2026!",
        "first_name": "Temp",
        "last_name": "Member",
        "profile_category": "danseur",
    })
    assert r_tmp.status_code == 201
    tmp_uid = r_tmp.json()["user"]["id"]

    # Non-admin CANNOT promote, ban, or delete -> 403!
    assert client.post(f"/api/members/users/{tmp_uid}/admin", headers=h_pres, json={"is_admin": True}).status_code == 403
    assert client.post(f"/api/members/users/{tmp_uid}/ban", headers=h_pres, json={"banned": True, "reason": "test"}).status_code == 403
    assert client.delete(f"/api/members/users/{tmp_uid}", headers=h_pres).status_code == 403

    # Admin (Toussaint MATETA) promotes & revokes Admin
    assert client.post(f"/api/members/users/{tmp_uid}/admin", headers=h_vp, json={"is_admin": True}).json()["is_admin"] is True
    h_tmp_adm = login(client, "temp.member@fecodas.cd", "TempUser2026!")
    assert client.get("/api/finance/dashboard", headers=h_tmp_adm).status_code == 200
    assert client.post(f"/api/members/users/{tmp_uid}/admin", headers=h_vp, json={"is_admin": False}).json()["is_admin"] is False
    assert client.get("/api/finance/dashboard", headers=h_tmp_adm).status_code == 403

    # Admin bans & unbans user (banned user blocked immediately on login & token!)
    assert client.post(f"/api/members/users/{tmp_uid}/ban", headers=h_vp, json={"banned": True, "reason": "Non-respect du règlement"}).status_code == 200
    assert client.get("/api/auth/me", headers=h_tmp_adm).status_code == 401
    assert client.post("/api/auth/login", json={"identifier": "temp.member@fecodas.cd", "password": "TempUser2026!"}).status_code == 403
    assert client.post(f"/api/members/users/{tmp_uid}/ban", headers=h_vp, json={"banned": False}).status_code == 200
    assert client.post("/api/auth/login", json={"identifier": "temp.member@fecodas.cd", "password": "TempUser2026!"}).status_code == 200

    # Admin permanently deletes user
    assert client.delete(f"/api/members/users/{tmp_uid}", headers=h_vp).status_code == 200
    assert client.post("/api/auth/login", json={"identifier": "temp.member@fecodas.cd", "password": "TempUser2026!"}).status_code == 401


def test_competition_registration_validation_by_hierarchy_only(client):
    h_pres = login(client, "spdservs@gmail.com", "Fecodas2026!")
    h_vp = login(client, "tmateta.feco@gmail.com", "TheoPrivatePassword2026!")
    h_sg = login(client, "fistondimoke@gmail.com", "SgOwnPassword2026!")
    h_dt = login(client, "khevinnemakengo52@gmail.com", "DtOwnPassword2026!")
    h_tr = login(client, "tresorier.real@fecodas.cd", "TresOwnPassword2026!")
    h_d1 = login(client, "+243819112233", "Dancer1Password!")
    h_d2 = login(client, "grace@danse.cd", "Dancer2Password!")

    events = client.get("/api/events", headers=h_d1).json()
    assert len(events) >= 1
    ev_id = events[0]["id"]

    # Athlete 1 registers -> starts in "en_attente" (NOT auto-approved!)
    r_reg1 = client.post(f"/api/events/{ev_id}/register", headers=h_d1, json={
        "discipline_name": "Break / Breaking",
        "category_division": "Senior Solo",
    })
    assert r_reg1.status_code == 200
    reg1_id = r_reg1.json()["id"]
    assert r_reg1.json()["status"] == "en_attente"

    # Non-hierarchy users (Dancer, Treasurer) CANNOT validate competition registrations -> 403!
    assert client.put(f"/api/events/registrations/{reg1_id}/status", headers=h_d1, json={"status": "inscrit"}).status_code == 403
    assert client.put(f"/api/events/registrations/{reg1_id}/status", headers=h_tr, json={"status": "inscrit"}).status_code == 403

    # DTN sees the competition registration in their inbox with direct action_context and approves it!
    outbox_dt = client.get("/api/messaging/outbox?limit=30", headers=h_dt).json()
    ev_actions = [n for n in outbox_dt if n.get("action_context") and n["action_context"]["type"] == "event_reg" and n["action_context"]["target_id"] == reg1_id]
    assert len(ev_actions) >= 1

    r_ok_dt = client.put(f"/api/events/registrations/{reg1_id}/status", headers=h_dt, json={"status": "inscrit", "notes": "Validé par le DTN"})
    assert r_ok_dt.status_code == 200 and r_ok_dt.json()["status"] == "inscrit"

    # Athlete 2 registers -> SG or President or VP can validate / refuse!
    r_reg2 = client.post(f"/api/events/{ev_id}/register", headers=h_d2, json={"discipline_name": "Salsa"})
    assert r_reg2.status_code == 200 and r_reg2.json()["status"] == "en_attente"
    reg2_id = r_reg2.json()["id"]
    r_ref_sg = client.put(f"/api/events/registrations/{reg2_id}/status", headers=h_sg, json={"status": "refuse", "notes": "Licence saison non active"})
    assert r_ref_sg.status_code == 200 and r_ref_sg.json()["status"] == "refuse"
    r_ok_vp = client.put(f"/api/events/registrations/{reg2_id}/status", headers=h_vp, json={"status": "inscrit", "notes": "Revalidé par Vice-Président"})
    assert r_ok_vp.status_code == 200 and r_ok_vp.json()["status"] == "inscrit"
    r_ok_pres = client.put(f"/api/events/registrations/{reg2_id}/status", headers=h_pres, json={"status": "qualifie"})
    assert r_ok_pres.status_code == 200 and r_ok_pres.json()["status"] == "qualifie"


def test_strict_dissociation_service_card_vs_athlete_license(client):
    h_pres = login(client, "spdservs@gmail.com", "Fecodas2026!")
    h_vp = login(client, "tmateta.feco@gmail.com", "TheoPrivatePassword2026!")
    h_sg = login(client, "fistondimoke@gmail.com", "SgOwnPassword2026!")
    h_dt = login(client, "khevinnemakengo52@gmail.com", "DtOwnPassword2026!")
    h_d1 = login(client, "+243819112233", "Dancer1Password!")

    # 1. Administration, Staff, Présidence, Vice-Présidence -> EXCLUSIVELY Carte de Service (NEVER Athlete License!)
    for hdrs in (h_pres, h_vp, h_sg, h_dt):
        card = client.get("/api/licenses/my-card", headers=hdrs).json()
        assert card["document_kind"] == "service_card"
        assert card["document_title"] == "CARTE DE SERVICE OFFICIELLE"
        assert card["license_number"] is None
        # Cannot submit an athlete license request -> 400!
        r_apply = client.post("/api/licenses/apply", headers=hdrs, json={
            "season_year": 2026,
            "request_national_license": True,
            "request_international_license": False,
            "response_channel": "email",
        })
        assert r_apply.status_code == 400

    # PDF download for President/VP is Carte_Service_FECODAS_*.pdf
    r_svc_pdf = client.get("/api/licenses/my-card/pdf", headers=h_vp)
    assert r_svc_pdf.status_code == 200 and r_svc_pdf.content.startswith(b"%PDF")
    assert "Carte_Service_FECODAS_" in r_svc_pdf.headers.get("content-disposition", "")

    # 2. Athlètes / Danseurs -> EXCLUSIVELY Licence Fédérale Athlète (NEVER Carte de Service!)
    d1_card = client.get("/api/licenses/my-card", headers=h_d1).json()
    assert d1_card["document_kind"] == "athlete_license"
    assert d1_card["document_title"] == "LICENCE FÉDÉRALE ATHLÈTE"
    assert d1_card["official_matricule"] is None
    assert d1_card["license_number"] is not None

    r_lic_pdf = client.get("/api/licenses/my-card/pdf", headers=h_d1)
    assert r_lic_pdf.status_code == 200 and r_lic_pdf.content.startswith(b"%PDF")
    assert "Licence_FECODAS_" in r_lic_pdf.headers.get("content-disposition", "")

    # 3. Public QR verification also strictly distinguishes both document kinds!
    vp_card = client.get("/api/licenses/my-card", headers=h_vp).json()
    v_svc = client.get(f"/api/licenses/verify/{urllib.parse.quote(vp_card['card_code'], safe='')}").json()
    assert v_svc["valid"] is True and v_svc["document_kind"] == "service_card"

    v_lic = client.get(f"/api/licenses/verify/{urllib.parse.quote(d1_card['license_number'], safe='')}").json()
    assert v_lic["valid"] is True and v_lic["document_kind"] == "athlete_license"


def test_all_designated_validators_alerted_on_license_and_service_card_requests(client):
    h_vp = login(client, "tmateta.feco@gmail.com", "TheoPrivatePassword2026!")

    # Create a custom delegated validator and grant them BOTH license & service card validation rights!
    r_val = client.post("/api/auth/register", json={
        "email": "delegated.validator@fecodas.cd",
        "phone": "+243899001122",
        "password": "DelegatedVal2026!",
        "first_name": "Junior",
        "last_name": "Mbala",
        "profile_category": "staff_technique",
        "requested_role": "coach_national",
    })
    assert r_val.status_code == 201
    val_uid = r_val.json()["user"]["id"]
    assert client.post(f"/api/members/users/{val_uid}/approve-account", headers=h_vp, json={"approved": True}).status_code == 200
    assert client.put(f"/api/members/users/{val_uid}/rights", headers=h_vp, json={
        "can_validate_licenses": True,
        "can_validate_member_cards": True,
    }).status_code == 200
    h_val = login(client, "delegated.validator@fecodas.cd", "DelegatedVal2026!")

    # 1. A new Athlete submits a License request -> delegated validator + hierarchy MUST be alerted!
    r_ath = client.post("/api/auth/register", json={
        "email": "alert.dancer@fecodas.cd",
        "password": "AlertDancer2026!",
        "first_name": "Chancelvie",
        "last_name": "Mbuyi",
        "profile_category": "danseur",
    })
    assert r_ath.status_code == 201
    h_ath = login(client, "alert.dancer@fecodas.cd", "AlertDancer2026!")
    r_lic = client.post("/api/licenses/apply", headers=h_ath, json={
        "season_year": 2026,
        "request_national_license": True,
        "request_international_license": False,
        "response_channel": "email",
    })
    assert r_lic.status_code == 200

    outbox_after_lic = client.get("/api/messaging/outbox?limit=40", headers=h_val).json()
    assert any(
        n.get("recipient_address") == "delegated.validator@fecodas.cd"
        and "Chancelvie Mbuyi" in (n.get("subject") or "")
        for n in outbox_after_lic
    )
    assert any(
        n.get("recipient_address") == "+243899001122"
        and "Chancelvie Mbuyi" in (n.get("subject") or "")
        for n in outbox_after_lic
    )

    # 2. A new Staff member registers for a Carte de Service -> delegated validator + hierarchy MUST be alerted!
    r_svc = client.post("/api/auth/register", json={
        "email": "alert.staff@fecodas.cd",
        "password": "AlertStaff2026!",
        "first_name": "Benoit",
        "last_name": "Tshisekedi",
        "profile_category": "staff_medical",
        "requested_role": "staff_medical",
    })
    assert r_svc.status_code == 201

    outbox_after_svc = client.get("/api/messaging/outbox?limit=40", headers=h_val).json()
    assert any(
        n.get("recipient_address") == "delegated.validator@fecodas.cd"
        and "Benoit Tshisekedi" in (n.get("subject") or "")
        for n in outbox_after_svc
    )
    assert any(
        n.get("recipient_address") == "+243899001122"
        and "Benoit Tshisekedi" in (n.get("subject") or "")
        for n in outbox_after_svc
    )
    # Dashboard stats for validator exposes pending_service_cards > 0!
    stats_val = client.get("/api/admin/dashboard-stats", headers=h_val).json()
    assert stats_val["members"]["pending_service_cards"] >= 1


def test_registered_athlete_auto_appears_in_queue_and_step1_by_pres_vp_sg_dt(client):
    h_pres = login(client, "spdservs@gmail.com", "Fecodas2026!")
    h_vp = login(client, "tmateta.feco@gmail.com", "TheoPrivatePassword2026!")
    h_sg = login(client, "fistondimoke@gmail.com", "SgOwnPassword2026!")
    h_dt = login(client, "khevinnemakengo52@gmail.com", "DtOwnPassword2026!")

    # Athlete registers WITHOUT clicking any extra apply button (just like MAZA Jean!)
    r_maza = client.post("/api/auth/register", json={
        "email": "maza.jean@fecodas.cd",
        "password": "MazaJean2026!",
        "first_name": "Jean",
        "last_name": "MAZA",
        "profile_category": "danseur",
        "league_name": "Ligue de Kinshasa",
    })
    assert r_maza.status_code == 201
    maza_pid = r_maza.json()["profile"]["id"]

    # Théo MATETA (VP & Admin) IMMEDIATELY sees MAZA Jean in GET /api/licenses in pending_step1!
    vp_queue = client.get("/api/licenses", headers=h_vp).json()
    maza_app = next((a for a in vp_queue if a["profile_id"] == maza_pid), None)
    assert maza_app is not None
    assert maza_app["status"] == "pending_step1"

    # SG can perform Step 1 validation (Accepter -> pending_step2)!
    r_sg_s1 = client.post(f"/api/licenses/{maza_app['id']}/validate-step1", headers=h_sg, json={"decision": "approve", "comment": "Accepté 1ère validation par SG"})
    assert r_sg_s1.status_code == 200 and r_sg_s1.json()["status"] == "pending_step2"

    # Another athlete registers -> VP refuses in Step 1 WITH explicit reason -> status=rejected & rejection_reason recorded!
    r_ath2 = client.post("/api/auth/register", json={
        "email": "refuse.test@fecodas.cd",
        "password": "RefuseTest2026!",
        "first_name": "Paul",
        "last_name": "Kumba",
        "profile_category": "danseur",
        "league_name": "Ligue de Kinshasa",
    })
    assert r_ath2.status_code == 201
    ath2_pid = r_ath2.json()["profile"]["id"]
    ath2_app = next(a for a in client.get("/api/licenses", headers=h_vp).json() if a["profile_id"] == ath2_pid)
    r_rej = client.post(f"/api/licenses/{ath2_app['id']}/validate-step1", headers=h_vp, json={
        "decision": "reject",
        "comment": "Photo d'identité manquante sur le dossier.",
    })
    assert r_rej.status_code == 200
    assert r_rej.json()["status"] == "rejected"
    assert "Photo d'identité manquante" in (r_rej.json()["rejection_reason"] or "")

    # Verify President & DT also have can_validate_step1 == True in /api/auth/me!
    for hdrs in (h_pres, h_vp, h_sg, h_dt):
        perms = client.get("/api/auth/me", headers=hdrs).json()["permissions"]
        assert perms["can_validate_step1"] is True
        assert perms["can_validate_member_cards"] is True
