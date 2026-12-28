# Déploiement Gratuit sur Render.com (URL HTTPS permanente 24h/24)

Ce guide vous permet de mettre l'application **FECODAS** en ligne gratuitement sur **Render.com** en moins de 5 minutes, avec une adresse HTTPS fixe (ex. `https://fecodas-app.onrender.com`) accessible sur tous les téléphones et ordinateurs.

---

## Étape 1 — Mettre le dossier sur GitHub (2 minutes)

1. Créez un compte gratuit (ou connectez-vous) sur **https://github.com** (vous pouvez utiliser `contact.fecodas@gmail.com`).
2. Cliquez sur **New repository** (`+` en haut à droite) :
   - Nom du dépôt : `app-feco`
   - Visibilité : **Private** (recommandé) ou Public
   - Cliquez sur **Create repository**.
3. Sur la page du dépôt vide, cliquez sur le lien **« uploading an existing file »** (ou utilisez **GitHub Desktop**).
4. Glissez-déposez les fichiers et dossiers du projet `c:\Users\ttmat\Documents\FECODAS\app-feco` **SAUF** les dossiers `.venv`, `data`, `__pycache__` et `.pytest_cache` :
   - Dossiers à envoyer : `backend/`, `frontend/`, `tests/`
   - Fichiers à envoyer : `requirements.txt`, `render.yaml`, `Procfile`, `runtime.txt`, `.env.example`, `.gitignore`, `README.md`
5. Cliquez sur **Commit changes**.

---

## Étape 2 — Déployer automatiquement sur Render (2 minutes)

1. Allez sur **https://render.com** et connectez-vous avec **GitHub** (ou Google `contact.fecodas@gmail.com`).
2. Cliquez sur **New +** → **Blueprint** (ou **Web Service**).
   - **Avec Blueprint (le plus rapide)** : sélectionnez votre dépôt `app-feco`, Render détecte automatiquement le fichier `render.yaml` → cliquez sur **Apply**.
   - **Ou avec Web Service** :
     - Build Command : `pip install -r requirements.txt`
     - Start Command : `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
     - Plan : **Free**
3. Attendez ~2 minutes la fin du déploiement. Render vous affiche votre lien définitif :
   **`https://fecodas-app.onrender.com`** (ou un nom similaire).

---

## Étape 3 — Partager le lien aux testeurs & officiels

- **Portail principal** : `https://<votre-app>.onrender.com`
- **Calendrier public** : `https://<votre-app>.onrender.com/#/public-calendar`
- **Compte test pré-créé** : `test@fecodas.cd` (ou `+243810002026`) / mot de passe `Test2026!`
- **Comptes officiels démo** : `president@fecodas.cd`, `dt@fecodas.cd`, `sg@fecodas.cd`, `tresorier@fecodas.cd` / mot de passe `Fecodas2026!`

---

## Étape 4 (Optionnel) — Passer en vraie base permanente & nom de domaine

- **Base de données persistante (recommandé avant la mise en production réelle)** :
  Sur le plan gratuit Render, le disque SQLite se réinitialise lors d'un redéploiement. Pour conserver définitivement toutes les licences :
  1. Sur Render, créez une base **PostgreSQL** gratuite (ou **Neon / Supabase** gratuit).
  2. Copiez son `DATABASE_URL` dans **Environment Variables** de votre service Render (`fecodas-app`). L'application bascule automatiquement sur PostgreSQL !
- **Connecter votre propre nom de domaine** (ex. `app.fecodas.org` ou `fecodas.ovh`) :
  Dans Render → votre service → **Settings → Custom Domains** → ajoutez votre domaine (HTTPS Let's Encrypt gratuit automatique).
- **Activer les vrais emails Gmail (`contact.fecodas@gmail.com`)** :
  Ajoutez dans **Environment Variables** sur Render :
  - `SMTP_HOST` = `smtp.gmail.com`
  - `SMTP_PORT` = `587`
  - `SMTP_USERNAME` = `contact.fecodas@gmail.com`
  - `SMTP_PASSWORD` = *(Mot de passe d'application Google à 16 caractères)*
  - `SMTP_FROM_EMAIL` = `contact.fecodas@gmail.com`
