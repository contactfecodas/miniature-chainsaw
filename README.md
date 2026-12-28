# FECODAS — Portail Fédéral de Gestion, Licences & Événements WDSF (PWA)

Application Web & Mobile Progressive (PWA) complète pour la **Fédération Congolaise de Danses Sportives (FECODAS)**, affiliée à la **World DanceSport Federation (WDSF)**.

## Fonctionnalités clés

1. **Authentification multi-mode & RBAC strict (+ Lecture seule)**
   - Connexion par **Email**, par **Numéro de téléphone** (mot de passe ou code OTP WhatsApp/SMS), ou **Google Sign-In**.
   - À l'inscription, **au moins l'email OU le numéro de téléphone est obligatoire**.
   - **Contrôle d'accès par rôle (RBAC)** + mode granulaire **`Lecture & Écriture`** vs **`Lecture seule`** (`read_only`).
2. **Base de données relationnelle 3 catégories & Dossier complet**
   - *Danseurs / Athlètes* (multi-choix disciplines : Breaking, Standard, Latine, Hip-Hop, Disco, Salsa, Zumba, Freestyle, Afro-Urban).
   - *Staff Technique & Officiels* (Directeur Technique, Entraîneurs, Juges, Arbitres, Médecins, Préparateurs physiques).
   - *Direction / Membres* (Président, Vice-Présidents, Secrétaire Général, Trésorier, Commissions, Représentants permanents).
   - Photo d'identité avec **recadrage carré + compression automatique** côté client, **chiffrement au repos (Fernet AES)** des numéros et scans de Passeport / Carte d'électeur.
3. **Workflow de double validation en cascade & Licence PDF + QR Code**
   - Soumission → **1. Directeur Technique** (Email + WhatsApp) → *(Contrôle SG configurable)* → **2. Président** (Email avec **lien direct sécurisé**).
   - Génération automatique et séquentielle du numéro unique (`FEC-2026-0001`), de la **carte de licence PDF avec QR Code**, et **page publique de vérification** (`#/verify/FEC-2026-0006`).
4. **Compétitions, Présélections & Calendrier WDSF**
   - Inscription en ligne aux compétitions avec date, gestion des statuts (`Inscrit`, `Présélectionné`, `Qualifié`, `Forfait`).
   - Synchronisation flux **iCal WDSF** (URL ou fichier `.ics`), export **PDF institutionnel**, export **iCal**, et **lien calendrier public** (`#/public-calendar`).
5. **Paiements RDC & Tableau de bord Trésorerie**
   - **M-Pesa, Airtel Money, Orange Money**, **Carte Bancaire**, **Virement bancaire avec upload de preuve** validé par le Trésorier.
   - Reçus PDF automatiques, suivi dépenses, balance temps réel, exports **CSV / Excel (`.xlsx`) / PDF**.
6. **Messagerie Groupée Email & WhatsApp + Administration & Audit**
   - Envois ciblés par audience, discipline, club ou événement avec boîte d'envoi consultable et liens directs `wa.me`.
   - Configuration des emails officiels (**Président**, **Directeur Technique**, **SG**), journal d'audit horodaté, sauvegardes BDD.

## Démarrage rapide (Windows)

```powershell
.\start_fecodas.ps1
```
Puis ouvrez **http://127.0.0.1:8000** dans votre navigateur (et installez-la en PWA sur mobile/desktop).

## Comptes de démonstration préchargés (Mot de passe : `Fecodas2026!`)

| Rôle | Identifiant | Droits |
|---|---|---|
| Président (Admin) | `president@fecodas.cd` | Accès global, Validation Finale, RBAC, Paramètres |
| Directeur Technique | `dt@fecodas.cd` | Validation Étape 1 Licences, Compétitions |
| Secrétaire Général | `sg@fecodas.cd` | Administratif, Événements, Messagerie |
| Trésorier Général | `tresorier@fecodas.cd` | Paiements, Dépenses, Exports comptables |
| Entraîneur Club | `entraineur@fecodas.cd` | Danseurs Breaking de son club uniquement |
| Observateur (Lecture seule) | `observateur@fecodas.cd` | Consultation uniquement (`read_only`) |
| Danseur (Licencié) | `danseur@fecodas.cd` | Profil, Licence `FEC-2026-0006`, Compétitions |
| Danseur (Tél uniquement) | `+243997773300` | Connexion téléphone sans email, WhatsApp |

## Configuration Production (`.env`)

Copiez `.env.example` vers `.env` et renseignez vos clés :
- `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD` pour les emails réels
- `WHATSAPP_API_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` pour l'API WhatsApp Cloud
- `GOOGLE_CLIENT_ID` pour Google OAuth 2.0
- `DATABASE_URL` (`postgresql://...`) pour basculer de SQLite vers PostgreSQL
