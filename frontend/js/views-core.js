// Core Views: Authentication (Email / Phone OTP / Google), Dashboard, Profile Registration, Licenses & Direct Validation

window.ViewsCore = {
  // Password policy helper: >= 8 chars, 1 lowercase, 1 uppercase, 1 digit, 1 special char
  validatePasswordPolicy(pw) {
    if (!pw || pw.length < 8) return 'Le mot de passe doit contenir au moins 8 caractères.';
    if (!/[a-z]/.test(pw)) return 'Le mot de passe doit contenir au moins une lettre minuscule (a-z).';
    if (!/[A-Z]/.test(pw)) return 'Le mot de passe doit contenir au moins une lettre majuscule (A-Z).';
    if (!/[0-9]/.test(pw)) return 'Le mot de passe doit contenir au moins un chiffre (0-9).';
    if (!/[^A-Za-z0-9]/.test(pw)) return 'Le mot de passe doit contenir au moins un caractère spécial (ex: ! @ # $ % & *).';
    return null;
  },

  passwordPolicyHintHtml() {
    return `<div style="font-size:0.74rem;color:var(--muted);margin-top:4px;">🔒 Règle : min. <b>8 caractères</b>, <b>1 minuscule</b>, <b>1 majuscule</b>, <b>1 chiffre</b> et <b>1 caractère spécial</b> (ex: <code>!@#$%&amp;*</code>).</div>`;
  },

  // ---------------------------------------------------------------------------
  // 1. AUTHENTICATION VIEW (Email/Phone + Password, Phone OTP, Google, Register)
  // ---------------------------------------------------------------------------
  renderAuth(root) {
    root.innerHTML = `
      <div class="auth-wrapper">
        <div class="auth-card">
          <div class="auth-header">
            <img src="/static/icons/fecodas-logo.svg" alt="FECODAS" />
            <div style="font-size:0.74rem;font-weight:800;color:var(--navy);letter-spacing:0.6px;margin-top:6px;">RÉPUBLIQUE DÉMOCRATIQUE DU CONGO</div>
            <div style="font-size:0.7rem;font-weight:700;color:var(--royal);letter-spacing:0.4px;margin-bottom:4px;">MINISTÈRE DES SPORTS ET LOISIRS</div>
            <h1>FECODAS — Portail Fédéral</h1>
            <p>${esc(t('app_subtitle'))}</p>
          </div>

          <div class="tabs" id="auth-tabs">
            <button class="tab-btn active" data-tab="login">Connexion</button>
            <button class="tab-btn" data-tab="setup_pw">Créer MDP</button>
            <button class="tab-btn" data-tab="phone_otp">Code Tél</button>
            <button class="tab-btn" data-tab="register">Inscription</button>
          </div>

          <div id="auth-panel-login">
            <form id="login-form">
              <div class="form-group">
                <label class="form-label">Email ou Numéro de téléphone</label>
                <input class="form-control" name="identifier" required placeholder="ex: danseur@fecodas.cd ou +243815551100" />
              </div>
              <div class="form-group">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                  <label class="form-label" style="margin-bottom:0;">Mot de passe</label>
                  <button type="button" id="btn-forgot-password" style="background:none;border:none;color:var(--royal);font-size:0.78rem;font-weight:700;cursor:pointer;padding:2px 0;">Mot de passe oublié ?</button>
                </div>
                <input class="form-control" type="password" name="password" required placeholder="••••••••" style="margin-top:6px;" />
              </div>
              <button class="btn btn-primary btn-block" type="submit">Se connecter</button>
            </form>

            <div style="text-align:center;margin:14px 0;color:var(--muted);font-size:0.8rem;">— ou accès direct via Google —</div>

            <div id="google-official-slot" style="display:flex;justify-content:center;margin-bottom:8px;"></div>
            <button class="btn btn-outline btn-block" id="btn-google-login" type="button" style="border-color:#CBD5E1;background:#FFF;">
              <svg width="18" height="18" viewBox="0 0 48 48"><path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/><path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/><path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/><path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/></svg>
              <span>Continuer avec Google</span>
            </button>
            <div id="google-status-hint" style="text-align:center;font-size:0.74rem;color:var(--muted);margin-top:6px;"></div>
          </div>

          <div id="auth-panel-setup_pw" class="hidden">
            <div class="alert">
              <b>Première connexion (Président Guissy MUANGA, Vice-Président Théo MATETA, SG, DT…) :</b><br/>
              Entrez votre email ou votre numéro pour recevoir un code et <b>créer votre propre mot de passe personnel</b>.
            </div>
            <div class="form-group">
              <label class="form-label">Votre Email ou Téléphone officiel *</label>
              <input class="form-control" id="pwsetup-id" placeholder="ex: spdservs@gmail.com, 07 53 28 42 03, tmateta.feco@gmail.com, 0628094966" />
            </div>
            <button class="btn btn-royal btn-block" id="btn-pwsetup-req" type="button">Recevoir mon code d'activation</button>
            <div id="pwsetup-step2" class="hidden" style="margin-top:14px;">
              <div id="pwsetup-hint" class="alert alert-success hidden"></div>
              <div class="form-group">
                <label class="form-label">Code d'activation à 6 chiffres *</label>
                <input class="form-control" id="pwsetup-code" placeholder="123456" />
              </div>
              <div class="form-group">
                <label class="form-label">Choisissez votre mot de passe personnel *</label>
                <input class="form-control" type="password" id="pwsetup-new1" minlength="8" placeholder="••••••••" />
                ${this.passwordPolicyHintHtml()}
              </div>
              <div class="form-group">
                <label class="form-label">Confirmez votre mot de passe *</label>
                <input class="form-control" type="password" id="pwsetup-new2" minlength="8" placeholder="••••••••" />
              </div>
              <button class="btn btn-primary btn-block" id="btn-pwsetup-confirm" type="button">Enregistrer mon mot de passe &amp; Entrer</button>
            </div>
          </div>

          <div id="auth-panel-phone_otp" class="hidden">
            <div class="alert">Connectez-vous uniquement avec votre numéro de téléphone (envoi du code via WhatsApp / SMS).</div>
            <div class="form-group">
              <label class="form-label">Numéro de téléphone (RDC ou international)</label>
              <input class="form-control" id="otp-phone" placeholder="+243997773300" />
            </div>
            <button class="btn btn-royal btn-block" id="btn-send-otp" type="button">Recevoir un code WhatsApp / SMS</button>
            <div id="otp-step2" class="hidden" style="margin-top:14px;">
              <div id="otp-demo-hint" class="alert alert-success hidden"></div>
              <div class="form-group">
                <label class="form-label">Code à 6 chiffres</label>
                <input class="form-control" id="otp-code" placeholder="123456" />
              </div>
              <button class="btn btn-primary btn-block" id="btn-verify-otp" type="button">Valider le code</button>
            </div>
          </div>

          <div id="auth-panel-register" class="hidden">
            <div class="alert alert-warn">Au moins un <b>email</b> OU un <b>numéro de téléphone</b> est obligatoire.</div>
            <form id="register-form">
              <div class="grid-2">
                <div class="form-group">
                  <label class="form-label">Prénom(s) *</label>
                  <input class="form-control" name="first_name" required />
                </div>
                <div class="form-group">
                  <label class="form-label">Nom *</label>
                  <input class="form-control" name="last_name" required />
                </div>
              </div>
              <div class="form-group">
                <label class="form-label">Catégorie principale *</label>
                <select class="form-control" name="profile_category" id="reg-cat-sel">
                  <option value="danseur">Danseur / Athlète / Artiste</option>
                  <option value="staff_technique">Staff Technique (DT, DT Adjoint, Coach National, Coach Adjoint, Juge, Interprète...)</option>
                  <option value="staff_medical">Staff Médical (Médecin, Kiné, Infirmier, Préparateur physique...)</option>
                  <option value="direction">Direction (SG, SG Adjoint, Trésorier, Commission...)</option>
                </select>
              </div>
              <div class="form-group" id="reg-dancer-func-box">
                <label class="form-label">Fonction *</label>
                <select class="form-control" name="sub_category">
                  <option value="Danseur / Athlète">Danseur / Athlète</option>
                  <option value="Artiste">Artiste</option>
                  <option value="Artiste Danseur">Artiste Danseur</option>
                </select>
              </div>
              <div class="form-group hidden" id="reg-role-box">
                <label class="form-label">Fonction officielle demandée (validée par Président / Vice-Président / SG) *</label>
                <select class="form-control" name="requested_role" id="reg-role-sel">
                  <option value="president_ligue">Président de la Ligue</option>
                  <option value="secretaire_ligue">Secrétaire de la Ligue</option>
                  <option value="dt_ligue">Directeur Technique de la Ligue</option>
                  <option value="directeur_technique">Directeur Technique National (DT)</option>
                  <option value="directeur_technique_adjoint">Directeur Technique Adjoint</option>
                  <option value="coach_national">Coach National</option>
                  <option value="coach_adjoint">Coach Adjoint</option>
                  <option value="entraineur">Entraîneur / Coach de Club</option>
                  <option value="secretaire_general">Secrétaire Général (SG)</option>
                  <option value="secretaire_general_adjoint">Secrétaire Général Adjoint / Secrétaire National</option>
                  <option value="tresorier">Trésorier</option>
                  <option value="juge">Juge / Arbitre</option>
                  <option value="interprete">Interprète</option>
                  <option value="staff_medical">Staff Médical</option>
                  <option value="staff_technique">Staff Technique</option>
                </select>
              </div>
              <div class="form-group" id="reg-league-box">
                <label class="form-label">Ligue d'appartenance (pour Danseurs, Coachs &amp; Membres de Ligue)</label>
                <input class="form-control" name="league_name" list="reg-leagues-list" placeholder="Ex: Ligue de Kinshasa, Ligue de Lubumbashi..." />
                <datalist id="reg-leagues-list">
                  <option value="Ligue de Kinshasa"></option>
                  <option value="Ligue de Lubumbashi (Haut-Katanga)"></option>
                  <option value="Ligue de Goma (Nord-Kivu)"></option>
                  <option value="Ligue de Bukavu (Sud-Kivu)"></option>
                  <option value="Ligue de Kisangani (Tshopo)"></option>
                  <option value="Ligue de Matadi (Kongo-Central)"></option>
                  <option value="Ligue de Mbuji-Mayi (Kasaï-Oriental)"></option>
                  <option value="Ligue de Kananga (Kasaï-Central)"></option>
                  <option value="Ligue de Kolwezi (Lualaba)"></option>
                  <option value="Ligue de Mbandaka (Équateur)"></option>
                </datalist>
              </div>
              <div class="grid-2">
                <div class="form-group">
                  <label class="form-label">Email (optionnel si Tél)</label>
                  <input class="form-control" type="email" name="email" placeholder="nom@exemple.com" />
                </div>
                <div class="form-group">
                  <label class="form-label">Téléphone / WhatsApp (optionnel si Email)</label>
                  <input class="form-control" name="phone" placeholder="+243..." />
                </div>
              </div>
              <div class="form-group">
                <label class="form-label">Mot de passe sécurisé *</label>
                <input class="form-control" type="password" name="password" minlength="8" required placeholder="Ex: Fecodas2026!" />
                ${this.passwordPolicyHintHtml()}
              </div>
              <button class="btn btn-gold btn-block" type="submit">Créer mon compte FECODAS</button>
            </form>
            <div style="text-align:center;margin:10px 0;color:var(--muted);font-size:0.78rem;">— ou inscription en 1 clic —</div>
            <button class="btn btn-outline btn-block" id="btn-google-register" type="button">
              <span style="font-weight:900;color:#EA4335;">G</span> S'inscrire avec Google
            </button>
          </div>

          <div style="margin-top:16px;border-top:1px solid var(--border);padding-top:12px;font-size:0.78rem;color:var(--muted);text-align:center;">
            Nouveau membre (Danseur, DT, SG, Coach, Juge, Staff Médical, Trésorier…) ?<br/>
            Utilisez l'onglet <b>Inscription</b> pour créer votre compte avec votre propre mot de passe.
          </div>

          <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-top:12px;font-size:0.78rem;">
            <a href="#/public-calendar" style="color:var(--royal);font-weight:700;">Calendrier Public</a>
            <a href="https://www.worlddancesport.org/" target="_blank" rel="noopener" style="color:var(--navy);font-weight:700;">🌐 Infos WDSF</a>
            <a href="https://www.worlddancesport.org/Calendar/Competition" target="_blank" rel="noopener" style="color:var(--navy);font-weight:700;">🗓️ Calendrier WDSF</a>
          </div>
          <div style="text-align:center;margin-top:10px;font-size:0.76rem;color:var(--muted);">
            Contact officiel fédération : <a href="mailto:contact.fecodas@gmail.com" style="color:var(--navy);font-weight:700;">contact.fecodas@gmail.com</a>
          </div>
        </div>
      </div>
    `;

    // Tabs switching
    root.querySelectorAll('#auth-tabs .tab-btn').forEach((btn) => {
      btn.onclick = () => {
        root.querySelectorAll('#auth-tabs .tab-btn').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        const tab = btn.dataset.tab;
        ['login', 'setup_pw', 'phone_otp', 'register'].forEach((id) => {
          document.getElementById(`auth-panel-${id}`).classList.toggle('hidden', id !== tab);
        });
      };
    });

    // Forgot password link
    const btnForgot = document.getElementById('btn-forgot-password');
    if (btnForgot) btnForgot.onclick = () => this.openForgotPasswordModal();

    // Email/Phone Login
    document.getElementById('login-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        const res = await API.request('/api/auth/login', {
          method: 'POST',
          body: JSON.stringify({ identifier: fd.get('identifier'), password: fd.get('password') })
        });
        API.setToken(res.access_token);
        window.AppState.session = res;
        showToast('Connexion réussie !', 'success');
        window.navigate('dashboard');
      } catch (err) {
        showToast(err.message, 'error');
      }
    };

    // Google Sign-In (Live Google Identity Services OAuth 2.0 when Client ID is configured, plus local instant mode)
    const openGoogleFallbackModal = () => {
      openModal(`
        <div class="card-header">
          <div>
            <div class="card-title">Connexion via Google</div>
            <div class="card-subtitle">Accès rapide par compte Google / Gmail</div>
          </div>
          <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
        </div>
        <div class="alert" style="font-size:0.82rem;">
          <b>Mode test local actif :</b> connectez-vous immédiatement avec votre adresse Gmail.<br/>
          Pour activer la vraie fenêtre officielle <b>Google OAuth 2.0</b>, collez votre <b>Google Client ID</b> dans <i>Paramètres &amp; Audit</i> (compte Président) ou dans <code>.env</code> (origine autorisée : <code>${esc(window.location.origin)}</code>).
        </div>
        <form id="google-demo-form">
          <div class="form-group">
            <label class="form-label">Votre adresse Google / Gmail *</label>
            <input class="form-control" name="demo_email" type="email" required value="" placeholder="ex: tmateta.feco@gmail.com ou votre.nom@gmail.com" />
          </div>
          <div class="form-group">
            <label class="form-label">Votre nom complet (uniquement si nouveau compte)</label>
            <input class="form-control" name="demo_name" value="" placeholder="Prénom Nom" />
          </div>
          <button class="btn btn-primary btn-block" type="submit">Se connecter avec ce compte Google</button>
        </form>
      `);
      document.getElementById('google-demo-form').onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          const res = await API.request('/api/auth/google', {
            method: 'POST',
            body: JSON.stringify({ demo_email: fd.get('demo_email'), demo_name: fd.get('demo_name') })
          });
          closeModal();
          API.setToken(res.access_token);
          window.AppState.session = res;
          showToast('Connecté avec Google !', 'success');
          window.navigate('dashboard');
        } catch (err) {
          showToast(err.message, 'error');
        }
      };
    };

    document.getElementById('btn-google-login').onclick = openGoogleFallbackModal;
    const btnGoogleReg = document.getElementById('btn-google-register');
    if (btnGoogleReg) btnGoogleReg.onclick = openGoogleFallbackModal;

    // Load live Google Identity Services SDK automatically if GOOGLE_CLIENT_ID is configured
    API.request('/api/auth/config').then((cfg) => {
      const hint = document.getElementById('google-status-hint');
      if (cfg.google_oauth_configured && cfg.google_client_id) {
        if (hint) hint.textContent = 'Google OAuth 2.0 officiel actif';
        const initGis = () => {
          if (!window.google || !window.google.accounts || !window.google.accounts.id) return;
          window.google.accounts.id.initialize({
            client_id: cfg.google_client_id,
            callback: async (response) => {
              try {
                const res = await API.request('/api/auth/google', {
                  method: 'POST',
                  body: JSON.stringify({ id_token: response.credential })
                });
                API.setToken(res.access_token);
                window.AppState.session = res;
                showToast('Connexion Google officielle réussie !', 'success');
                window.navigate('dashboard');
              } catch (err) {
                showToast(err.message, 'error');
              }
            }
          });
          const slot = document.getElementById('google-official-slot');
          if (slot) {
            slot.innerHTML = '';
            window.google.accounts.id.renderButton(slot, {
              theme: 'outline',
              size: 'large',
              width: 340,
              text: 'continue_with',
              locale: window.FECODAS_I18N.lang
            });
            document.getElementById('btn-google-login').classList.add('hidden');
          }
          if (btnGoogleReg) {
            btnGoogleReg.onclick = () => window.google.accounts.id.prompt();
          }
        };
        if (window.google && window.google.accounts) {
          initGis();
        } else {
          const s = document.createElement('script');
          s.src = 'https://accounts.google.com/gsi/client';
          s.async = true;
          s.defer = true;
          s.onload = initGis;
          document.head.appendChild(s);
        }
      } else if (hint) {
        hint.textContent = 'Mode démo Google actif (configurable en OAuth officiel dans Paramètres)';
      }
    }).catch(() => {});

    // Phone OTP
    document.getElementById('btn-send-otp').onclick = async () => {
      const phone = document.getElementById('otp-phone').value.trim();
      if (!phone) return showToast('Entrez un numéro de téléphone.', 'error');
      try {
        const res = await API.request('/api/auth/phone-otp/request', {
          method: 'POST',
          body: JSON.stringify({ phone })
        });
        document.getElementById('otp-step2').classList.remove('hidden');
        if (res.demo_code) {
          const hint = document.getElementById('otp-demo-hint');
          hint.classList.remove('hidden');
          hint.innerHTML = `Mode test local — Code généré : <b>${esc(res.demo_code)}</b> ${res.whatsapp_link ? `• <a href="${esc(res.whatsapp_link)}" target="_blank">Ouvrir WhatsApp</a>` : ''}`;
          document.getElementById('otp-code').value = res.demo_code;
        }
        showToast(res.message, 'success');
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
    document.getElementById('btn-verify-otp').onclick = async () => {
      const phone = document.getElementById('otp-phone').value.trim();
      const code = document.getElementById('otp-code').value.trim();
      try {
        const res = await API.request('/api/auth/phone-otp/verify', {
          method: 'POST',
          body: JSON.stringify({ phone, code })
        });
        API.setToken(res.access_token);
        window.AppState.session = res;
        showToast('Connexion par téléphone réussie !', 'success');
        window.navigate('dashboard');
      } catch (err) {
        showToast(err.message, 'error');
      }
    };

    // Toggle requested_role, dancer function & league_name selectors based on category
    const regCatSel = document.getElementById('reg-cat-sel');
    const regRoleBox = document.getElementById('reg-role-box');
    const regDancerFuncBox = document.getElementById('reg-dancer-func-box');
    const regLeagueBox = document.getElementById('reg-league-box');
    if (regCatSel && regRoleBox) {
      regCatSel.onchange = () => {
        const isDancer = regCatSel.value === 'danseur';
        regRoleBox.classList.toggle('hidden', isDancer);
        if (regDancerFuncBox) regDancerFuncBox.classList.toggle('hidden', !isDancer);
        if (regLeagueBox) {
          regLeagueBox.classList.toggle('hidden', regCatSel.value === 'direction');
        }
      };
    }

    // Register
    document.getElementById('register-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const email = fd.get('email').trim() || null;
      const phone = fd.get('phone').trim() || null;
      if (!email && !phone) {
        return showToast('Veuillez indiquer au moins un email OU un numéro de téléphone.', 'error');
      }
      const pwErr = this.validatePasswordPolicy(fd.get('password'));
      if (pwErr) return showToast(pwErr, 'error');
      const cat = fd.get('profile_category');
      try {
        const res = await API.request('/api/auth/register', {
          method: 'POST',
          body: JSON.stringify({
            first_name: fd.get('first_name'),
            last_name: fd.get('last_name'),
            profile_category: cat,
            sub_category: cat === 'danseur' ? (fd.get('sub_category') || 'Danseur / Athlète') : null,
            requested_role: cat === 'danseur' ? null : fd.get('requested_role'),
            league_name: cat === 'direction' ? null : ((fd.get('league_name') || '').trim() || null),
            email,
            phone,
            password: fd.get('password'),
            preferred_language: window.FECODAS_I18N.lang
          })
        });
        API.setToken(res.access_token);
        window.AppState.session = res;
        showToast(cat === 'danseur'
          ? 'Compte créé ! Complétez votre dossier membre.'
          : 'Compte officiel soumis ! En attente de validation par le Président ou Vice-Président.', 'success');
        window.navigate('profile');
      } catch (err) {
        showToast(err.message, 'error');
      }
    };

    // Personal password setup flow (for President Guissy MUANGA, VP Théo MATETA, SG, DT...)
    document.getElementById('btn-pwsetup-req').onclick = async () => {
      const ident = document.getElementById('pwsetup-id').value.trim();
      if (!ident) return showToast('Entrez votre email ou votre numéro de téléphone.', 'error');
      try {
        const res = await API.request('/api/auth/setup-password/request', {
          method: 'POST',
          body: JSON.stringify({ identifier: ident })
        });
        document.getElementById('pwsetup-step2').classList.remove('hidden');
        const hint = document.getElementById('pwsetup-hint');
        hint.classList.remove('hidden');
        hint.innerHTML = `Compte identifié : <b>${esc(res.account_name)}</b> (${esc(t('role_' + res.role))})`
          + (res.demo_code ? `<br/>Code d'activation (mode local) : <b>${esc(res.demo_code)}</b>` : '')
          + (res.whatsapp_link ? ` • <a href="${esc(res.whatsapp_link)}" target="_blank">Ouvrir WhatsApp</a>` : '');
        if (res.demo_code) document.getElementById('pwsetup-code').value = res.demo_code;
        showToast(res.message, 'success');
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
    document.getElementById('btn-pwsetup-confirm').onclick = async () => {
      const ident = document.getElementById('pwsetup-id').value.trim();
      const code = document.getElementById('pwsetup-code').value.trim();
      const pw1 = document.getElementById('pwsetup-new1').value;
      const pw2 = document.getElementById('pwsetup-new2').value;
      const pwErr = this.validatePasswordPolicy(pw1);
      if (pwErr) return showToast(pwErr, 'error');
      if (pw1 !== pw2) return showToast('Les deux mots de passe ne correspondent pas.', 'error');
      try {
        const res = await API.request('/api/auth/setup-password/confirm', {
          method: 'POST',
          body: JSON.stringify({ identifier: ident, code, new_password: pw1 })
        });
        API.setToken(res.access_token);
        window.AppState.session = res;
        showToast(`Bienvenue ${res.profile?.first_name || ''} ! Votre mot de passe personnel est actif.`, 'success');
        window.navigate('dashboard');
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
  },

  openForgotPasswordModal() {
    openModal(`
      <div class="card-header">
        <div>
          <div class="card-title">🔑 Mot de passe oublié</div>
          <div class="card-subtitle">Recevez un lien sécurisé pour réinitialiser votre mot de passe</div>
        </div>
        <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
      </div>
      <form id="forgot-pw-form">
        <div class="form-group">
          <label class="form-label">Votre Email ou Numéro de téléphone *</label>
          <input class="form-control" name="identifier" required placeholder="ex: nom@gmail.com ou +243..." />
        </div>
        <button class="btn btn-primary btn-block" type="submit">Envoyer le lien de réinitialisation</button>
      </form>
      <div id="forgot-pw-result" style="margin-top:12px;"></div>
    `);
    document.getElementById('forgot-pw-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const box = document.getElementById('forgot-pw-result');
      try {
        const res = await API.request('/api/auth/forgot-password', {
          method: 'POST',
          body: JSON.stringify({ identifier: fd.get('identifier') })
        });
        box.innerHTML = `
          <div class="alert alert-success" style="font-size:0.84rem;">
            ✓ ${esc(res.message)}
            ${res.reset_link ? `<div style="margin-top:8px;"><a class="btn btn-gold btn-sm" href="${esc(res.reset_link)}" onclick="closeModal()">🔗 Ouvrir le lien de réinitialisation</a></div>` : ''}
            ${res.whatsapp_link ? `<div style="margin-top:6px;"><a class="btn btn-success btn-sm" href="${esc(res.whatsapp_link)}" target="_blank">💬 Recevoir / Ouvrir sur WhatsApp</a></div>` : ''}
          </div>
        `;
      } catch (err) {
        box.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
      }
    };
  },

  async renderResetPassword(root, token) {
    root.innerHTML = `<div class="auth-wrapper"><div class="auth-card">Vérification du lien de réinitialisation...</div></div>`;
    try {
      const info = await API.request(`/api/auth/reset-password/${encodeURIComponent(token)}`);
      root.innerHTML = `
        <div class="auth-wrapper">
          <div class="auth-card" style="max-width:460px;">
            <div class="auth-header">
              <img src="/static/icons/fecodas-logo.svg" alt="FECODAS" />
              <div style="font-size:0.74rem;font-weight:800;color:var(--navy);margin-top:6px;">RÉPUBLIQUE DÉMOCRATIQUE DU CONGO</div>
              <div style="font-size:0.7rem;font-weight:700;color:var(--royal);margin-bottom:4px;">MINISTÈRE DES SPORTS ET LOISIRS</div>
              <h1>Nouveau mot de passe</h1>
              <p>Compte : <b>${esc(info.account_name)}</b></p>
            </div>
            <form id="reset-pw-confirm-form">
              <div class="form-group">
                <label class="form-label">Nouveau mot de passe *</label>
                <input class="form-control" type="password" name="new_password" minlength="8" required placeholder="••••••••" />
                ${this.passwordPolicyHintHtml()}
              </div>
              <div class="form-group">
                <label class="form-label">Confirmer le nouveau mot de passe *</label>
                <input class="form-control" type="password" name="confirm_password" minlength="8" required placeholder="••••••••" />
              </div>
              <button class="btn btn-primary btn-block" type="submit">Réinitialiser mon mot de passe &amp; Me connecter</button>
            </form>
            <div style="text-align:center;margin-top:12px;">
              <a href="#/login" style="font-size:0.82rem;color:var(--royal);font-weight:700;">← Retour à la connexion</a>
            </div>
          </div>
        </div>
      `;
      document.getElementById('reset-pw-confirm-form').onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const pw1 = fd.get('new_password');
        const pw2 = fd.get('confirm_password');
        const err = this.validatePasswordPolicy(pw1);
        if (err) return showToast(err, 'error');
        if (pw1 !== pw2) return showToast('Les deux mots de passe ne correspondent pas.', 'error');
        try {
          const res = await API.request('/api/auth/reset-password', {
            method: 'POST',
            body: JSON.stringify({ token, new_password: pw1 })
          });
          API.setToken(res.access_token);
          window.AppState.session = res;
          showToast('Mot de passe réinitialisé avec succès ! Bienvenue.', 'success');
          window.navigate('dashboard');
        } catch (ex) {
          showToast(ex.message, 'error');
        }
      };
    } catch (err) {
      root.innerHTML = `
        <div class="auth-wrapper">
          <div class="auth-card">
            <div class="alert alert-danger">${esc(err.message)}</div>
            <a href="#/login" class="btn btn-primary btn-block">Retour à la connexion</a>
          </div>
        </div>
      `;
    }
  },

  // ---------------------------------------------------------------------------
  // 2. DASHBOARD VIEW
  // ---------------------------------------------------------------------------
  async renderDashboard(container) {
    const { user, profile, permissions } = window.AppState.session;
    container.innerHTML = `<div class="card">Chargement du tableau de bord...</div>`;
    try {
      const [stats, events, myApps] = await Promise.all([
        API.request('/api/admin/dashboard-stats'),
        API.request('/api/events'),
        API.request('/api/licenses')
      ]);

      const myOwnApproved = myApps.find((a) => a.profile_id === profile.id && a.status === 'approved');
      const isOfficial = user.role !== 'danseur';
      const isOfficialMember = profile.profile_category !== 'danseur' || isOfficial;
      const isDancerOnly = !isOfficialMember;

      const isPrivilegedLead = ['president', 'vice_president'].includes(user.role);
      const isDirectionNational = profile.profile_category === 'direction';
      const cleanDashFunction = (profile.federation_function || profile.sub_category || t('role_' + user.role))
        .replace(/\(Compte Privilégié\)/gi, '').replace(/Compte Privilégié/gi, '').trim();

      container.innerHTML = `
        ${isPrivilegedLead ? `
          <div class="card" style="background:linear-gradient(135deg, var(--navy-dark) 0%, var(--navy) 100%);color:#FFF;border:1.5px solid var(--gold);">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
              <div>
                <div style="font-size:0.75rem;color:#FDE68A;font-weight:800;letter-spacing:0.6px;">★ DIRECTION / BUREAU EXÉCUTIF — ${user.role === 'president' ? 'PRÉSIDENCE FECODAS' : 'VICE-PRÉSIDENCE FECODAS'}</div>
                <div style="font-size:1.25rem;font-weight:800;margin-top:2px;">${esc(profile.first_name)} ${esc(profile.last_name)} ${profile.official_matricule ? '• ' + esc(profile.official_matricule) : ''}</div>
                <div style="font-size:0.8rem;color:#CBD5E1;margin-top:2px;">Direction Nationale — Validation des inscriptions, comptes officiels, ligues, licences, paiements et gestion RBAC.</div>
              </div>
              <button class="btn btn-gold btn-sm" onclick="ViewsCore.openChangePasswordModal()">🔐 Mon mot de passe</button>
            </div>
          </div>
        ` : ''}

        ${user.must_change_password ? `
          <div class="alert alert-danger" style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
            <span>🔐 <b>Sécurité (1ère connexion) :</b> vous utilisez encore le mot de passe temporaire. Veuillez créer votre propre mot de passe personnel privé.</span>
            <button class="btn btn-danger btn-sm" onclick="ViewsCore.openChangePasswordModal()">Créer mon mot de passe maintenant</button>
          </div>
        ` : ''}

        ${!permissions.can_write ? `<div class="alert alert-warn">🔒 <b>${esc(t('read_only_badge'))}</b> : ${esc(t('read_only_notice'))}</div>` : ''}
        ${user.account_status === 'pending_approval'
          ? `<div class="alert alert-danger">⏳ <b>Compte officiel (${esc(user.requested_role || 'Officiel')}) en attente de validation :</b> le Président ou le Vice-Président a été alerté par Email et WhatsApp. Dès validation, vous recevrez une confirmation et vos droits seront activés.</div>` : ''}
        ${permissions.can_admin && stats.members && stats.members.pending_official_accounts > 0
          ? `<div class="alert alert-warn" style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
              <span>🔔 <b>${stats.members.pending_official_accounts} compte(s) officiel(s)</b> en attente de validation Présidence / Vice-Présidence.</span>
              <button class="btn btn-primary btn-sm" onclick="navigate('members')">Valider maintenant</button>
            </div>` : ''}
        ${(permissions.can_validate_licenses || permissions.can_validate_member_cards) && stats.licenses && ((stats.licenses.pending_step1 || 0) + (stats.licenses.pending_step2 || 0) > 0 || (stats.members && stats.members.pending_service_cards > 0))
          ? `<div class="alert" style="border-left-color:var(--royal);background:#EEF2FF;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
              <span>🔔 <b>Alerte Validateur :</b>
                ${((stats.licenses.pending_step1 || 0) + (stats.licenses.pending_step2 || 0)) > 0 ? `<b>${(stats.licenses.pending_step1 || 0) + (stats.licenses.pending_step2 || 0)} demande(s) de Licence</b> ` : ''}
                ${(stats.members && stats.members.pending_service_cards > 0) ? `${((stats.licenses.pending_step1 || 0) + (stats.licenses.pending_step2 || 0)) > 0 ? 'et ' : ''}<b>${stats.members.pending_service_cards} Carte(s) de Service</b> ` : ''}
                en attente de validation.
              </span>
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                ${((stats.licenses.pending_step1 || 0) + (stats.licenses.pending_step2 || 0)) > 0 ? `<button class="btn btn-primary btn-sm" onclick="navigate('licenses')">🏅 Valider les Licences</button>` : ''}
                ${(stats.members && stats.members.pending_service_cards > 0) ? `<button class="btn btn-gold btn-sm" onclick="ViewsCore.renderLicenses(document.getElementById('page-content'), 'rights')">🪪 Valider les Cartes de Service</button>` : ''}
              </div>
            </div>` : ''}
        ${isOfficial && permissions.can_write && !permissions.validator_approved && !['observateur', 'interprete', 'staff_medical'].includes(user.role)
          ? `<div class="alert alert-danger">⚠️ <b>Habilitation en attente :</b> votre compte officiel doit d'abord être <b>validé par le Président ou le Vice-Président</b> avant de pouvoir valider des athlètes ou des licences.</div>` : ''}

        ${stats.scope === 'official' && stats.members ? `
          <div class="grid-4" style="margin-bottom:18px;">
            <div class="kpi-card">
              <div class="kpi-label">Fichier Membres</div>
              <div class="kpi-value">${stats.members.total}</div>
              <div class="kpi-sub">${stats.members.dancers} danseurs • ${stats.members.staff} tech • ${stats.members.medical || 0} médical • ${stats.members.direction} direction</div>
            </div>
            <div class="kpi-card green">
              <div class="kpi-label">Licences Actives</div>
              <div class="kpi-value">${stats.licenses.active}</div>
              <div class="kpi-sub">Registre officiel FECODAS</div>
            </div>
            <div class="kpi-card gold">
              <div class="kpi-label">Dossiers Licences en cours</div>
              <div class="kpi-value">${stats.licenses.total_pending}</div>
              <div class="kpi-sub">Étape 1: ${stats.licenses.pending_step1 || 0} • Étape 2: ${stats.licenses.pending_step2 || 0} • Paiement: ${stats.licenses.awaiting_payment || 0}</div>
            </div>
            <div class="kpi-card ${stats.finance ? (stats.finance.balance >= 0 ? 'green' : 'red') : ''}">
              ${stats.finance ? `
                <div class="kpi-label">Solde Trésorerie</div>
                <div class="kpi-value">${stats.finance.balance.toFixed(0)} $</div>
                <div class="kpi-sub">Recettes ${stats.finance.revenue}$ • Dépenses ${stats.finance.expenses}$</div>
              ` : `
                <div class="kpi-label">Événements à venir</div>
                <div class="kpi-value">${stats.upcoming_events}</div>
                <div class="kpi-sub">Calendrier National &amp; WDSF</div>
              `}
            </div>
          </div>
        ` : `
          <div class="grid-3" style="margin-bottom:18px;">
            <div class="kpi-card green">
              <div class="kpi-label">Mon Statut Licence</div>
              <div class="kpi-value" style="font-size:1.25rem;">${esc(profile.license_number || 'En attente')}</div>
              <div class="kpi-sub">Dossier personnel privé (confidentiel)</div>
            </div>
            <div class="kpi-card gold">
              <div class="kpi-label">Mes Demandes</div>
              <div class="kpi-value">${myApps.length}</div>
              <div class="kpi-sub">Suivi en temps réel (3 étapes)</div>
            </div>
            <div class="kpi-card">
              <div class="kpi-label">Compétitions à venir</div>
              <div class="kpi-value">${stats.upcoming_events}</div>
              <div class="kpi-sub">Calendrier FECODAS &amp; WDSF</div>
            </div>
          </div>
        `}

        <div class="grid-2">
          <div class="card">
            <div class="card-header">
              <div>
                <div class="card-title">${isDirectionNational ? '🪪 Ma Carte de Service — Direction Nationale' : (isOfficialMember ? '🪪 Ma Carte de Service Officielle' : '🏅 Ma Licence Fédérale (Athlète / Danseur)')}</div>
                <div class="card-subtitle">
                  ${isOfficialMember ? 'Administration / Staff / Direction' : 'Athlète / Danseur'} • ${esc(t('cat_' + profile.profile_category))}
                  ${!isDirectionNational && profile.league_name ? ' • ' + esc(profile.league_name) : ''}
                  ${!isDirectionNational && profile.club_name ? ' • ' + esc(profile.club_name) : ''}
                </div>
              </div>
              ${isOfficialMember
                ? statusBadge(profile.card_validation_status && profile.card_validation_status !== 'none' ? profile.card_validation_status : profile.license_status)
                : statusBadge(profile.license_status)}
            </div>

            <div class="license-visual" style="position:relative;overflow:hidden;${isOfficialMember
              ? 'background:linear-gradient(135deg,#061742 0%,#0A2463 60%,#1E293B 100%);border:2px solid #E8A317;'
              : 'background:linear-gradient(135deg,#0F2B6B 0%,#1D4ED8 55%,#0F766E 100%);border:2px solid #38BDF8;'}">
              ${((isDancerOnly && profile.license_status !== 'approved') || (isOfficialMember && profile.card_validation_status !== 'approved')) ? `
                <div style="position:absolute;inset:0;background:repeating-linear-gradient(-45deg,rgba(255,255,255,0.06) 0px,rgba(255,255,255,0.06) 8px,rgba(153,27,27,0.22) 8px,rgba(153,27,27,0.22) 16px);z-index:10;pointer-events:none;"></div>
                <div style="position:absolute;top:50%;left:-24%;right:-24%;transform:translateY(-50%) rotate(-18deg);padding:9px 12px;background:linear-gradient(90deg,rgba(153,27,27,0.96),rgba(214,40,57,0.98),rgba(153,27,27,0.96));border-top:2.5px solid #FDE68A;border-bottom:2.5px solid #FDE68A;text-align:center;z-index:12;box-shadow:0 4px 20px rgba(0,0,0,0.52);pointer-events:none;">
                  <div style="color:#FFFFFF;font-weight:900;font-size:0.9rem;letter-spacing:2.4px;text-transform:uppercase;">${isDancerOnly ? 'DEMANDE EN COURS' : 'EN COURS'}</div>
                  <div style="color:#FDE68A;font-weight:700;font-size:0.66rem;margin-top:2px;">${isDancerOnly ? 'Paiement des frais de licence en attente' : 'Carte de Service en attente de validation hiérarchique'}</div>
                </div>
              ` : ''}
              <img src="/static/icons/fecodas-stamp-light.png" alt="Cachet FECODAS" style="position:absolute;right:12px;bottom:10px;width:74px;height:74px;opacity:0.85;pointer-events:none;" />
              <div style="font-size:0.65rem;color:#FDE68A;font-weight:800;letter-spacing:0.5px;border-bottom:1px solid rgba(255,255,255,0.16);padding-bottom:6px;margin-bottom:10px;">
                RÉPUBLIQUE DÉMOCRATIQUE DU CONGO • MINISTÈRE DES SPORTS ET LOISIRS
              </div>
              <div style="display:flex;align-items:center;gap:14px;">
                ${profile.photo_url
                  ? `<img src="${esc(profile.photo_url)}" class="avatar" alt="Photo" />`
                  : `<div class="avatar">${esc((profile.first_name[0] || '') + (profile.last_name[0] || ''))}</div>`}
                <div>
                  <div style="font-size:0.72rem;color:${isOfficialMember ? '#FDE68A' : '#7DD3FC'};font-weight:800;letter-spacing:0.4px;">
                    ${isOfficialMember ? '🪪 CARTE DE SERVICE OFFICIELLE • FECODAS' : '🏅 LICENCE FÉDÉRALE ATHLÈTE • FECODAS / WDSF'}
                  </div>
                  <div style="font-size:1.15rem;font-weight:800;">
                    ${esc(profile.first_name)} ${esc(profile.last_name)}
                    ${isDancerOnly && profile.athlete_nickname ? `<span style="font-size:0.86rem;color:#FDE68A;font-weight:700;"> « ${esc(profile.athlete_nickname)} »</span>` : ''}
                  </div>
                  <div style="font-size:0.8rem;color:#E2E8F0;margin-top:2px;"><b>Fonction :</b> ${esc(cleanDashFunction)}</div>
                  <div class="license-num">${esc(
                    isOfficialMember
                      ? (profile.card_validation_status === 'approved' ? (profile.official_matricule || 'CARTE ACTIVE') : 'EN COURS')
                      : (profile.license_number || 'DEMANDE EN COURS')
                  )}</div>
                  ${isDirectionNational ? `<div style="font-size:0.76rem;color:#CBD5E1;margin-top:2px;">Direction / Bureau Exécutif National</div>` : (
                    isOfficialMember
                      ? `<div style="font-size:0.76rem;color:#CBD5E1;margin-top:2px;">${profile.card_validation_status === 'approved' ? 'Carte de Service officielle active' : 'En attente de validation hiérarchique'}</div>`
                      : `<div style="font-size:0.78rem;color:#CBD5E1;margin-top:2px;">${profile.disciplines.map((d) => d.name).join(', ') || 'Complétez vos disciplines'}</div>`
                  )}
                </div>
              </div>
            </div>

            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px;">
              <button class="btn btn-royal btn-sm" onclick="navigate('card')">${isOfficialMember ? '🪪 Ma Carte de Service' : '🏅 Ma Licence'}</button>
              <button class="btn btn-primary btn-sm" onclick="navigate('profile')">Compléter mon profil</button>
              ${isDancerOnly ? `<button class="btn btn-gold btn-sm" onclick="navigate('licenses')">📝 Demander / Suivre ma licence</button>` : ''}
              ${isOfficial ? `<button class="btn btn-gold btn-sm" onclick="navigate('licenses')">📋 Licences &amp; Cartes de Service</button>` : ''}
              ${isDancerOnly && myOwnApproved ? `<a class="btn btn-success btn-sm" href="${API.downloadUrl('/api/licenses/' + myOwnApproved.id + '/pdf')}" target="_blank">📄 Licence PDF</a>` : ''}
              ${isOfficialMember && profile.card_validation_status === 'approved' ? `<a class="btn btn-success btn-sm" href="${API.downloadUrl('/api/licenses/my-card/pdf')}" target="_blank">📄 Carte de Service PDF</a>` : ''}
              ${isDancerOnly && !myOwnApproved ? `<button class="btn btn-outline btn-sm" onclick="ViewsCore.openPaymentInstructionsModal()">🏦 Instructions Paiement (RIB)</button>` : ''}
              ${(isDancerOnly && myOwnApproved) ? `<a class="btn btn-outline btn-sm" href="#/verify/${encodeURIComponent(profile.license_number)}">Vérif. QR</a>` : ''}
              ${(isOfficialMember && profile.card_validation_status === 'approved' && profile.official_matricule) ? `<a class="btn btn-outline btn-sm" href="#/verify/${encodeURIComponent(profile.official_matricule)}">Vérif. QR</a>` : ''}
            </div>
          </div>

          <div class="card">
            <div class="card-header">
              <div>
                <div class="card-title">Prochains Événements &amp; Compétitions</div>
                <div class="card-subtitle">Planning National FECODAS &amp; Circuit WDSF</div>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                <a class="btn btn-outline btn-sm" href="${esc(window.AppState.session.federation.wdsf_info_url || 'https://www.worlddancesport.org/')}" target="_blank" rel="noopener">🌐 Infos WDSF</a>
                <a class="btn btn-outline btn-sm" href="${esc(window.AppState.session.federation.wdsf_calendar_url || 'https://www.worlddancesport.org/Calendar/Competition')}" target="_blank" rel="noopener">🗓️ Calendrier WDSF</a>
                <button class="btn btn-outline btn-sm" onclick="navigate('events')">Voir tout</button>
              </div>
            </div>
            ${events.slice(0, 4).map((ev) => `
              <div style="padding:10px 0;border-bottom:1px solid #F1F5F9;display:flex;justify-content:space-between;align-items:center;gap:10px;">
                <div>
                  <div style="font-weight:700;font-size:0.9rem;color:var(--navy);">
                    <span class="badge ${ev.source === 'WDSF' ? 'badge-gold' : 'badge-navy'}">${esc(ev.source)}</span>
                    ${esc(ev.title)}
                  </div>
                  <div style="font-size:0.78rem;color:var(--muted);margin-top:2px;">
                    📅 ${fmtDate(ev.start_date)} • 📍 ${esc(ev.location)} (${esc(ev.country)})
                  </div>
                </div>
                ${ev.my_registration ? statusBadge(ev.my_registration.status) : `<button class="btn btn-royal btn-sm" onclick="navigate('events')">S'inscrire</button>`}
              </div>
            `).join('') || '<p class="card-subtitle">Aucun événement planifié.</p>'}
          </div>
        </div>

        ${isOfficial ? `
          <div class="card">
            <div class="card-header">
              <div>
                <div class="card-title">Actions rapides Officielles (${esc(t('role_' + user.role))})</div>
                <div class="card-subtitle">Accès direct selon vos prérogatives RBAC</div>
              </div>
            </div>
            <div style="display:flex;gap:10px;flex-wrap:wrap;">
              <button class="btn btn-primary" onclick="navigate('licenses')">File de validation licences (${stats.licenses.total_pending})</button>
              <button class="btn btn-outline" onclick="navigate('members')">Annuaire des membres (${stats.members.total})</button>
              <button class="btn btn-outline" onclick="navigate('messaging')">Messagerie &amp; Boîte d'envoi Email/WhatsApp</button>
              ${permissions.can_view_finance ? `<button class="btn btn-gold" onclick="navigate('finance')">Tableau de bord Trésorerie</button>` : ''}
              ${permissions.can_view_audit ? `<button class="btn btn-outline" onclick="navigate('admin')">Paramètres &amp; Journal d'Audit</button>` : ''}
            </div>
          </div>
        ` : ''}
      `;
    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  },

  // ---------------------------------------------------------------------------
  // 3. PROFILE & FULL REGISTRATION FORM (Photo cropper, Encrypted ID, Sports, Institutional)
  // ---------------------------------------------------------------------------
  async renderProfile(container) {
    const { user, permissions } = window.AppState.session;
    container.innerHTML = `<div class="card">Chargement du dossier complet...</div>`;
    try {
      const [profile, catalog] = await Promise.all([
        API.request('/api/members/me'),
        API.request('/api/members/catalog')
      ]);
      const selectedDiscs = new Set(profile.discipline_ids || []);
      const roAttr = permissions.can_write ? '' : 'disabled';
      const isAdmin = !!permissions.is_admin;
      const isServiceProfile = profile.profile_category !== 'danseur' || user.role !== 'danseur';

      container.innerHTML = `
        ${!permissions.can_write ? `<div class="alert alert-warn">🔒 ${esc(t('read_only_notice'))}</div>` : ''}

        <div class="card" style="${isAdmin ? 'border-left:4px solid var(--gold);background:#FFFDF7;' : ''}">
          <div class="card-header" style="margin-bottom:8px;">
            <div>
              <div class="card-title">
                Statut du Compte &amp; Niveau d'Accès
                ${isAdmin ? `<span class="badge badge-navy" style="margin-left:8px;border:1px solid var(--gold);color:#FDE68A;">🛡️ ADMINISTRATEUR</span>` : ''}
              </div>
              <div class="card-subtitle">
                Rôle fédéral : <b>${esc(t('role_' + user.role))}</b> • Document officiel :
                <b>${isServiceProfile ? '🪪 Carte de Service (Administration / Staff / Direction)' : '🏅 Licence Fédérale (Athlète / Danseur)'}</b>
                ${isServiceProfile && profile.official_matricule ? ' • Matricule : <b>' + esc(profile.official_matricule) + '</b>' : ''}
                ${!isServiceProfile && profile.license_number ? ' • Licence : <b>' + esc(profile.license_number) + '</b>' : ''}
              </div>
            </div>
            ${statusBadge(isServiceProfile ? (profile.card_validation_status || profile.license_status) : profile.license_status)}
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;font-size:0.78rem;">
            ${isAdmin ? `<span class="badge badge-gold">🔑 Gestion des Droits &amp; Paramètres Admin</span>` : ''}
            <span class="badge ${permissions.can_edit_members_file ? 'badge-green' : 'badge-gray'}">
              ${permissions.can_edit_members_file ? '✏️ Fichier Membres : Écriture autorisée' : '🔒 Fichier Membres : Lecture seule'}
            </span>
            ${permissions.can_validate_licenses ? `<span class="badge badge-blue">✓ Validateur Licences Athlètes</span>` : ''}
            ${permissions.can_validate_member_cards ? `<span class="badge badge-green">✓ Validateur Cartes de Service</span>` : ''}
            ${permissions.can_validate_presidency_cards ? `<span class="badge badge-navy">🛡️ Validation Cartes Présidence (Admin Système)</span>` : ''}
          </div>
          ${isAdmin ? `<div style="font-size:0.74rem;color:var(--muted);margin-top:8px;">ℹ️ Votre statut <b>Administrateur</b> est visible ici et dans la barre du portail (il n'est volontairement pas imprimé sur la Carte de Service).</div>` : ''}
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Photo d'identité &amp; Pièce d'identité chiffrée</div>
              <div class="card-subtitle">Compression automatique avant envoi • Pièce d'identité chiffrée au repos (RGPD)</div>
            </div>
            ${statusBadge(isServiceProfile ? (profile.card_validation_status || profile.license_status) : profile.license_status)}
          </div>

          <div class="grid-2">
            <div style="display:flex;align-items:center;gap:14px;padding:12px;border:1px solid var(--border);border-radius:12px;">
              ${profile.photo_url
                ? `<img id="profile-photo-preview" src="${esc(profile.photo_url)}" class="avatar" alt="Photo" />`
                : `<div id="profile-photo-preview" class="avatar">${esc((profile.first_name[0] || '') + (profile.last_name[0] || ''))}</div>`}
              <div>
                <div style="font-weight:700;font-size:0.9rem;">Photo d'identité officielle</div>
                <div style="font-size:0.78rem;color:var(--muted);margin-bottom:8px;">${isServiceProfile ? 'Utilisée sur votre Carte de Service Officielle PDF' : 'Utilisée sur votre Licence Fédérale Athlète PDF'}</div>
                <input type="file" id="input-photo-file" accept="image/*" class="hidden" />
                <button class="btn btn-primary btn-sm" id="btn-pick-photo" type="button" ${roAttr}>Téléverser &amp; Recadrer</button>
              </div>
            </div>

            <div style="padding:12px;border:1px solid var(--border);border-radius:12px;">
              <div style="font-weight:700;font-size:0.9rem;">Scan Passeport OU Carte d'électeur</div>
              <div style="font-size:0.78rem;color:var(--muted);margin-bottom:8px;">
                Statut : ${profile.has_id_scan ? '<b style="color:var(--green);">✓ Document chiffré enregistré</b>' : '<b style="color:var(--red);">Non téléversé</b>'}
              </div>
              <input type="file" id="input-id-file" accept="image/*,application/pdf" class="hidden" />
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                <button class="btn btn-royal btn-sm" id="btn-pick-id" type="button" ${roAttr}>Téléverser scan sécurisé</button>
                ${profile.has_id_scan ? `<a class="btn btn-outline btn-sm" href="${API.downloadUrl('/api/members/' + profile.id + '/id-document')}" target="_blank">Voir mon scan</a>` : ''}
              </div>
            </div>
          </div>
        </div>

        <form id="profile-full-form">
          <div class="card">
            <div class="card-title" style="margin-bottom:14px;">1. Catégorie &amp; Identité</div>
            <div class="grid-3">
              <div class="form-group">
                <label class="form-label">Grande catégorie *</label>
                <select class="form-control" name="profile_category" id="sel-prof-cat" ${roAttr}>
                  <option value="danseur" ${profile.profile_category === 'danseur' ? 'selected' : ''}>Danseur / Athlète</option>
                  <option value="staff_technique" ${profile.profile_category === 'staff_technique' ? 'selected' : ''}>Staff Technique &amp; Officiels (DT, Coachs, Interprète, Juges)</option>
                  <option value="staff_medical" ${profile.profile_category === 'staff_medical' ? 'selected' : ''}>Staff Médical (Médecin, Kiné, Infirmier, Prép. physique)</option>
                  <option value="direction" ${profile.profile_category === 'direction' ? 'selected' : ''}>Direction / Bureau Exécutif (Président, VP, SG, SG Adjoint...)</option>
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">Sous-catégorie / Fonction</label>
                <input class="form-control" name="sub_category" list="subcat-list" value="${esc(profile.sub_category || '')}" ${roAttr} />
                <datalist id="subcat-list">
                  ${Object.values(catalog.categories).flatMap((c) => c.sub_categories).map((s) => `<option value="${esc(s)}"></option>`).join('')}
                </datalist>
              </div>
              <div class="form-group">
                <label class="form-label">Sexe *</label>
                <select class="form-control" name="gender" ${roAttr}>
                  <option value="">Sélectionner</option>
                  <option value="M" ${profile.gender === 'M' ? 'selected' : ''}>Masculin (M)</option>
                  <option value="F" ${profile.gender === 'F' ? 'selected' : ''}>Féminin (F)</option>
                </select>
              </div>
            </div>

            <div class="grid-4">
              <div class="form-group">
                <label class="form-label">Nom *</label>
                <input class="form-control" name="last_name" required value="${esc(profile.last_name)}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Prénom(s) *</label>
                <input class="form-control" name="first_name" required value="${esc(profile.first_name)}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Surnom d'athlète (B-Boy / B-Girl / Scène)</label>
                <input class="form-control" name="athlete_nickname" value="${esc(profile.athlete_nickname || '')}" placeholder="Ex: B-Boy FlashKin" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Nationalité *</label>
                <input class="form-control" name="nationality" value="${esc(profile.nationality || 'Congolaise (RDC)')}" ${roAttr} />
              </div>
            </div>

            <div class="grid-4">
              <div class="form-group">
                <label class="form-label">Date de naissance</label>
                <input class="form-control" type="date" name="birth_date" value="${esc(profile.birth_date || '')}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Ville de naissance</label>
                <input class="form-control" name="birth_city" value="${esc(profile.birth_city || '')}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Type pièce d'identité</label>
                <select class="form-control" name="id_doc_type" ${roAttr}>
                  <option value="">Choisir</option>
                  <option value="passeport" ${profile.id_doc_type === 'passeport' ? 'selected' : ''}>Passeport</option>
                  <option value="carte_electeur" ${profile.id_doc_type === 'carte_electeur' ? 'selected' : ''}>Carte d'électeur</option>
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">Numéro Passeport / Carte</label>
                <input class="form-control" name="id_doc_number" value="${esc(profile.id_doc_number || '')}" placeholder="Chiffré en BDD" ${roAttr} />
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-title" style="margin-bottom:14px;">2. Coordonnées, Réponses (WhatsApp/Email) &amp; Réseaux Sociaux</div>
            <div class="grid-3">
              <div class="form-group">
                <label class="form-label">Email (au moins Email ou Tél requis)</label>
                <input class="form-control" type="email" name="email" value="${esc(profile.email || '')}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Téléphone principal</label>
                <input class="form-control" name="phone_primary" value="${esc(profile.phone_primary || '')}" placeholder="+243..." ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Numéro WhatsApp</label>
                <input class="form-control" name="whatsapp_number" value="${esc(profile.whatsapp_number || '')}" placeholder="+243..." ${roAttr} />
              </div>
            </div>

            <div class="grid-3">
              <div class="form-group">
                <label class="form-label">Ville de résidence</label>
                <input class="form-control" name="residence_city" value="${esc(profile.residence_city || '')}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Adresse physique</label>
                <input class="form-control" name="physical_address" value="${esc(profile.physical_address || '')}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Canal de réponse préféré</label>
                <select class="form-control" name="notification_channel" ${roAttr}>
                  <option value="both" ${profile.notification_channel === 'both' ? 'selected' : ''}>Email + WhatsApp</option>
                  <option value="whatsapp" ${profile.notification_channel === 'whatsapp' ? 'selected' : ''}>WhatsApp uniquement</option>
                  <option value="email" ${profile.notification_channel === 'email' ? 'selected' : ''}>Email uniquement</option>
                </select>
              </div>
            </div>

            <div class="grid-3">
              <div class="form-group">
                <label class="form-label">Facebook (lien ou pseudo)</label>
                <input class="form-control" name="facebook_handle" value="${esc(profile.facebook_handle || '')}" placeholder="@pseudo ou lien" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">TikTok</label>
                <input class="form-control" name="tiktok_handle" value="${esc(profile.tiktok_handle || '')}" placeholder="@pseudo" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Instagram</label>
                <input class="form-control" name="instagram_handle" value="${esc(profile.instagram_handle || '')}" placeholder="@pseudo" ${roAttr} />
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-title" style="margin-bottom:14px;">3. Parcours Sportif (Danseurs) &amp; Institutionnel (Staff / Direction)</div>
            <div class="form-group">
              <label class="form-label">Discipline(s) pratiquée(s) ou encadrée(s) (multi-choix)</label>
              <div class="chip-group" id="disc-chips">
                ${catalog.disciplines.map((d) => `
                  <button type="button" class="chip-toggle ${selectedDiscs.has(d.id) ? 'selected' : ''}" data-id="${d.id}" ${roAttr}>
                    ${esc(d.name)}
                  </button>
                `).join('')}
              </div>
            </div>

            <div class="grid-3">
              <div class="form-group">
                <label class="form-label">Groupe / Club d'appartenance</label>
                <select class="form-control" name="club_id" ${roAttr}>
                  <option value="">FECODAS — Rattachement Direct</option>
                  ${catalog.clubs.map((c) => `<option value="${c.id}" ${profile.club_id === c.id ? 'selected' : ''}>${esc(c.name)} (${esc(c.city)})</option>`).join('')}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">Niveau sportif</label>
                <select class="form-control" name="level" ${roAttr}>
                  <option value="">Sélectionner</option>
                  ${catalog.levels.map((l) => `<option value="${esc(l)}" ${profile.level === l ? 'selected' : ''}>${esc(l)}</option>`).join('')}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">Numéro de licence internationale (ID WDSF)</label>
                <input class="form-control" name="wdsf_license_id" value="${esc(profile.wdsf_license_id || '')}" placeholder="ex: MIN-10098421" ${roAttr} />
              </div>
            </div>

            <div class="grid-3">
              <div class="form-group">
                <label class="form-label">Classement national</label>
                <input class="form-control" name="national_ranking" value="${esc(profile.national_ranking || '')}" placeholder="ex: 1er, Top 8..." ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Année du classement</label>
                <input class="form-control" type="number" name="ranking_year" value="${esc(profile.ranking_year || '')}" placeholder="2026" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Sélection internationale</label>
                <select class="form-control" name="international_selection" ${roAttr}>
                  <option value="false" ${!profile.international_selection ? 'selected' : ''}>Non</option>
                  <option value="true" ${profile.international_selection ? 'selected' : ''}>Oui (Équipe Nationale RDC)</option>
                </select>
              </div>
            </div>

            ${!isServiceProfile ? `
            <div class="form-group" style="background:#F8FAFC;border:1px solid var(--border);border-radius:10px;padding:12px 14px;">
              <label class="form-label" style="margin-bottom:8px;">Demande de Licence Athlète souhaitée (cochez une ou les deux cases)</label>
              <div style="display:flex;gap:18px;flex-wrap:wrap;font-size:0.9rem;font-weight:600;">
                <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
                  <input type="checkbox" name="request_national_license" ${profile.request_national_license !== false ? 'checked' : ''} ${roAttr} />
                  <span>🇨🇩 Licence Nationale (FECODAS)</span>
                </label>
                <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
                  <input type="checkbox" name="request_international_license" ${profile.request_international_license ? 'checked' : ''} ${roAttr} />
                  <span>🌍 Licence Internationale (WDSF)</span>
                </label>
              </div>
            </div>
            ` : ''}

            <div class="grid-3">
              <div class="form-group">
                <label class="form-label">${isServiceProfile ? 'Fonction exacte (affichée sur votre Carte de Service) *' : 'Catégorie / Fonction (affichée sur votre Licence) *'}</label>
                <input class="form-control" name="federation_function" list="func-list" value="${esc((profile.federation_function || '').replace(/\(Compte Privilégié\)/gi, '').trim())}" placeholder="Ex: Président, Vice-Président, SG, Président de la Ligue, Secrétaire de la Ligue, Coach..." ${roAttr} />
                <datalist id="func-list">
                  <option value="Artiste"></option>
                  <option value="Artiste Danseur"></option>
                  <option value="Danseur / Athlète"></option>
                  <option value="Président"></option>
                  <option value="Vice-Président"></option>
                  <option value="Secrétaire Général"></option>
                  <option value="Secrétaire National"></option>
                  <option value="Trésorier Général"></option>
                  <option value="Directeur Technique National"></option>
                  <option value="Président de la Ligue"></option>
                  <option value="Secrétaire de la Ligue"></option>
                  <option value="Directeur Technique de la Ligue"></option>
                  <option value="Coach National"></option>
                  <option value="Entraîneur / Coach"></option>
                  <option value="Danseur / Athlète"></option>
                </datalist>
              </div>
              <div class="form-group">
                <label class="form-label">Ligue de rattachement (Danseurs, Coachs &amp; Ligues)</label>
                <input class="form-control" name="league_name" list="leagues-list" value="${esc(profile.league_name || '')}" placeholder="Ex: Ligue de Kinshasa, Ligue de Lubumbashi..." ${roAttr} />
                <datalist id="leagues-list">
                  ${(catalog.leagues || [
                    'Ligue de Kinshasa', 'Ligue de Lubumbashi (Haut-Katanga)', 'Ligue de Goma (Nord-Kivu)',
                    'Ligue de Bukavu (Sud-Kivu)', 'Ligue de Kisangani (Tshopo)', 'Ligue de Matadi (Kongo-Central)'
                  ]).map((lg) => `<option value="${esc(lg)}"></option>`).join('')}
                </datalist>
              </div>
              <div class="form-group">
                <label class="form-label">Qualifications / Diplômes</label>
                <input class="form-control" name="qualifications" value="${esc(profile.qualifications || '')}" ${roAttr} />
              </div>
            </div>
            <div style="font-size:0.76rem;color:var(--muted);margin-bottom:10px;">
              ℹ️ <i><b>Dissociation officielle :</b> la <b>Carte de Service</b> concerne l'Administration, le Staff, la Présidence et la Vice-Présidence (sans club ni ville pour la Direction Nationale ; sans durée d'expiration pour Président, Vice-Président et SG). La <b>Licence Fédérale</b> (validité 1 an) concerne exclusivement les <b>Athlètes / Danseurs</b>.</i>
            </div>

            ${permissions.can_write ? `
              <div style="display:flex;gap:10px;justify-content:space-between;flex-wrap:wrap;margin-top:8px;">
                <button class="btn btn-outline" type="button" onclick="ViewsCore.openChangePasswordModal()">🔐 Modifier mon mot de passe personnel</button>
                <button class="btn btn-primary" type="submit">Enregistrer mon dossier complet</button>
              </div>
            ` : ''}
          </div>
        </form>
      `;

      // Multi-select disciplines chips
      container.querySelectorAll('#disc-chips .chip-toggle').forEach((chip) => {
        chip.onclick = () => {
          const id = parseInt(chip.dataset.id, 10);
          if (selectedDiscs.has(id)) {
            selectedDiscs.delete(id);
            chip.classList.remove('selected');
          } else {
            selectedDiscs.add(id);
            chip.classList.add('selected');
          }
        };
      });

      // Photo cropper & upload
      const photoIn = document.getElementById('input-photo-file');
      document.getElementById('btn-pick-photo').onclick = () => photoIn.click();
      photoIn.onchange = () => {
        const file = photoIn.files[0];
        if (!file) return;
        openPhotoCropper(file, async (blob, origKB, compKB) => {
          const fd = new FormData();
          fd.append('file', blob, 'photo.jpg');
          try {
            const res = await API.request('/api/members/me/photo', { method: 'POST', body: fd });
            showToast(`Photo enregistrée (compressée : ${origKB} Ko → ${compKB} Ko)`, 'success');
            await window.refreshSession();
            this.renderProfile(container);
          } catch (err) {
            showToast(err.message, 'error');
          }
        });
      };

      // Encrypted ID Document upload (auto-compressed)
      const idIn = document.getElementById('input-id-file');
      document.getElementById('btn-pick-id').onclick = () => idIn.click();
      idIn.onchange = async () => {
        const file = idIn.files[0];
        if (!file) return;
        const { blob, originalKB, compressedKB } = await compressImageFile(file, 1400, 0.8);
        const fd = new FormData();
        fd.append('file', blob, file.name);
        try {
          await API.request('/api/members/me/id-document', { method: 'POST', body: fd });
          showToast(`Pièce d'identité chiffrée et envoyée (${originalKB} Ko → ${compressedKB} Ko)`, 'success');
          this.renderProfile(container);
        } catch (err) {
          showToast(err.message, 'error');
        }
      };

      // Save full profile
      document.getElementById('profile-full-form').onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const payload = {
          profile_category: fd.get('profile_category'),
          sub_category: fd.get('sub_category') || null,
          gender: fd.get('gender') || null,
          last_name: fd.get('last_name'),
          first_name: fd.get('first_name'),
          athlete_nickname: fd.get('athlete_nickname') || null,
          nationality: fd.get('nationality'),
          birth_date: fd.get('birth_date') || null,
          birth_city: fd.get('birth_city') || null,
          id_doc_type: fd.get('id_doc_type') || null,
          id_doc_number: fd.get('id_doc_number') || null,
          email: fd.get('email') || null,
          phone_primary: fd.get('phone_primary') || null,
          whatsapp_number: fd.get('whatsapp_number') || null,
          residence_city: fd.get('residence_city') || null,
          physical_address: fd.get('physical_address') || null,
          notification_channel: fd.get('notification_channel'),
          facebook_handle: fd.get('facebook_handle') || null,
          tiktok_handle: fd.get('tiktok_handle') || null,
          instagram_handle: fd.get('instagram_handle') || null,
          discipline_ids: Array.from(selectedDiscs),
          club_id: fd.get('club_id') ? parseInt(fd.get('club_id'), 10) : null,
          level: fd.get('level') || null,
          wdsf_license_id: fd.get('wdsf_license_id') || null,
          national_ranking: fd.get('national_ranking') || null,
          ranking_year: fd.get('ranking_year') ? parseInt(fd.get('ranking_year'), 10) : null,
          international_selection: fd.get('international_selection') === 'true',
          request_national_license: fd.get('request_national_license') === 'on',
          request_international_license: fd.get('request_international_license') === 'on',
          federation_function: fd.get('federation_function') || null,
          league_name: fd.get('league_name') || null,
          attachment_region: fd.get('league_name') || null,
          qualifications: fd.get('qualifications') || null
        };
        try {
          await API.request('/api/members/me', { method: 'PUT', body: JSON.stringify(payload) });
          await window.refreshSession();
          showToast('Profil enregistré avec succès !', 'success');
        } catch (err) {
          showToast(err.message, 'error');
        }
      };
    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  },

  openChangePasswordModal() {
    const mustChange = !!window.AppState.session?.user?.must_change_password;
    openModal(`
      <div class="card-header">
        <div>
          <div class="card-title">🔐 ${mustChange ? 'Créer votre mot de passe personnel' : 'Modifier mon mot de passe personnel'}</div>
          <div class="card-subtitle">Compte : ${esc(window.AppState.session?.profile?.first_name || '')} ${esc(window.AppState.session?.profile?.last_name || '')}</div>
        </div>
        <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
      </div>
      <form id="change-pw-form">
        ${!mustChange ? `
          <div class="form-group">
            <label class="form-label">Mot de passe actuel *</label>
            <input class="form-control" type="password" name="current_password" required />
          </div>
        ` : `<div class="alert">Choisissez votre propre mot de passe secret (au moins 8 caractères). Il remplacera le mot de passe temporaire.</div>`}
        <div class="form-group">
          <label class="form-label">Nouveau mot de passe personnel *</label>
          <input class="form-control" type="password" name="new_password" minlength="8" required />
          ${this.passwordPolicyHintHtml()}
        </div>
        <div class="form-group">
          <label class="form-label">Confirmez le nouveau mot de passe *</label>
          <input class="form-control" type="password" name="confirm_password" minlength="8" required />
        </div>
        <button class="btn btn-primary btn-block" type="submit">Enregistrer mon mot de passe personnel</button>
      </form>
    `);
    document.getElementById('change-pw-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const pw1 = fd.get('new_password');
      const pw2 = fd.get('confirm_password');
      const pwErr = this.validatePasswordPolicy(pw1);
      if (pwErr) return showToast(pwErr, 'error');
      if (pw1 !== pw2) return showToast('Les deux mots de passe ne correspondent pas.', 'error');
      try {
        await API.request('/api/auth/change-password', {
          method: 'POST',
          body: JSON.stringify({
            current_password: fd.get('current_password') || null,
            new_password: pw1
          })
        });
        closeModal();
        await window.refreshSession();
        showToast('Mot de passe personnel enregistré ! Votre compte est sécurisé.', 'success');
        window.renderApp();
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
  },

  async openPaymentInstructionsModal() {
    openModal(`<div class="card-title">Chargement des coordonnées bancaires EquityBCDC...</div>`);
    try {
      const info = await API.request('/api/finance/payment-info');
      openModal(`
        <div class="card-header">
          <div>
            <div class="card-title">🏦 Instructions de Paiement FECODAS</div>
            <div class="card-subtitle">Virement Bancaire EquityBCDC ou Mobile Money RDC</div>
          </div>
          <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
        </div>
        <div style="background:#0A2463;color:#FFF;border-radius:12px;padding:14px;font-size:0.84rem;line-height:1.65;">
          <div style="color:#FDE68A;font-weight:800;">${esc(info.bank_name)}</div>
          <div><b>Titulaire :</b> ${esc(info.bank_holder)}</div>
          <div><b>Compte Courant (USD) :</b> <code>${esc(info.bank_account)}</code></div>
          <div><b>Code SWIFT :</b> <code>${esc(info.bank_swift)}</code></div>
          <div><b>Correspondant USD :</b> ${esc(info.bank_corresp_usd)}</div>
          <div><b>Correspondant EUR/GBP/CHF :</b> ${esc(info.bank_corresp_eur)}</div>
          <div style="margin-top:8px;border-top:1px solid rgba(255,255,255,0.2);padding-top:8px;">
            <b>Mobile Money RDC :</b> M-Pesa <code>${esc(info.mobile_money.mpesa)}</code> • Airtel <code>${esc(info.mobile_money.airtel_money)}</code> • Orange <code>${esc(info.mobile_money.orange_money)}</code>
          </div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px;">
          <a class="btn btn-gold btn-sm" href="${esc(info.rib_pdf_url || '/api/finance/rib/pdf')}" target="_blank">📄 Télécharger le RIB Officiel (PDF)</a>
          <a class="btn btn-outline btn-sm" href="${esc(info.bank_online_url || 'https://equitygroupholdings.com/cd')}" target="_blank" rel="noopener">🌐 Portail EquityBCDC</a>
        </div>
        <div class="alert" style="margin-top:10px;margin-bottom:0;font-size:0.78rem;">
          Après votre règlement, envoyez votre preuve à la Trésorerie FECODAS (<code>contact.fecodas@gmail.com</code>) : dès validation par l'Administrateur, votre licence officielle sera immédiatement débloquée.
        </div>
      `);
    } catch (err) {
      closeModal();
      showToast(err.message, 'error');
    }
  },

  // ---------------------------------------------------------------------------
  // 4. LICENSES (ATHLETES/DANCERS) & SERVICE CARDS (ADMIN/STAFF/DIRECTION) — DISSOCIATED TABS
  // ---------------------------------------------------------------------------
  async renderLicenses(container, activeTab = 'licenses') {
    const { user, profile, permissions, federation } = window.AppState.session;
    const isAthleteOnly = profile.profile_category === 'danseur' && user.role === 'danseur';
    const showServiceCardsTab = !isAthleteOnly && (
      permissions.can_manage_rights
      || permissions.can_validate_member_cards
      || permissions.can_validate_presidency_cards
    );
    const currentTab = (activeTab === 'rights' && showServiceCardsTab) ? 'rights' : 'licenses';

    container.innerHTML = `<div class="card">Chargement des dossiers &amp; validations...</div>`;
    try {
      if (currentTab === 'rights') {
        container.innerHTML = `
          <div class="tabs" id="unified-lic-tabs" style="margin-bottom:14px;">
            <button class="tab-btn" data-utab="licenses">🏅 Licences (Athlètes &amp; Danseurs)</button>
            <button class="tab-btn active" data-utab="rights">🪪 Cartes de Service (Admin, Staff &amp; Direction)</button>
          </div>
          <div id="unified-rights-slot"></div>
        `;
        container.querySelectorAll('#unified-lic-tabs .tab-btn').forEach((b) => {
          b.onclick = () => this.renderLicenses(container, b.dataset.utab);
        });
        return ViewsModules.renderServiceCardsAndRights(document.getElementById('unified-rights-slot'));
      }

      const apps = await API.request('/api/licenses');

      container.innerHTML = `
        ${showServiceCardsTab ? `
          <div class="tabs" id="unified-lic-tabs" style="margin-bottom:14px;">
            <button class="tab-btn active" data-utab="licenses">🏅 Licences (Athlètes &amp; Danseurs) — ${apps.length}</button>
            <button class="tab-btn" data-utab="rights">🪪 Cartes de Service (Admin, Staff &amp; Direction)</button>
          </div>
        ` : ''}
        ${!permissions.can_write ? `<div class="alert alert-warn">🔒 ${esc(t('read_only_notice'))}</div>` : ''}

        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">🏅 Licences Fédérales — Athlètes &amp; Danseurs (Validité 1 an)</div>
              <div class="card-subtitle">
                <b>1ère validation :</b> <b>Président, Vice-Président, Secrétaire Général (SG) ou Directeur Technique (DTN)</b> (+ Président de Ligue en province) → <b>2ème validation</b> → <b>Paiement</b> → <b>Envoi automatique de la Licence</b>
              </div>
            </div>
            ${isAthleteOnly && permissions.can_write ? `<button class="btn btn-gold" id="btn-new-license-app">+ Nouvelle demande de licence ${new Date().getFullYear()}</button>` : ''}
          </div>
          <div class="stepper">
            <div class="step-pill done"><b>0. Inscription / Demande</b><br/>Visible aussitôt dans la file + Alerte validateurs</div>
            <div class="step-pill active"><b>1. 1ère Validation</b><br/>Président / Vice-Président / SG / Directeur Technique (DTN)</div>
            <div class="step-pill"><b>2. 2ème Validation (Nationale)</b><br/>Président / Vice-Président / SG / DTN</div>
            <div class="step-pill"><b>3. Paiement &amp; Licence (1 an)</b><br/>Envoi via le canal choisi à l'inscription</div>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div class="card-title">Dossiers de demandes (${apps.length})</div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button class="btn btn-outline btn-sm" onclick="ViewsCore.renderLicenses(document.getElementById('page-content'))">Actualiser</button>
            </div>
          </div>

          ${apps.map((a) => {
            const step1Done = !!a.dt_validated_at;
            const step2Done = !!a.president_validated_at;
            const payDone = !!a.payment_confirmed_at || a.status === 'approved';
            const isStep1Pending = ['pending_step1', 'pending_coach', 'pending_dt'].includes(a.status);
            const isStep2Pending = ['pending_step2', 'pending_president', 'pending_sg'].includes(a.status);
            const isAwaitPay = a.status === 'awaiting_payment';
            return `
              <div style="border:1px solid var(--border);border-radius:12px;padding:16px;margin-bottom:12px;background:#FCFDFE;">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;">
                  <div>
                    <div style="font-weight:800;font-size:1rem;color:var(--navy);">
                      Dossier #${a.id} — ${esc(a.member_name)}
                      ${a.athlete_nickname ? `<span style="color:var(--royal);font-weight:700;"> « ${esc(a.athlete_nickname)} »</span>` : ''}
                      ${a.license_number ? `<span class="badge badge-green" style="margin-left:6px;">${esc(a.license_number)}</span>` : ''}
                    </div>
                    <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:4px;">
                      <span class="badge badge-navy">🏅 ${esc(a.license_scope_label || 'Nationale (FECODAS)')}</span>
                      <span class="badge badge-blue">📩 Réponse : ${a.response_channel === 'whatsapp' ? 'WhatsApp' : (a.response_channel === 'email' ? 'Email' : 'Email + WhatsApp')}</span>
                    </div>
                    <div style="font-size:0.82rem;color:var(--muted);margin-top:3px;">
                      ${esc(t('cat_' + a.member_category))} • Club : <b>${esc(a.member_club)}</b> • Disciplines : ${esc(a.member_disciplines.join(', ') || '—')} • Niveau : ${esc(a.member_level || '—')}
                    </div>
                    <div style="font-size:0.78rem;color:var(--muted);margin-top:2px;">
                      Contact : ${esc(a.member_email || '—')} / ${esc(a.member_phone || '—')} • Soumis le ${fmtDateTime(a.submitted_at)}
                    </div>
                  </div>
                  <div>${statusBadge(a.status)}</div>
                </div>

                <div class="stepper" style="margin-top:10px;">
                  <div class="step-pill ${step1Done ? 'done' : (isStep1Pending ? 'active' : (a.status === 'rejected' && !step1Done ? 'rejected' : ''))}">
                    <b>1ère Validation : Président / VP / SG / DTN</b><br/>
                    ${step1Done ? '✓ ' + fmtDateTime(a.dt_validated_at) : (a.status === 'rejected' && !step1Done ? '✗ Refusé' : 'En attente')}
                    ${a.dt_comment ? `<div style="margin-top:2px;font-style:italic;">"${esc(a.dt_comment)}"</div>` : ''}
                    ${a.rejection_reason && !step1Done ? `<div style="margin-top:2px;color:#991B1B;font-weight:700;">Motif : ${esc(a.rejection_reason)}</div>` : ''}
                  </div>
                  <div class="step-pill ${step2Done ? 'done' : (isStep2Pending ? 'active' : (a.status === 'rejected' && step1Done ? 'rejected' : ''))}">
                    <b>2ème Validation : Président / VP / SG / DTN</b><br/>
                    ${step2Done ? '✓ ' + fmtDateTime(a.president_validated_at) : (a.status === 'rejected' && step1Done ? '✗ Refusé' : 'En attente')}
                    ${a.president_comment ? `<div style="margin-top:2px;font-style:italic;">"${esc(a.president_comment)}"</div>` : ''}
                    ${a.rejection_reason && step1Done ? `<div style="margin-top:2px;color:#991B1B;font-weight:700;">Motif : ${esc(a.rejection_reason)}</div>` : ''}
                  </div>
                  <div class="step-pill ${payDone ? 'done' : (isAwaitPay ? 'active' : '')}">
                    <b>Étape 3 : Paiement &amp; Licence (1 an)</b><br/>
                    ${payDone ? '✓ Payé &amp; Licence émise (1 an)' : (isAwaitPay ? '💳 Mail/WA paiement envoyé (' + (a.license_fee_usd || 35) + '$)' : 'Après Étape 2')}
                  </div>
                </div>

                ${((permissions.can_validate_step1 && isStep1Pending) || (permissions.can_validate_step2 && isStep2Pending) || (permissions.can_confirm_payment && isAwaitPay)) ? `
                  <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;background:#F8FAFC;border:1.5px solid #CBD5E1;border-radius:10px;padding:10px 12px;margin-top:10px;">
                    <div style="font-weight:800;font-size:0.84rem;color:var(--navy);">
                      ⚖️ Validation :
                      <span style="font-weight:600;color:var(--muted);">
                        ${isStep1Pending ? '1ère validation requise (Président / VP / SG / DTN)' : (isStep2Pending ? '2ème validation nationale requise' : 'Confirmation du paiement')}
                      </span>
                    </div>
                    <div style="display:flex;gap:8px;flex-wrap:wrap;">
                      ${permissions.can_validate_step1 && isStep1Pending ? `
                        <button class="btn btn-success btn-sm" onclick="ViewsCore.openDecisionModal(${a.id}, 'validate-step1', '1ère Validation — Accepter la licence #${a.id} (${esc(a.member_name)})', 'approve')">✓ Accepter</button>
                        <button class="btn btn-danger btn-sm" onclick="ViewsCore.openDecisionModal(${a.id}, 'validate-step1', '1ère Validation — Refuser la licence #${a.id} (${esc(a.member_name)})', 'reject')">✗ Refuser (indiquer le motif)</button>
                      ` : ''}
                      ${permissions.can_validate_step2 && isStep2Pending ? `
                        <button class="btn btn-success btn-sm" onclick="ViewsCore.openDecisionModal(${a.id}, 'validate-step2', '2ème Validation — Accepter la licence #${a.id} (${esc(a.member_name)})', 'approve')">✓ Accepter</button>
                        <button class="btn btn-danger btn-sm" onclick="ViewsCore.openDecisionModal(${a.id}, 'validate-step2', '2ème Validation — Refuser la licence #${a.id} (${esc(a.member_name)})', 'reject')">✗ Refuser (indiquer le motif)</button>
                      ` : ''}
                      ${permissions.can_confirm_payment && isAwaitPay ? `
                        <button class="btn btn-success btn-sm" onclick="ViewsCore.openDecisionModal(${a.id}, 'confirm-payment', 'Confirmer Paiement & Émettre la Licence Officielle', 'approve')">✓ Confirmer Paiement &amp; Émettre Licence</button>
                        <button class="btn btn-danger btn-sm" onclick="ViewsCore.openDecisionModal(${a.id}, 'confirm-payment', 'Paiement non reçu / Refuser (${esc(a.member_name)})', 'reject')">✗ Refuser (motif)</button>
                      ` : ''}
                    </div>
                  </div>
                ` : ''}

                <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px;">
                  ${a.pdf_url ? `<a class="btn btn-success btn-sm" href="${API.downloadUrl(a.pdf_url)}" target="_blank">📄 Télécharger Licence PDF + QR</a>` : ''}
                  ${a.license_number ? `<a class="btn btn-outline btn-sm" href="#/verify/${encodeURIComponent(a.license_number)}">🔍 Vérifier QR</a>` : ''}
                  ${a.has_id_scan && ['president','vice_president','secretaire_general','secretaire_general_adjoint','directeur_technique','directeur_technique_adjoint'].includes(user.role)
                    ? `<a class="btn btn-outline btn-sm" href="${API.downloadUrl('/api/members/' + a.profile_id + '/id-document')}" target="_blank">🪪 Voir pièce ID chiffrée</a>` : ''}

                  ${permissions.can_invalidate_licenses && a.status === 'approved'
                    ? `<button class="btn btn-danger btn-sm" onclick="ViewsCore.invalidateLicense(${a.id})">✗ Invalider / Révoquer Licence</button>` : ''}

                  ${isAwaitPay && a.profile_id === profile.id
                    ? `<button class="btn btn-primary btn-sm" onclick="ViewsCore.openPaymentInstructionsModal()">🏦 Instructions Paiement (${a.license_fee_usd || 35}$)</button>` : ''}

                  ${a.step1_direct_link && isStep1Pending
                    ? `<a class="btn btn-outline btn-sm" href="${esc(a.step1_direct_link)}">🔗 Lien direct Étape 1</a>` : ''}
                  ${a.step2_direct_link && isStep2Pending
                    ? `<a class="btn btn-outline btn-sm" href="${esc(a.step2_direct_link)}">🔗 Lien direct Étape 2</a>` : ''}
                </div>
              </div>
            `;
          }).join('') || '<p class="card-subtitle">Aucune demande de licence enregistrée.</p>'}
        </div>
      `;

      const btnNew = document.getElementById('btn-new-license-app');
      container.querySelectorAll('#unified-lic-tabs .tab-btn').forEach((b) => {
        b.onclick = () => this.renderLicenses(container, b.dataset.utab);
      });
      if (btnNew) {
        btnNew.onclick = () => {
          openModal(`
            <div class="card-header">
              <div class="card-title">Soumettre une demande de licence</div>
              <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
            </div>
            <div class="alert">Réponse <b>instantanée</b> dès l'envoi ! Votre dossier passe ensuite en cascade : <b>1. Entraîneur / Coach → 2. Directeur Technique → 3. Président</b> (tous sont avertis immédiatement par Email/WhatsApp).</div>
            <form id="submit-lic-form">
              <div class="form-group">
                <label class="form-label">Type de licence demandée (cochez au moins une case) *</label>
                <div style="display:flex;flex-direction:column;gap:8px;background:#F8FAFC;border:1px solid var(--border);border-radius:10px;padding:12px;">
                  <label style="display:flex;align-items:center;gap:8px;font-weight:700;cursor:pointer;">
                    <input type="checkbox" name="request_national_license" ${profile.request_national_license !== false ? 'checked' : ''} />
                    <span>🇨🇩 Demande de Licence Nationale (FECODAS)</span>
                  </label>
                  <label style="display:flex;align-items:center;gap:8px;font-weight:700;cursor:pointer;">
                    <input type="checkbox" name="request_international_license" ${profile.request_international_license ? 'checked' : ''} />
                    <span>🌍 Demande de Licence Internationale (WDSF)</span>
                  </label>
                </div>
              </div>
              <div class="grid-2">
                <div class="form-group">
                  <label class="form-label">Saison</label>
                  <input class="form-control" type="number" name="season_year" value="${new Date().getFullYear()}" required />
                </div>
                <div class="form-group">
                  <label class="form-label">Recevoir la réponse via *</label>
                  <select class="form-control" name="response_channel">
                    <option value="both" ${(profile.notification_channel || 'both') === 'both' ? 'selected' : ''}>Email + WhatsApp</option>
                    <option value="whatsapp" ${profile.notification_channel === 'whatsapp' ? 'selected' : ''}>WhatsApp uniquement</option>
                    <option value="email" ${profile.notification_channel === 'email' ? 'selected' : ''}>Email uniquement</option>
                  </select>
                </div>
              </div>
              <div class="form-group">
                <label class="form-label">Note / précision pour le Directeur Technique (optionnel)</label>
                <textarea class="form-control" name="applicant_note" placeholder="Ex: Renouvellement saison, discipline principale..."></textarea>
              </div>
              <button class="btn btn-primary btn-block" type="submit">Envoyer ma demande</button>
            </form>
          `);
          document.getElementById('submit-lic-form').onsubmit = async (e) => {
            e.preventDefault();
            const fd = new FormData(e.target);
            const reqNat = fd.get('request_national_license') === 'on';
            const reqIntl = fd.get('request_international_license') === 'on';
            if (!reqNat && !reqIntl) {
              return showToast('Cochez au moins la licence nationale (FECODAS) ou internationale (WDSF).', 'error');
            }
            try {
              const res = await API.request('/api/licenses/apply', {
                method: 'POST',
                body: JSON.stringify({
                  season_year: parseInt(fd.get('season_year'), 10),
                  request_national_license: reqNat,
                  request_international_license: reqIntl,
                  response_channel: fd.get('response_channel'),
                  applicant_note: fd.get('applicant_note') || null
                })
              });
              await window.refreshSession();
              this.renderLicenses(container);
              openModal(`
                <div class="card-header">
                  <div class="card-title" style="color:var(--green);">✓ Demande de licence #${res.id} prise en compte !</div>
                  <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
                </div>
                <div class="alert alert-success" style="font-size:0.9rem;">
                  ${esc(res.instant_ack || 'Votre demande de licence a bien été enregistrée.')}
                </div>
                <div style="font-size:0.84rem;background:#F8FAFC;border:1px solid var(--border);border-radius:10px;padding:12px;margin-bottom:14px;">
                  <div><b>Portée :</b> ${esc(res.license_scope_label)}</div>
                  <div><b>Responsables alertés (Email &amp; WhatsApp) :</b> ${esc((res.notified_officials || []).join(', '))}</div>
                </div>
                <div style="display:flex;gap:8px;flex-wrap:wrap;">
                  ${res.ack_whatsapp_link ? `<a class="btn btn-success btn-sm" href="${esc(res.ack_whatsapp_link)}" target="_blank">💬 Ouvrir l'accusé WhatsApp</a>` : ''}
                  <button class="btn btn-primary btn-sm" onclick="closeModal()">Fermer</button>
                </div>
              `);
            } catch (err) {
              showToast(err.message, 'error');
            }
          };
        };
      }
    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  },

  async invalidateLicense(appId) {
    const reason = prompt('Motif d\'invalidation / révocation de cette licence :');
    if (reason === null) return;
    try {
      await API.request(`/api/licenses/${appId}/invalidate`, {
        method: 'POST',
        body: JSON.stringify({ comment: reason || 'Licence invalidée par l\'autorité fédérale.' })
      });
      showToast('Licence invalidée et membre notifié.', 'success');
      this.renderLicenses(document.getElementById('page-content'));
    } catch (err) {
      showToast(err.message, 'error');
    }
  },

  openDecisionModal(appId, endpoint, title, defaultDecision = 'approve', onDone = null) {
    const isRejectInit = defaultDecision === 'reject';
    openModal(`
      <div class="card-header">
        <div class="card-title">${esc(title)}</div>
        <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
      </div>
      <form id="val-dec-form">
        <div class="form-group">
          <label class="form-label">Décision de validation *</label>
          <select class="form-control" name="decision" id="val-dec-sel">
            <option value="approve" ${!isRejectInit ? 'selected' : ''}>✓ Accepter / Valider la demande</option>
            <option value="reject" ${isRejectInit ? 'selected' : ''}>✗ Refuser la demande (indiquer pourquoi)</option>
          </select>
        </div>
        <div class="form-group">
          <label class="form-label" id="val-comment-lbl">${isRejectInit ? 'Pourquoi la demande est-elle refusée ? * (obligatoire — envoyé au demandeur par Email/WhatsApp)' : 'Observation / Commentaire (optionnel, horodaté dans l\'audit)'}</label>
          <textarea class="form-control" name="comment" id="val-comment-in" ${isRejectInit ? 'required' : ''} placeholder="${isRejectInit ? 'Expliquez clairement la raison du refus pour aviser le demandeur...' : 'Observation technique ou administrative...'}"></textarea>
        </div>
        <button class="btn ${isRejectInit ? 'btn-danger' : 'btn-success'} btn-block" id="val-dec-submit" type="submit">
          ${isRejectInit ? '✗ Confirmer le refus &amp; Aviser le demandeur' : '✓ Accepter &amp; Valider'}
        </button>
      </form>
    `);
    const sel = document.getElementById('val-dec-sel');
    const lbl = document.getElementById('val-comment-lbl');
    const inp = document.getElementById('val-comment-in');
    const btn = document.getElementById('val-dec-submit');
    sel.onchange = () => {
      const rej = sel.value === 'reject';
      inp.required = rej;
      lbl.textContent = rej
        ? 'Raison / Motif du refus * (obligatoire — envoyé au demandeur par Email/WhatsApp)'
        : 'Commentaire / Observation (optionnel, horodaté dans l\'audit)';
      inp.placeholder = rej
        ? 'Expliquez clairement la raison du refus pour aviser le demandeur...'
        : 'Observation technique ou administrative...';
      btn.className = `btn ${rej ? 'btn-danger' : 'btn-success'} btn-block`;
      btn.textContent = rej ? '✗ Confirmer le refus & Aviser le demandeur' : '✓ Confirmer la validation';
    };
    document.getElementById('val-dec-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const decision = fd.get('decision');
      const comment = (fd.get('comment') || '').trim();
      if (decision === 'reject' && !comment) {
        return showToast('Veuillez indiquer la raison du refus pour aviser le demandeur.', 'error');
      }
      try {
        const res = await API.request(`/api/licenses/${appId}/${endpoint}`, {
          method: 'POST',
          body: JSON.stringify({ decision, comment: comment || null })
        });
        closeModal();
        showToast(
          decision === 'reject'
            ? 'Demande refusée et motif envoyé au demandeur (Email / WhatsApp).'
            : (res.license_number ? `Licence émise : ${res.license_number} !` : 'Validation enregistrée et notifications envoyées !'),
          'success'
        );
        if (typeof onDone === 'function') onDone();
        else if (window.AppState.currentRoute === 'messaging') ViewsModules.renderMessaging(document.getElementById('page-content'));
        else if (window.AppState.currentRoute === 'dashboard') this.renderDashboard(document.getElementById('page-content'));
        else this.renderLicenses(document.getElementById('page-content'));
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
  },

  // ---------------------------------------------------------------------------
  // 5. STANDALONE DIRECT EMAIL VALIDATION PAGE (#/direct-validate/<token>)
  // ---------------------------------------------------------------------------
  async renderDirectValidate(root, token) {
    root.innerHTML = `<div class="auth-wrapper"><div class="auth-card">Vérification du lien sécurisé...</div></div>`;
    try {
      const data = await API.request(`/api/licenses/direct-validate/${encodeURIComponent(token)}`);
      const a = data.application;
      const stageTitle = ['step2', 'president', 'sg'].includes(data.stage)
        ? 'Étape 2 — Confirmation Président / Vice-Président / SG'
        : 'Étape 1 — Validation DT / DT Adjoint / Coach National';

      root.innerHTML = `
        <div class="auth-wrapper">
          <div class="auth-card" style="max-width:580px;">
            <div class="auth-header">
              <img src="/static/icons/fecodas-logo.svg" alt="FECODAS" />
              <h1>${esc(stageTitle)}</h1>
              <p>Lien sécurisé envoyé à <b>${esc(data.target_email)}</b></p>
            </div>
            <div style="background:#F8FAFC;border:1px solid var(--border);border-radius:12px;padding:14px;margin-bottom:16px;">
              <div><b>Dossier :</b> #${a.id} • Saison ${a.season_year} • ${statusBadge(a.status)}</div>
              <div style="margin-top:6px;"><b>Type de licence :</b> <span class="badge badge-navy">${esc(a.license_scope_label || 'Nationale (FECODAS)')}</span> • <b>Réponse via :</b> ${esc(a.response_channel)}</div>
              <div style="margin-top:6px;"><b>Candidat :</b> ${esc(a.member_name)} ${a.athlete_nickname ? '« ' + esc(a.athlete_nickname) + ' »' : ''} (${esc(t('cat_' + a.member_category))})</div>
              <div><b>Club :</b> ${esc(a.member_club)}</div>
              <div><b>Disciplines :</b> ${esc(a.member_disciplines.join(', ') || '—')}</div>
              <div><b>Niveau :</b> ${esc(a.member_level || '—')}</div>
              ${a.dt_comment ? `<div style="margin-top:6px;color:var(--green);"><b>Avis Directeur Technique :</b> ${esc(a.dt_comment)}</div>` : ''}
            </div>

            ${(['step2', 'president', 'sg'].includes(data.stage) && ['pending_step2', 'pending_president', 'pending_sg'].includes(a.status)) || (['step1', 'dt', 'coach'].includes(data.stage) && ['pending_step1', 'pending_dt', 'pending_coach'].includes(a.status)) ? `
              <form id="direct-val-form">
                <div class="form-group">
                  <label class="form-label">Commentaire de validation</label>
                  <textarea class="form-control" name="comment" placeholder="Optionnel..."></textarea>
                </div>
                <div class="grid-2">
                  <button class="btn btn-success" type="submit" data-dec="approve">✓ Approuver ${data.stage === 'president' ? '&amp; Émettre Licence' : ''}</button>
                  <button class="btn btn-danger" type="submit" data-dec="reject">✗ Refuser</button>
                </div>
              </form>
            ` : `
              <div class="alert alert-success">
                Ce dossier a déjà été traité (Statut : <b>${esc(a.status)}</b> ${a.license_number ? '— Licence N° ' + esc(a.license_number) : ''}).
              </div>
            `}
            <div style="text-align:center;margin-top:16px;">
              <a href="#/dashboard" class="btn btn-outline btn-sm">Retour au portail FECODAS</a>
            </div>
          </div>
        </div>
      `;

      const form = document.getElementById('direct-val-form');
      if (form) {
        let chosen = 'approve';
        form.querySelectorAll('button[data-dec]').forEach((b) => {
          b.onclick = () => { chosen = b.dataset.dec; };
        });
        form.onsubmit = async (e) => {
          e.preventDefault();
          const fd = new FormData(form);
          try {
            const res = await API.request(`/api/licenses/direct-validate/${encodeURIComponent(token)}`, {
              method: 'POST',
              body: JSON.stringify({ decision: chosen, comment: fd.get('comment') || null })
            });
            showToast(res.license_number ? `Licence officielle émise : ${res.license_number}` : 'Décision enregistrée !', 'success');
            this.renderDirectValidate(root, token);
          } catch (err) {
            showToast(err.message, 'error');
          }
        };
      }
    } catch (err) {
      root.innerHTML = `
        <div class="auth-wrapper">
          <div class="auth-card">
            <div class="alert alert-danger">${esc(err.message)}</div>
            <a href="#/login" class="btn btn-primary btn-block">Aller à la connexion</a>
          </div>
        </div>
      `;
    }
  },

  // ---------------------------------------------------------------------------
  // 6. PUBLIC QR LICENSE VERIFICATION PAGE (#/verify/<license_number>)
  // ---------------------------------------------------------------------------
  async renderPublicVerify(root, licenseNumber) {
    root.innerHTML = `<div class="auth-wrapper"><div class="auth-card">Vérification officielle FECODAS...</div></div>`;
    try {
      const info = await API.request(`/api/licenses/verify/${encodeURIComponent(licenseNumber)}`);
      const isSvcVerify = info.document_kind === 'service_card';
      root.innerHTML = `
        <div class="auth-wrapper">
          <div class="auth-card" style="max-width:520px;">
            <div class="auth-header">
              <img src="/static/icons/fecodas-logo.svg" alt="FECODAS" />
              <div style="font-size:0.72rem;font-weight:800;color:var(--navy);letter-spacing:0.4px;margin-top:4px;">${esc(info.country_header || 'RÉPUBLIQUE DÉMOCRATIQUE DU CONGO')}</div>
              <div style="font-size:0.68rem;font-weight:700;color:var(--muted);">${esc(info.ministry_header || 'MINISTÈRE DES SPORTS ET LOISIRS')}</div>
              <h1>${isSvcVerify ? '🪪 Vérification — Carte de Service' : '🏅 Vérification — Licence Athlète'}</h1>
              <p>Registre National FECODAS • Affilié WDSF</p>
            </div>
            ${info.valid ? `
              <div class="alert alert-success" style="text-align:center;font-weight:800;font-size:1rem;">
                ✓ ${isSvcVerify ? 'CARTE DE SERVICE OFFICIELLE AUTHENTIQUE &amp; ACTIVE' : 'LICENCE FÉDÉRALE ATHLÈTE AUTHENTIQUE &amp; ACTIVE'}
              </div>
              <div style="display:flex;gap:14px;align-items:center;margin-bottom:14px;">
                ${info.photo_url ? `<img src="${esc(info.photo_url)}" class="avatar" />` : `<div class="avatar">FC</div>`}
                <div>
                  <div style="font-size:1.15rem;font-weight:800;color:var(--navy);">
                    ${esc(info.full_name)} ${info.athlete_nickname ? `<span style="color:var(--royal);font-size:0.9rem;">« ${esc(info.athlete_nickname)} »</span>` : ''}
                  </div>
                  <div style="font-weight:800;color:var(--green);">${esc(info.license_number)}</div>
                  ${!info.is_direction_national && info.club ? `<div style="font-size:0.82rem;color:var(--muted);">${esc(info.club)}${info.league_name ? ' • ' + esc(info.league_name) : ''}</div>` : `<div style="font-size:0.82rem;color:var(--muted);">Direction Nationale FECODAS</div>`}
                </div>
              </div>
              <div style="font-size:0.88rem;line-height:1.8;background:#F8FAFC;padding:12px;border-radius:10px;">
                <div><b>Catégorie :</b> ${esc(t('cat_' + info.category))}</div>
                ${info.function ? `<div><b>Fonction :</b> ${esc(info.function)}</div>` : ''}
                ${!info.is_direction_national && info.league_name ? `<div><b>Ligue :</b> ${esc(info.league_name)}</div>` : ''}
                ${!info.is_direction_national && info.disciplines && info.disciplines.length ? `<div><b>Disciplines :</b> ${esc(info.disciplines.join(', '))}</div>` : ''}
                ${!info.is_direction_national && info.level ? `<div><b>Niveau :</b> ${esc(info.level)}</div>` : ''}
                ${info.wdsf_license_id ? `<div><b>ID WDSF :</b> ${esc(info.wdsf_license_id)}</div>` : ''}
                <div><b>Nationalité :</b> ${esc(info.nationality || '—')}</div>
                ${!info.no_expiry && info.valid_until ? `<div><b>Validité (1 an) :</b> jusqu'au ${fmtDate(info.valid_until)}</div>` : ''}
              </div>
            ` : `
              <div class="alert alert-danger" style="text-align:center;font-weight:700;">
                ✗ LICENCE NON VALIDE OU INTROUVABLE (${esc(info.license_number)})
              </div>
              <p style="font-size:0.86rem;color:var(--muted);text-align:center;">${esc(info.message || 'Cette licence est expirée ou ne figure pas dans le registre officiel FECODAS.')}</p>
            `}
            <div style="margin-top:16px;text-align:center;">
              <a href="#/dashboard" class="btn btn-primary btn-sm">Ouvrir le portail FECODAS</a>
              <div style="margin-top:10px;font-size:0.76rem;color:var(--muted);">
                Contact officiel FECODAS : <a href="mailto:contact.fecodas@gmail.com" style="color:var(--navy);font-weight:700;">contact.fecodas@gmail.com</a>
              </div>
            </div>
          </div>
        </div>
      `;
    } catch (err) {
      root.innerHTML = `<div class="auth-wrapper"><div class="auth-card"><div class="alert alert-danger">${esc(err.message)}</div></div></div>`;
    }
  },

  // ---------------------------------------------------------------------------
  // 7. MOBILE DIGITAL LICENSE & MEMBER CARD WALLET (Offline-ready + PNG Gallery + PDF + QR)
  // ---------------------------------------------------------------------------
  async renderMobileCard(container) {
    container.innerHTML = `<div class="card">Chargement de votre carte mobile FECODAS...</div>`;
    let card = null;
    let fromCache = false;
    try {
      card = await API.request('/api/licenses/my-card');
      localStorage.setItem('fecodas_offline_card', JSON.stringify(card));
    } catch (err) {
      const cached = localStorage.getItem('fecodas_offline_card');
      if (cached) {
        card = JSON.parse(cached);
        fromCache = true;
      } else {
        container.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
        return;
      }
    }

    const isOfficial = card.document_kind === 'service_card' || card.card_type === 'official_member';
    const isDirectionNational = !!card.is_direction_national || card.category === 'direction';
    const noExpiry = !!card.no_expiry || ['president', 'vice_president', 'secretaire_general'].includes(card.role);
    const canDownload = card.can_download_license !== false && card.card_visible !== false;
    const isPaymentLocked = !!card.payment_required;
    const stageLabel = card.card_validation_stage_label || 'En cours de validation';
    const countryHeader = card.country_header || 'RÉPUBLIQUE DÉMOCRATIQUE DU CONGO';
    const ministryHeader = card.ministry_header || 'MINISTÈRE DES SPORTS ET LOISIRS';
    const cleanFunction = (card.function || card.sub_category || t('role_' + card.role))
      .replace(/\(Compte Privilégié\)/gi, '').replace(/Compte Privilégié/gi, '').trim();
    const titleLabel = isOfficial ? '🪪 CARTE DE SERVICE OFFICIELLE' : '🏅 LICENCE FÉDÉRALE ATHLÈTE';
    const subtitleLabel = isOfficial ? 'Administration • Staff • Direction FECODAS' : 'Athlète / Danseur • FECODAS — Affiliée WDSF';
    const codeLabel = isOfficial ? 'Matricule de Service' : 'N° Licence FECODAS';
    const barHeading = card.oblique_bar_text || (isOfficial ? 'EN COURS' : 'DEMANDE EN COURS');
    const barSub = isOfficial ? 'Carte de Service en attente de validation hiérarchique' : 'Paiement des frais de licence en attente';
    const cardBgStyle = isOfficial
      ? 'background:linear-gradient(135deg,#061742 0%,#0A2463 60%,#1E293B 100%);border:2.5px solid #E8A317;'
      : 'background:linear-gradient(135deg,#0F2B6B 0%,#1D4ED8 55%,#0F766E 100%);border:2.5px solid #38BDF8;';

    container.innerHTML = `
      ${fromCache ? `<div class="alert alert-warn">📴 Mode hors-ligne : affichage de votre document enregistré en mémoire locale du téléphone.</div>` : ''}
      ${!canDownload ? `
        <div class="alert alert-danger" style="max-width:460px;margin:0 auto 14px;">
          <b>🔒 ${isPaymentLocked ? 'Licence Athlète hachurée — Demande en cours (Paiement requis)' : 'Carte de Service hachurée — En cours de validation'}</b><br/>
          ${isPaymentLocked
            ? 'Tant que les frais ne sont pas réglés, votre Licence reste hachurée avec barre oblique (<b>DEMANDE EN COURS</b>). Après confirmation du paiement, vous la recevrez automatiquement via le moyen de contact fourni lors de votre inscription.'
            : `<b>Statut actuel :</b> ${esc(stageLabel)}.<br/>Votre <b>Carte de Service</b> (Administration / Staff / Direction) doit être validée par la hiérarchie (<b>Président, Vice-Président, SG ou DTN</b>).`}
        </div>
      ` : ''}

      <div style="max-width:460px;margin:0 auto;">
        <div class="license-visual" id="mobile-wallet-card" style="padding:20px;box-shadow:var(--shadow-lg);position:relative;overflow:hidden;${cardBgStyle}">
          ${!canDownload ? `
            <div style="position:absolute;inset:0;background:repeating-linear-gradient(-45deg,rgba(255,255,255,0.07) 0px,rgba(255,255,255,0.07) 9px,rgba(153,27,27,0.24) 9px,rgba(153,27,27,0.24) 18px);z-index:11;pointer-events:none;"></div>
            <div style="position:absolute;top:50%;left:-24%;right:-24%;transform:translateY(-50%) rotate(-22deg);padding:12px 14px;background:linear-gradient(90deg,rgba(153,27,27,0.97),rgba(214,40,57,0.98),rgba(153,27,27,0.97));border-top:3px solid #FDE68A;border-bottom:3px solid #FDE68A;text-align:center;z-index:13;box-shadow:0 6px 26px rgba(0,0,0,0.6);pointer-events:none;">
              <div style="color:#FFFFFF;font-weight:900;font-size:1.1rem;letter-spacing:3px;text-transform:uppercase;">${esc(barHeading)}</div>
              <div style="color:#FDE68A;font-weight:700;font-size:0.7rem;margin-top:3px;">${esc(barSub)}</div>
            </div>
          ` : ''}
          <div style="text-align:center;border-bottom:1px solid rgba(255,255,255,0.22);padding-bottom:8px;margin-bottom:10px;">
            <div style="font-size:0.7rem;color:#FDE68A;font-weight:800;letter-spacing:0.7px;">${esc(countryHeader)}</div>
            <div style="font-size:0.66rem;color:#FFFFFF;font-weight:700;letter-spacing:0.5px;margin-top:1px;">${esc(ministryHeader)}</div>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid rgba(255,255,255,0.16);padding-bottom:10px;margin-bottom:14px;">
            <div style="display:flex;align-items:center;gap:10px;">
              <img src="/static/icons/fecodas-logo.svg" style="width:36px;height:36px;border-radius:8px;" alt="FECODAS" />
              <div>
                <div style="font-size:0.72rem;color:${isOfficial ? '#FDE68A' : '#7DD3FC'};font-weight:800;letter-spacing:0.6px;">${titleLabel}</div>
                <div style="font-size:0.68rem;color:#CBD5E1;">${subtitleLabel}</div>
              </div>
            </div>
            <span class="badge ${canDownload ? 'badge-green' : 'badge-gold'}">
              ${canDownload ? '✓ ACTIVE' : (isPaymentLocked ? '⏳ DEMANDE EN COURS' : '⏳ EN COURS')}
            </span>
          </div>

          <div style="display:flex;gap:14px;align-items:center;${!canDownload ? 'opacity:0.55;filter:blur(0.6px);' : ''}">
            ${card.photo_url
              ? `<img src="${esc(card.photo_url)}" class="avatar" style="width:86px;height:96px;" alt="Photo" />`
              : `<div class="avatar" style="width:86px;height:96px;">${esc(card.full_name.slice(0, 2).toUpperCase())}</div>`}
            <div style="min-width:0;">
              <div style="font-size:1.15rem;font-weight:800;line-height:1.2;">${esc(card.full_name)}</div>
              ${card.athlete_nickname ? `<div style="color:#FDE68A;font-weight:700;font-size:0.9rem;margin-top:2px;">« ${esc(card.athlete_nickname)} »</div>` : ''}
              <div style="font-size:0.78rem;color:#CBD5E1;margin-top:4px;">${esc(t('cat_' + card.category))}</div>
              <div style="font-size:0.82rem;color:#FDE68A;font-weight:700;margin-top:3px;">Fonction : ${esc(cleanFunction)}</div>
            </div>
          </div>

          <div style="background:rgba(255,255,255,0.1);border-radius:10px;padding:10px 12px;margin-top:14px;${!canDownload ? 'opacity:0.55;' : ''}">
            <div style="font-size:0.7rem;color:#CBD5E1;text-transform:uppercase;">${codeLabel}</div>
            <div class="license-num" style="font-size:1.08rem;word-break:break-all;">${esc(canDownload ? card.card_code : (isPaymentLocked ? 'DEMANDE EN COURS' : 'EN COURS'))}</div>
            ${card.official_matricule && card.license_number ? `<div style="font-size:0.76rem;color:#FDE68A;">Matricule : ${esc(card.official_matricule)}</div>` : ''}
            ${card.wdsf_license_id ? `<div style="font-size:0.76rem;color:#E2E8F0;">ID WDSF : ${esc(card.wdsf_license_id)}</div>` : ''}
          </div>

          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;margin-top:14px;${!canDownload ? 'opacity:0.55;' : ''}">
            <div style="font-size:0.78rem;color:#E2E8F0;line-height:1.65;flex:1;min-width:0;">
              ${isDirectionNational ? `
                <div><b>Instance :</b> Direction Nationale FECODAS</div>
              ` : `
                ${card.league_name ? `<div><b>Ligue :</b> ${esc(card.league_name)}</div>` : ''}
                ${card.club ? `<div><b>Club :</b> ${esc(card.club)}</div>` : ''}
                ${card.city ? `<div><b>Ville :</b> ${esc(card.city)}</div>` : ''}
                ${(card.disciplines && card.disciplines.length) ? `<div><b>Disciplines :</b> ${esc(card.disciplines.join(', '))}</div>` : ''}
              `}
              ${!noExpiry && card.valid_until && canDownload ? `<div><b>Validité (1 an) :</b> jusqu'au ${fmtDate(card.valid_until)}</div>` : ''}
              ${isOfficial && !isDirectionNational ? `<div><b>Validation :</b> ${canDownload ? '✓ Validée Hiérarchie' : esc(stageLabel)}</div>` : ''}
            </div>
            <div style="display:flex;align-items:center;gap:8px;flex-shrink:0;">
              <img src="/static/icons/fecodas-stamp-light.png" alt="Cachet Officiel FECODAS" style="width:78px;height:78px;object-fit:contain;opacity:${canDownload ? '0.92' : '0.3'};filter:drop-shadow(0 2px 4px rgba(0,0,0,0.35));" />
              ${canDownload && card.qr_data_uri ? `
                <div style="background:#FFF;padding:6px;border-radius:10px;text-align:center;">
                  <img id="mobile-card-qr" src="${card.qr_data_uri}" style="width:88px;height:88px;display:block;" alt="QR Code" />
                  <div style="color:var(--navy);font-size:0.6rem;font-weight:800;margin-top:2px;">SCANNER QR</div>
                </div>
              ` : `
                <div style="background:rgba(255,255,255,0.12);border:1px dashed #FDE68A;padding:12px 10px;border-radius:10px;text-align:center;width:96px;">
                  <div style="font-size:1.3rem;">🔒</div>
                  <div style="color:#FDE68A;font-size:0.6rem;font-weight:800;margin-top:4px;">${isPaymentLocked ? 'QR BLOQUÉ<br/>AVANT PAIEMENT' : 'EN COURS DE<br/>VALIDATION'}</div>
                </div>
              `}
            </div>
          </div>
        </div>

        <div class="card" style="margin-top:14px;">
          ${canDownload ? `
            <div class="card-title" style="margin-bottom:8px;">${isOfficial ? 'Emporter votre Carte de Service sur votre téléphone' : 'Emporter votre Licence Athlète sur votre téléphone'}</div>
            <div class="card-subtitle" style="margin-bottom:12px;">
              ${isOfficial ? 'Votre Carte de Service Officielle' : 'Votre Licence Fédérale Athlète'} est sauvegardée en mémoire hors-ligne. Vous pouvez aussi l'enregistrer dans votre galerie photo ou en PDF :
            </div>
            <div style="display:flex;flex-direction:column;gap:8px;">
              <button class="btn btn-primary btn-block" id="btn-save-card-png" type="button">📸 ${isOfficial ? 'Enregistrer la Carte de Service en Image (PNG)' : 'Enregistrer la Licence en Image (PNG)'}</button>
              <a class="btn btn-gold btn-block" href="${API.downloadUrl(card.pdf_url)}" target="_blank">📄 ${isOfficial ? 'Télécharger Ma Carte de Service Officielle (PDF)' : 'Télécharger Ma Licence Officielle (PDF)'}</a>
              <a class="btn btn-outline btn-block" href="#/verify/${encodeURIComponent(card.card_code)}">🔍 Ouvrir la page publique de vérification QR</a>
            </div>
            <div class="alert" style="margin-top:12px;margin-bottom:0;font-size:0.78rem;">
              <b>Astuce Smartphone (Android / iPhone) :</b> Ajoutez ce site sur l'écran d'accueil de votre téléphone (<i>Installer l'application</i> dans Chrome ou <i>Partager → Sur l'écran d'accueil</i> dans Safari) pour ouvrir votre carte FECODAS en 1 clic même sans connexion internet !
            </div>
          ` : `
            <div class="card-title" style="margin-bottom:8px;">🔒 ${isPaymentLocked ? 'Finalisez votre paiement pour débloquer votre licence' : 'Carte de Service en cours de validation'}</div>
            <div class="card-subtitle" style="margin-bottom:12px;">
              ${isPaymentLocked
                ? 'Une fois votre demande validée et votre paiement confirmé (virement bancaire EquityBCDC ou Mobile Money), votre licence officielle vous sera envoyée via le moyen fourni lors de votre inscription et le téléchargement PDF / Image sera immédiatement activé.'
                : `Étape actuelle : <b>${esc(stageLabel)}</b>. Votre Carte de Service officielle deviendra visible et téléchargeable dès la validation par la hiérarchie (Président, Vice-Président, SG ou DTN).`}
            </div>
            <div style="display:flex;flex-direction:column;gap:8px;">
              ${isPaymentLocked
                ? `<button class="btn btn-gold btn-block" type="button" onclick="ViewsCore.openPaymentInstructionsModal()">🏦 Voir les instructions de paiement (RIB EquityBCDC / Mobile Money)</button>
                   <button class="btn btn-outline btn-block" type="button" onclick="navigate('licenses')">🏅 Suivre ma demande de licence</button>`
                : `<button class="btn btn-primary btn-block" type="button" onclick="ViewsCore.renderMobileCard(document.getElementById('page-content'))">🔄 Actualiser le statut de validation</button>`}
            </div>
          `}
        </div>
      </div>
    `;

    // Client-side Canvas PNG generator to save card directly to phone photo gallery (ONLY when payment cleared)
    const btnSavePng = document.getElementById('btn-save-card-png');
    if (btnSavePng) btnSavePng.onclick = () => {
      const c = document.createElement('canvas');
      c.width = 960;
      c.height = 640;
      const ctx = c.getContext('2d');

      const grad = ctx.createLinearGradient(0, 0, 960, 640);
      if (isOfficial) {
        grad.addColorStop(0, '#061742');
        grad.addColorStop(0.65, '#0A2463');
        grad.addColorStop(1, '#1E293B');
      } else {
        grad.addColorStop(0, '#0F2B6B');
        grad.addColorStop(0.55, '#1D4ED8');
        grad.addColorStop(1, '#0F766E');
      }
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, 960, 640);

      // Distinct top trim: Gold + Red for Service Card vs Teal + Gold for Athlete License
      ctx.fillStyle = isOfficial ? '#E8A317' : '#0D9488';
      ctx.fillRect(0, 0, 960, 14);
      ctx.fillStyle = isOfficial ? '#D62839' : '#E8A317';
      ctx.fillRect(0, 14, 960, 6);

      // Official DRC & Ministry Header
      ctx.fillStyle = '#FDE68A';
      ctx.font = 'bold 20px Arial';
      ctx.fillText(countryHeader, 44, 52);
      ctx.fillStyle = '#FFFFFF';
      ctx.font = 'bold 17px Arial';
      ctx.fillText(ministryHeader, 44, 76);

      ctx.fillStyle = isOfficial ? '#FDE68A' : '#7DD3FC';
      ctx.font = 'bold 23px Arial';
      ctx.fillText(isOfficial ? 'CARTE DE SERVICE OFFICIELLE' : 'LICENCE FÉDÉRALE ATHLÈTE', 44, 114);
      ctx.fillStyle = '#CBD5E1';
      ctx.font = '17px Arial';
      ctx.fillText(isOfficial ? 'Administration • Staff • Direction — FECODAS' : 'Athlète / Danseur — FECODAS (Affiliée WDSF)', 44, 140);

      ctx.fillStyle = '#FFFFFF';
      ctx.font = 'bold 38px Arial';
      ctx.fillText(card.full_name.toUpperCase(), 44, 200);
      if (card.athlete_nickname) {
        ctx.fillStyle = '#FDE68A';
        ctx.font = 'bold 24px Arial';
        ctx.fillText(`« ${card.athlete_nickname} »`, 44, 232);
      }

      ctx.fillStyle = 'rgba(255,255,255,0.12)';
      ctx.fillRect(44, 254, 600, 90);
      ctx.fillStyle = '#CBD5E1';
      ctx.font = 'bold 16px Arial';
      ctx.fillText(codeLabel.toUpperCase(), 62, 282);
      ctx.fillStyle = '#FDE68A';
      ctx.font = 'bold 28px Arial';
      ctx.fillText(card.card_code, 62, 322);

      ctx.fillStyle = '#FFFFFF';
      ctx.font = '20px Arial';
      const lines = [
        `Catégorie : ${t('cat_' + card.category)}`,
        `Fonction : ${cleanFunction}`
      ];
      if (isDirectionNational) {
        lines.push('Instance : Direction Nationale FECODAS');
      } else {
        if (card.league_name) lines.push(`Ligue : ${card.league_name}`);
        if (card.club) lines.push(`Club : ${card.club}`);
        if (card.city) lines.push(`Ville : ${card.city}`);
        if (card.disciplines && card.disciplines.length) {
          lines.push(`Disciplines : ${card.disciplines.join(', ')}`);
        }
      }
      if (!noExpiry && card.valid_until) {
        lines.push(`Validité (1 an) : jusqu'au ${fmtDate(card.valid_until)}`);
      }
      lines.forEach((ln, idx) => ctx.fillText(ln.slice(0, 58), 44, 386 + idx * 34));

      ctx.fillStyle = '#94A3B8';
      ctx.font = '15px Arial';
      ctx.fillText('Contact officiel : contact.fecodas@gmail.com  •  Vérification QR officielle FECODAS', 44, 612);

      // Draw QR code + Official FECODAS Stamp
      const finishDownload = () => {
        const link = document.createElement('a');
        const prefix = isOfficial ? 'Carte_Service_FECODAS_' : 'Licence_FECODAS_';
        link.download = `${prefix}${card.card_code.replace(/\//g, '_')}.png`;
        link.href = c.toDataURL('image/png');
        link.click();
        showToast(isOfficial ? 'Carte de Service enregistrée en PNG !' : 'Licence Athlète enregistrée en PNG !', 'success');
      };
      const qrImg = new Image();
      qrImg.onload = () => {
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(706, 254, 210, 240);
        ctx.drawImage(qrImg, 721, 266, 180, 180);
        ctx.fillStyle = '#0A2463';
        ctx.font = 'bold 15px Arial';
        ctx.fillText('SCANNER POUR VÉRIFIER', 718, 476);

        const stampImg = new Image();
        stampImg.onload = () => {
          ctx.save();
          ctx.globalAlpha = 0.92;
          ctx.drawImage(stampImg, 730, 42, 175, 175);
          ctx.restore();
          finishDownload();
        };
        stampImg.onerror = finishDownload;
        stampImg.src = '/static/icons/fecodas-stamp-light.png';
      };
      qrImg.src = card.qr_data_uri;
    };
  }
};
