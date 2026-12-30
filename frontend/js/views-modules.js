// Module Views: Events & WDSF Calendar, Payments & Accounting, Members & RBAC, Bulk Messaging & Outbox, Admin & Audit

window.ViewsModules = {
  _calMonth: new Date().getMonth(),
  _calYear: new Date().getFullYear(),
  _calViewMode: 'list', // list | grid

  // ---------------------------------------------------------------------------
  // 1. EVENTS, COMPETITIONS & WDSF CALENDAR
  // ---------------------------------------------------------------------------
  async renderEvents(container, isPublic = false) {
    const permissions = isPublic ? {} : window.AppState.session.permissions;
    container.innerHTML = `<div class="card">Chargement du calendrier FECODAS &amp; WDSF...</div>`;
    try {
      const events = await API.request(isPublic ? '/api/events/public' : '/api/events');
      const publicCalUrl = `${window.location.origin}/#/public-calendar`;
      const fed = (!isPublic && window.AppState.session && window.AppState.session.federation) || {};
      const wdsfInfoUrl = fed.wdsf_info_url || 'https://www.worlddancesport.org/';
      const wdsfCalUrl = fed.wdsf_calendar_url || 'https://www.worlddancesport.org/Calendar/Competition';

      container.innerHTML = `
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Calendrier Officiel FECODAS &amp; WDSF</div>
              <div class="card-subtitle">Compétitions, présélections nationales, stages et circuit international WDSF</div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <a class="btn btn-primary btn-sm" href="${esc(wdsfInfoUrl)}" target="_blank" rel="noopener">🌐 Infos WDSF</a>
              <a class="btn btn-gold btn-sm" href="${esc(wdsfCalUrl)}" target="_blank" rel="noopener">🗓️ Calendrier Officiel WDSF</a>
              <button class="btn btn-outline btn-sm" id="btn-toggle-calview">
                ${this._calViewMode === 'list' ? '📅 Vue Mensuelle' : '📋 Vue Liste'}
              </button>
              <a class="btn btn-outline btn-sm" href="/api/events/export/pdf" target="_blank">📄 PDF</a>
              <a class="btn btn-outline btn-sm" href="/api/events/export/ical" target="_blank">📆 iCal (.ics)</a>
              <button class="btn btn-outline btn-sm" id="btn-copy-pubcal">🔗 Lien public</button>
              ${permissions.can_manage_events ? `
                <button class="btn btn-royal btn-sm" id="btn-sync-wdsf">🔄 Sync WDSF</button>
                <button class="btn btn-success btn-sm" id="btn-create-event">+ Nouvel événement</button>
              ` : ''}
            </div>
          </div>

          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px;">
            <select class="form-control" id="ev-filter-source" style="max-width:210px;">
              <option value="">Toutes sources (FECODAS + WDSF)</option>
              <option value="FECODAS">National (FECODAS)</option>
              <option value="WDSF">International (WDSF)</option>
            </select>
            <input class="form-control" id="ev-search" placeholder="Rechercher par titre, ville, discipline..." style="max-width:300px;" />
          </div>

          <div id="events-display-area"></div>
        </div>
      `;

      const renderArea = () => {
        const src = document.getElementById('ev-filter-source').value;
        const q = document.getElementById('ev-search').value.trim().toLowerCase();
        const filtered = events.filter((e) => {
          if (src && e.source !== src) return false;
          if (q && !`${e.title} ${e.location} ${e.disciplines_text || ''} ${e.country}`.toLowerCase().includes(q)) return false;
          return true;
        });

        const area = document.getElementById('events-display-area');
        if (this._calViewMode === 'grid') {
          area.innerHTML = this._buildMonthGrid(filtered);
          return;
        }

        area.innerHTML = filtered.map((ev) => `
          <div style="border:1px solid var(--border);border-radius:12px;padding:16px;margin-bottom:12px;">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;">
              <div>
                <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:4px;">
                  <span class="badge ${ev.source === 'WDSF' ? 'badge-gold' : 'badge-navy'}">${esc(ev.source)}</span>
                  <span class="badge badge-blue">${esc(ev.event_type)}</span>
                  <span class="badge badge-gray">${ev.fee_amount > 0 ? ev.fee_amount + ' ' + ev.currency : 'Gratuit'}</span>
                </div>
                <div style="font-size:1.05rem;font-weight:800;color:var(--navy);">${esc(ev.title)}</div>
                <div style="font-size:0.84rem;color:var(--text);margin-top:4px;">
                  📅 <b>${fmtDate(ev.start_date)}</b>${ev.end_date ? ' → ' + fmtDate(ev.end_date) : ''} • 📍 ${esc(ev.location)} (${esc(ev.country)})
                </div>
                <div style="font-size:0.8rem;color:var(--muted);margin-top:3px;">
                  Disciplines : ${esc(ev.disciplines_text || 'Toutes')} • Inscrits : <b>${ev.registrations_count}</b>${ev.max_participants ? '/' + ev.max_participants : ''}
                </div>
                ${ev.description ? `<p style="font-size:0.84rem;color:#334155;margin-top:6px;">${esc(ev.description)}</p>` : ''}
              </div>
              <div style="display:flex;flex-direction:column;gap:6px;align-items:flex-end;">
                ${!isPublic ? (
                  ev.my_registration
                    ? `<div>${statusBadge(ev.my_registration.status)}</div><div style="font-size:0.75rem;color:var(--muted);">${esc(ev.my_registration.discipline_name || '')}</div>`
                    : (permissions.can_write ? `<button class="btn btn-primary btn-sm" onclick="ViewsModules.openRegisterEventModal(${ev.id}, '${esc(ev.title)}', '${esc(fmtDate(ev.start_date))}')">S'inscrire à cette compétition</button>` : '')
                ) : ''}
                ${!isPublic && permissions.can_validate_competitions
                  ? `<button class="btn btn-outline btn-sm" onclick="ViewsModules.openEventRegistrationsModal(${ev.id}, '${esc(ev.title)}')">✓ Valider / Gérer les inscrits (${ev.registrations_count})</button>` : ''}
              </div>
            </div>
          </div>
        `).join('') || '<p class="card-subtitle">Aucun événement trouvé.</p>';
      };

      document.getElementById('ev-filter-source').onchange = renderArea;
      document.getElementById('ev-search').oninput = renderArea;
      document.getElementById('btn-toggle-calview').onclick = () => {
        this._calViewMode = this._calViewMode === 'list' ? 'grid' : 'list';
        this.renderEvents(container, isPublic);
      };
      document.getElementById('btn-copy-pubcal').onclick = () => {
        navigator.clipboard?.writeText(publicCalUrl);
        showToast(`Lien public copié : ${publicCalUrl}`, 'success');
      };

      const btnCreate = document.getElementById('btn-create-event');
      if (btnCreate) btnCreate.onclick = () => this.openCreateEventModal(container);
      const btnSync = document.getElementById('btn-sync-wdsf');
      if (btnSync) btnSync.onclick = () => this.openSyncWdsfModal(container);

      renderArea();
    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  },

  _buildMonthGrid(events) {
    const year = this._calYear, month = this._calMonth;
    const firstDay = new Date(year, month, 1);
    const startOffset = (firstDay.getDay() + 6) % 7; // Monday = 0
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const monthName = firstDay.toLocaleDateString('fr-FR', { month: 'long', year: 'numeric' });

    const cells = [];
    for (let i = 0; i < startOffset; i++) cells.push('<div class="cal-cell other"></div>');
    for (let d = 1; d <= daysInMonth; d++) {
      const dayEvents = events.filter((ev) => {
        const dt = new Date(ev.start_date);
        return dt.getFullYear() === year && dt.getMonth() === month && dt.getDate() === d;
      });
      cells.push(`
        <div class="cal-cell">
          <div style="font-weight:700;">${d}</div>
          ${dayEvents.map((ev) => `<div class="cal-ev-dot ${ev.source === 'WDSF' ? 'wdsf' : 'fecodas'}" title="${esc(ev.title)} (${esc(ev.location)})">${esc(ev.title)}</div>`).join('')}
        </div>
      `);
    }
    return `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
        <button class="btn btn-outline btn-sm" onclick="ViewsModules._shiftMonth(-1)">◀ Précédent</button>
        <div style="font-weight:800;text-transform:capitalize;color:var(--navy);">${esc(monthName)}</div>
        <button class="btn btn-outline btn-sm" onclick="ViewsModules._shiftMonth(1)">Suivant ▶</button>
      </div>
      <div class="cal-grid">
        ${['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'].map((h) => `<div class="cal-head">${h}</div>`).join('')}
        ${cells.join('')}
      </div>
    `;
  },

  _shiftMonth(delta) {
    this._calMonth += delta;
    if (this._calMonth < 0) { this._calMonth = 11; this._calYear--; }
    if (this._calMonth > 11) { this._calMonth = 0; this._calYear++; }
    const target = document.getElementById('page-content') || document.getElementById('public-cal-container');
    if (target) this.renderEvents(target, target.id === 'public-cal-container');
  },

  openRegisterEventModal(eventId, title, dateStr) {
    const profile = window.AppState.session.profile;
    openModal(`
      <div class="card-header">
        <div>
          <div class="card-title">Inscription à la compétition</div>
          <div class="card-subtitle">${esc(title)} — Date : <b>${esc(dateStr)}</b></div>
        </div>
        <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
      </div>
      <form id="ev-reg-form">
        <div class="form-group">
          <label class="form-label">Discipline choisie *</label>
          <input class="form-control" name="discipline_name" required value="${esc((profile.disciplines[0] && profile.disciplines[0].name) || 'Break / Breaking')}" />
        </div>
        <div class="form-group">
          <label class="form-label">Catégorie / Division (ex: Senior 1v1, Junior, Couple Latine)</label>
          <input class="form-control" name="category_division" placeholder="Senior / Adulte" />
        </div>
        <div class="form-group">
          <label class="form-label">Remarque / partenaire éventuel</label>
          <textarea class="form-control" name="notes"></textarea>
        </div>
        <button class="btn btn-primary btn-block" type="submit">Valider mon inscription (${esc(dateStr)})</button>
      </form>
    `);
    document.getElementById('ev-reg-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        await API.request(`/api/events/${eventId}/register`, {
          method: 'POST',
          body: JSON.stringify({
            discipline_name: fd.get('discipline_name'),
            category_division: fd.get('category_division') || null,
            notes: fd.get('notes') || null
          })
        });
        closeModal();
        showToast('Demande d\'inscription envoyée ! En attente de validation par le Président, Vice-Président, SG ou DTN.', 'success');
        this.renderEvents(document.getElementById('page-content'));
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
  },

  async openEventRegistrationsModal(eventId, title) {
    const canValidateComp = !!window.AppState.session.permissions.can_validate_competitions;
    openModal(`<div class="card-title">Chargement des inscrits...</div>`);
    try {
      const regs = await API.request(`/api/events/${eventId}/registrations`);
      openModal(`
        <div class="card-header">
          <div>
            <div class="card-title">Participants — ${esc(title)}</div>
            <div class="card-subtitle">${regs.length} athlète(s) • Validation par Président, Vice-Président, SG ou DTN</div>
          </div>
          <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
        </div>
        ${regs.length === 0 ? '<p class="card-subtitle">Aucun inscrit pour le moment.</p>' : `
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Athlète</th><th>Discipline</th><th>Statut</th><th>Validation Hiérarchique</th></tr></thead>
              <tbody>
                ${regs.map((r) => `
                  <tr>
                    <td><b>${esc(r.member_name)}</b><br/><span style="font-size:0.74rem;color:var(--muted);">${esc(r.club_name)} • ${esc(r.license_number || 'Sans licence')}</span></td>
                    <td>${esc(r.discipline_name || '—')}<br/><span style="font-size:0.74rem;color:var(--muted);">${esc(r.category_division || '')}</span></td>
                    <td>${statusBadge(r.status)}</td>
                    <td style="white-space:nowrap;">
                      ${canValidateComp ? `
                        <div style="display:flex;gap:5px;flex-wrap:wrap;align-items:center;">
                          ${r.status === 'en_attente' ? `
                            <button class="btn btn-success btn-sm" onclick="ViewsModules.updateRegStatus(${r.id}, 'inscrit', ${eventId}, '${esc(title)}')">✓ Valider</button>
                            <button class="btn btn-danger btn-sm" onclick="ViewsModules.refuseEventRegistration(${r.id}, ${eventId}, '${esc(title)}', '${esc(r.member_name)}')">✗ Refuser</button>
                          ` : ''}
                          <select class="form-control" style="padding:4px 6px;font-size:0.76rem;width:auto;" onchange="ViewsModules.updateRegStatus(${r.id}, this.value, ${eventId}, '${esc(title)}')">
                            ${['en_attente', 'inscrit', 'preselectionne', 'qualifie', 'forfait', 'refuse'].map((s) => `<option value="${s}" ${r.status === s ? 'selected' : ''}>${esc(t('status_' + s))}</option>`).join('')}
                          </select>
                        </div>
                      ` : '—'}
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        `}
      `);
    } catch (err) {
      showToast(err.message, 'error');
      closeModal();
    }
  },

  refuseEventRegistration(regId, eventId, title, memberName = '') {
    openModal(`
      <div class="card-header">
        <div class="card-title">✗ Refuser l'inscription compétition${memberName ? ' — ' + esc(memberName) : ''}</div>
        <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
      </div>
      <form id="refuse-ev-reg-form">
        <div class="form-group">
          <label class="form-label">Raison du refus * (envoyée à l'athlète)</label>
          <textarea class="form-control" name="notes" required placeholder="Indiquez le motif du refus (licence non active, catégorie inadaptée...)"></textarea>
        </div>
        <button class="btn btn-danger btn-block" type="submit">✗ Confirmer le refus &amp; Aviser l'athlète</button>
      </form>
    `);
    document.getElementById('refuse-ev-reg-form').onsubmit = async (e) => {
      e.preventDefault();
      const notes = (new FormData(e.target).get('notes') || '').trim();
      if (!notes) return showToast('Indiquez la raison du refus.', 'error');
      try {
        await API.request(`/api/events/registrations/${regId}/status`, {
          method: 'PUT',
          body: JSON.stringify({ status: 'refuse', notes })
        });
        closeModal();
        showToast('Inscription refusée et athlète notifié.', 'success');
        if (window.AppState.currentRoute === 'messaging') this.renderMessaging(document.getElementById('page-content'));
        else if (eventId) this.openEventRegistrationsModal(eventId, title);
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
  },

  async updateRegStatus(regId, status, eventId, title) {
    try {
      await API.request(`/api/events/registrations/${regId}/status`, {
        method: 'PUT',
        body: JSON.stringify({ status })
      });
      showToast(`Inscription mise à jour : ${t('status_' + status)}`, 'success');
      if (window.AppState.currentRoute === 'messaging') this.renderMessaging(document.getElementById('page-content'));
      else if (eventId) this.openEventRegistrationsModal(eventId, title);
    } catch (err) {
      showToast(err.message, 'error');
    }
  },

  openCreateEventModal(container) {
    openModal(`
      <div class="card-header">
        <div class="card-title">Ajouter un événement / compétition</div>
        <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
      </div>
      <form id="create-ev-form">
        <div class="form-group">
          <label class="form-label">Titre *</label>
          <input class="form-control" name="title" required placeholder="Ex: Open International de Kinshasa 2026" />
        </div>
        <div class="grid-2">
          <div class="form-group">
            <label class="form-label">Type</label>
            <select class="form-control" name="event_type">
              <option value="competition">Compétition</option>
              <option value="preselection">Présélection</option>
              <option value="qualification">Qualification nationale</option>
              <option value="stage">Stage / Formation</option>
              <option value="wdsf_international">WDSF International</option>
              <option value="assemblee">Assemblée fédérale</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Source</label>
            <select class="form-control" name="source">
              <option value="FECODAS">FECODAS (National)</option>
              <option value="WDSF">WDSF (International)</option>
            </select>
          </div>
        </div>
        <div class="grid-2">
          <div class="form-group">
            <label class="form-label">Date début *</label>
            <input class="form-control" type="datetime-local" name="start_date" required />
          </div>
          <div class="form-group">
            <label class="form-label">Date fin</label>
            <input class="form-control" type="datetime-local" name="end_date" />
          </div>
        </div>
        <div class="grid-2">
          <div class="form-group">
            <label class="form-label">Lieu *</label>
            <input class="form-control" name="location" value="Kinshasa" required />
          </div>
          <div class="form-group">
            <label class="form-label">Pays</label>
            <input class="form-control" name="country" value="RDC" />
          </div>
        </div>
        <div class="grid-2">
          <div class="form-group">
            <label class="form-label">Disciplines concernées</label>
            <input class="form-control" name="disciplines_text" placeholder="Breaking, Latine, Standard..." />
          </div>
          <div class="form-group">
            <label class="form-label">Frais d'inscription (USD)</label>
            <input class="form-control" type="number" step="0.5" name="fee_amount" value="20" />
          </div>
        </div>
        <div class="form-group">
          <label class="form-label">Description</label>
          <textarea class="form-control" name="description"></textarea>
        </div>
        <button class="btn btn-primary btn-block" type="submit">Publier dans le calendrier</button>
      </form>
    `);
    document.getElementById('create-ev-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        await API.request('/api/events', {
          method: 'POST',
          body: JSON.stringify({
            title: fd.get('title'),
            event_type: fd.get('event_type'),
            source: fd.get('source'),
            start_date: fd.get('start_date'),
            end_date: fd.get('end_date') || null,
            location: fd.get('location'),
            country: fd.get('country'),
            disciplines_text: fd.get('disciplines_text') || null,
            fee_amount: parseFloat(fd.get('fee_amount') || '0'),
            description: fd.get('description') || null
          })
        });
        closeModal();
        showToast('Événement publié dans le calendrier !', 'success');
        this.renderEvents(container);
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
  },

  openSyncWdsfModal(container) {
    openModal(`
      <div class="card-header">
        <div class="card-title">Synchroniser le Calendrier WDSF (iCal)</div>
        <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
      </div>
      <div class="form-group">
        <label class="form-label">1. Synchroniser depuis l'URL iCal WDSF</label>
        <input class="form-control" id="wdsf-url-in" value="https://www.worlddancesport.org/Calendar/Competition/Calendar.ics" />
      </div>
      <button class="btn btn-royal btn-block" id="btn-run-wdsf-url" style="margin-bottom:14px;">Importer / Synchroniser flux WDSF</button>
      <hr style="border:none;border-top:1px solid var(--border);margin:14px 0;"/>
      <div class="form-group">
        <label class="form-label">2. Ou importer un fichier .ics local</label>
        <input class="form-control" type="file" id="wdsf-ics-file" accept=".ics,text/calendar" />
      </div>
      <button class="btn btn-outline btn-block" id="btn-run-wdsf-file">Importer fichier .ics</button>
    `);
    document.getElementById('btn-run-wdsf-url').onclick = async () => {
      try {
        const res = await API.request('/api/events/import-ical-url', {
          method: 'POST',
          body: JSON.stringify({ url: document.getElementById('wdsf-url-in').value.trim(), source: 'WDSF' })
        });
        closeModal();
        showToast(`Calendrier WDSF synchronisé : ${res.created} ajouté(s), ${res.updated} mis à jour.`, 'success');
        this.renderEvents(container);
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
    document.getElementById('btn-run-wdsf-file').onclick = async () => {
      const f = document.getElementById('wdsf-ics-file').files[0];
      if (!f) return showToast('Sélectionnez un fichier .ics', 'error');
      const fd = new FormData();
      fd.append('file', f);
      try {
        const res = await API.request('/api/events/import-ical-file?source=WDSF', { method: 'POST', body: fd });
        closeModal();
        showToast(`Import iCal réussi : ${res.created} ajouté(s), ${res.updated} mis à jour.`, 'success');
        this.renderEvents(container);
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
  },

  // ---------------------------------------------------------------------------
  // 2. PAYMENTS & ACCOUNTING DASHBOARD
  // ---------------------------------------------------------------------------
  async renderFinance(container) {
    const { permissions } = window.AppState.session;
    container.innerHTML = `<div class="card">Chargement du module Paiements &amp; Trésorerie...</div>`;
    try {
      const [payInfo, payments, summary, expenses] = await Promise.all([
        API.request('/api/finance/payment-info'),
        API.request('/api/finance/payments'),
        permissions.can_view_finance ? API.request('/api/finance/dashboard') : Promise.resolve(null),
        permissions.can_view_finance ? API.request('/api/finance/expenses') : Promise.resolve([])
      ]);

      container.innerHTML = `
        ${!permissions.can_write ? `<div class="alert alert-warn">🔒 ${esc(t('read_only_notice'))}</div>` : ''}

        ${summary ? `
          <div class="grid-4" style="margin-bottom:18px;">
            <div class="kpi-card green">
              <div class="kpi-label">Recettes Validées</div>
              <div class="kpi-value">${summary.total_revenue.toFixed(2)} $</div>
              <div class="kpi-sub">Licences: ${summary.revenue_by_type.licence}$ • Cotis: ${summary.revenue_by_type.cotisation}$ • Évén: ${summary.revenue_by_type.evenement}$</div>
            </div>
            <div class="kpi-card gold">
              <div class="kpi-label">En attente Trésorier</div>
              <div class="kpi-value">${summary.pending_revenue.toFixed(2)} $</div>
              <div class="kpi-sub">${summary.pending_count} paiement(s) à vérifier</div>
            </div>
            <div class="kpi-card red">
              <div class="kpi-label">Total Dépenses</div>
              <div class="kpi-value">${summary.total_expenses.toFixed(2)} $</div>
              <div class="kpi-sub">Sorties comptables</div>
            </div>
            <div class="kpi-card">
              <div class="kpi-label">Balance en Temps Réel</div>
              <div class="kpi-value" style="color:${summary.balance >= 0 ? 'var(--green)' : 'var(--red)'};">${summary.balance.toFixed(2)} $</div>
              <div class="kpi-sub">Solde net fédéral</div>
            </div>
          </div>
        ` : ''}

        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Paiements (Licences, Cotisations &amp; Compétitions)</div>
              <div class="card-subtitle">Mobile Money RDC (M-Pesa, Airtel Money, Orange Money), Carte Bancaire ou Virement avec justificatif</div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              ${permissions.can_write ? `<button class="btn btn-gold btn-sm" id="btn-new-payment">+ Effectuer un paiement</button>` : ''}
              ${permissions.can_view_finance ? `
                <a class="btn btn-outline btn-sm" href="${API.downloadUrl('/api/finance/export/csv')}" target="_blank">CSV</a>
                <a class="btn btn-outline btn-sm" href="${API.downloadUrl('/api/finance/export/excel')}" target="_blank">Excel (.xlsx)</a>
                <a class="btn btn-outline btn-sm" href="${API.downloadUrl('/api/finance/export/pdf')}" target="_blank">Rapport PDF</a>
              ` : ''}
            </div>
          </div>

          <div style="background:linear-gradient(135deg,#061742 0%,#0A2463 100%);color:#FFF;border-radius:14px;padding:16px 18px;margin-bottom:14px;border:1.5px solid var(--gold);">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;border-bottom:1px solid rgba(255,255,255,0.16);padding-bottom:10px;margin-bottom:12px;">
              <div>
                <div style="font-size:0.72rem;color:#FDE68A;font-weight:800;letter-spacing:0.6px;">🏦 PAIEMENT BANCAIRE OFFICIEL — RELEVÉ D'IDENTITÉ BANCAIRE (RIB)</div>
                <div style="font-size:1.05rem;font-weight:800;margin-top:2px;">${esc(payInfo.bank_name)}</div>
                <div style="font-size:0.76rem;color:#CBD5E1;">${esc(payInfo.bank_address || '15, Boulevard du 30 juin, Commune de la Gombe, Kinshasa, RDC')}</div>
              </div>
              <span class="badge badge-gold">COMPTE COURANT USD</span>
            </div>

            <div class="grid-2" style="gap:10px;font-size:0.82rem;">
              <div style="background:rgba(255,255,255,0.08);border-radius:10px;padding:10px 12px;">
                <div style="font-size:0.7rem;color:#CBD5E1;">TITULAIRE DU COMPTE</div>
                <div style="font-weight:800;color:#FFF;margin-top:2px;">${esc(payInfo.bank_holder || 'FEDERATION CONGOLAISE DE DANSES SPORTIVES')}</div>
                <div style="font-size:0.7rem;color:#CBD5E1;margin-top:8px;">NUMÉRO DE COMPTE COURANT (USD)</div>
                <div style="display:flex;align-items:center;gap:8px;margin-top:2px;flex-wrap:wrap;">
                  <code style="font-size:0.95rem;font-weight:800;color:#FDE68A;background:rgba(0,0,0,0.28);padding:3px 8px;border-radius:6px;">${esc(payInfo.bank_account || payInfo.bank_iban)}</code>
                  <button class="btn btn-outline btn-sm" type="button" style="color:#FFF;border-color:rgba(255,255,255,0.35);padding:3px 8px;font-size:0.72rem;" onclick="navigator.clipboard?.writeText('${esc(payInfo.bank_account || payInfo.bank_iban)}');showToast('N° de compte copié !','success');">📋 Copier</button>
                </div>
                <div style="font-size:0.7rem;color:#CBD5E1;margin-top:8px;">CODE SWIFT / BIC (TRANSFERTS INTERNATIONAUX)</div>
                <div style="display:flex;align-items:center;gap:8px;margin-top:2px;">
                  <code style="font-size:0.9rem;font-weight:800;color:#FDE68A;background:rgba(0,0,0,0.28);padding:3px 8px;border-radius:6px;">${esc(payInfo.bank_swift || 'BCDCCDKIXXX')}</code>
                  <button class="btn btn-outline btn-sm" type="button" style="color:#FFF;border-color:rgba(255,255,255,0.35);padding:3px 8px;font-size:0.72rem;" onclick="navigator.clipboard?.writeText('${esc(payInfo.bank_swift || 'BCDCCDKIXXX')}');showToast('Code SWIFT copié !','success');">📋 Copier</button>
                </div>
              </div>

              <div style="background:rgba(255,255,255,0.08);border-radius:10px;padding:10px 12px;">
                <div style="font-size:0.7rem;color:#CBD5E1;">BANQUE CORRESPONDANTE (PAIEMENT EN DOLLARS US / USD)</div>
                <div style="font-weight:700;color:#FFF;margin-top:2px;">${esc(payInfo.bank_corresp_usd || 'CITI BANK US — SWIFT : CITIUS33XXX')}</div>
                <div style="font-size:0.7rem;color:#CBD5E1;margin-top:10px;">BANQUE CORRESPONDANTE (EUR / ZAR / GBP / CHF)</div>
                <div style="font-weight:700;color:#FFF;margin-top:2px;">${esc(payInfo.bank_corresp_eur || 'COMMERZBANK — SWIFT : COBADEFFXXX')}</div>
                <div style="font-size:0.72rem;color:#CBD5E1;margin-top:10px;">
                  <b>Mobile Money RDC :</b> M-Pesa <code>${esc(payInfo.mobile_money.mpesa)}</code> • Airtel <code>${esc(payInfo.mobile_money.airtel_money)}</code> • Orange <code>${esc(payInfo.mobile_money.orange_money)}</code>
                </div>
              </div>
            </div>

            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px;">
              ${permissions.can_write ? `<button class="btn btn-gold btn-sm" id="btn-bank-transfer-pay" type="button">🏦 Déclarer un Virement EquityBCDC (Joindre preuve)</button>` : ''}
              <a class="btn btn-success btn-sm" href="${esc(payInfo.rib_pdf_url || '/api/finance/rib/pdf')}" target="_blank">📄 Télécharger le RIB Officiel (PDF + Cachet)</a>
              <a class="btn btn-outline btn-sm" style="color:#FFF;border-color:rgba(255,255,255,0.4);" href="${esc(payInfo.bank_online_url || 'https://equitygroupholdings.com/cd')}" target="_blank" rel="noopener">🌐 Portail EquityBCDC</a>
              <button class="btn btn-outline btn-sm" id="btn-copy-full-rib" type="button" style="color:#FFF;border-color:rgba(255,255,255,0.4);">📋 Copier tout le RIB</button>
            </div>
          </div>

          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr><th>Reçu</th><th>Membre</th><th>Type / Libellé</th><th>Méthode &amp; Réf</th><th>Montant</th><th>Statut</th><th>Actions</th></tr>
              </thead>
              <tbody>
                ${payments.map((p) => `
                  <tr>
                    <td><b>${esc(p.receipt_number)}</b><br/><span style="font-size:0.74rem;color:var(--muted);">${fmtDate(p.created_at)}</span></td>
                    <td>${esc(p.member_name)}</td>
                    <td><span class="badge badge-navy">${esc(p.payment_type)}</span><br/>${esc(p.description)}</td>
                    <td>${esc(p.method)}<br/><span style="font-size:0.74rem;color:var(--muted);">${esc(p.external_reference || p.payer_phone || '—')}</span></td>
                    <td><b>${p.amount.toFixed(2)} ${esc(p.currency)}</b></td>
                    <td>${statusBadge(p.status)}</td>
                    <td style="white-space:nowrap;">
                      <a class="btn btn-outline btn-sm" href="${API.downloadUrl(p.receipt_pdf_url)}" target="_blank">Reçu PDF</a>
                      ${p.proof_url ? `<a class="btn btn-outline btn-sm" href="${esc(p.proof_url)}" target="_blank">Preuve</a>` : ''}
                      ${permissions.can_manage_finance && p.status === 'pending'
                        ? `<button class="btn btn-success btn-sm" onclick="ViewsModules.validatePayment(${p.id}, 'confirm')">✓ Valider</button>
                           <button class="btn btn-danger btn-sm" onclick="ViewsModules.validatePayment(${p.id}, 'reject')">✗</button>` : ''}
                    </td>
                  </tr>
                `).join('') || '<tr><td colspan="7" class="card-subtitle">Aucun paiement enregistré.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>

        ${permissions.can_view_finance ? `
          <div class="card">
            <div class="card-header">
              <div>
                <div class="card-title">Dépenses Fédérales</div>
                <div class="card-subtitle">Suivi comptable des sorties de trésorerie</div>
              </div>
              ${permissions.can_manage_finance ? `<button class="btn btn-danger btn-sm" id="btn-new-expense">+ Enregistrer une dépense</button>` : ''}
            </div>
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th>Date</th><th>Catégorie</th><th>Bénéficiaire</th><th>Description</th><th>Montant</th></tr></thead>
                <tbody>
                  ${expenses.map((e) => `
                    <tr>
                      <td>${fmtDate(e.expense_date)}</td>
                      <td><span class="badge badge-gray">${esc(e.category)}</span></td>
                      <td>${esc(e.beneficiary || '—')}</td>
                      <td>${esc(e.description)}</td>
                      <td style="color:var(--red);font-weight:700;">-${e.amount.toFixed(2)} ${esc(e.currency)}</td>
                    </tr>
                  `).join('') || '<tr><td colspan="5">Aucune dépense.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>
        ` : ''}
      `;

      const btnPay = document.getElementById('btn-new-payment');
      if (btnPay) btnPay.onclick = () => this.openNewPaymentModal(container, payInfo, 'virement_bancaire');
      const btnBankPay = document.getElementById('btn-bank-transfer-pay');
      if (btnBankPay) btnBankPay.onclick = () => this.openNewPaymentModal(container, payInfo, 'virement_bancaire');
      const btnCopyRib = document.getElementById('btn-copy-full-rib');
      if (btnCopyRib) {
        btnCopyRib.onclick = () => {
          const ribText = [
            'RIB OFFICIEL FECODAS — EQUITYBCDC',
            `Banque : ${payInfo.bank_name}`,
            `Adresse : ${payInfo.bank_address || '15, Boulevard du 30 juin, Commune de la Gombe, Kinshasa, RDC'}`,
            `Titulaire : ${payInfo.bank_holder || 'FEDERATION CONGOLAISE DE DANSES SPORTIVES'}`,
            `Compte Courant (USD) : ${payInfo.bank_account || payInfo.bank_iban}`,
            `Code SWIFT : ${payInfo.bank_swift || 'BCDCCDKIXXX'}`,
            `Correspondant USD : ${payInfo.bank_corresp_usd || 'CITI BANK US — CITIUS33XXX'}`,
            `Correspondant EUR/ZAR/GBP/CHF : ${payInfo.bank_corresp_eur || 'COMMERZBANK — COBADEFFXXX'}`
          ].join('\n');
          navigator.clipboard?.writeText(ribText);
          showToast('RIB complet EquityBCDC copié dans le presse-papiers !', 'success');
        };
      }
      const btnExp = document.getElementById('btn-new-expense');
      if (btnExp) btnExp.onclick = () => this.openNewExpenseModal(container);
    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  },

  openNewPaymentModal(container, payInfo, defaultMethod = 'virement_bancaire') {
    openModal(`
      <div class="card-header">
        <div class="card-title">Effectuer un paiement vers la FECODAS</div>
        <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
      </div>
      <div id="modal-rib-box" class="alert" style="font-size:0.78rem;line-height:1.55;">
        <b>🏦 Virement Bancaire EquityBCDC :</b><br/>
        Titulaire : <b>${esc(payInfo.bank_holder || 'FEDERATION CONGOLAISE DE DANSES SPORTIVES')}</b><br/>
        Compte USD : <code>${esc(payInfo.bank_account || payInfo.bank_iban)}</code> • SWIFT : <code>${esc(payInfo.bank_swift || 'BCDCCDKIXXX')}</code><br/>
        Correspondant USD : ${esc(payInfo.bank_corresp_usd || 'CITI BANK US — CITIUS33XXX')}<br/>
        Correspondant EUR/GBP/CHF : ${esc(payInfo.bank_corresp_eur || 'COMMERZBANK — COBADEFFXXX')}
      </div>
      <form id="new-pay-form">
        <div class="grid-2">
          <div class="form-group">
            <label class="form-label">Objet du paiement *</label>
            <select class="form-control" name="payment_type" id="pay-type-sel">
              <option value="licence">Licence fédérale annuelle (${payInfo.license_fee_usd}$)</option>
              <option value="cotisation">Cotisation annuelle membre/club (${payInfo.annual_membership_fee_usd}$)</option>
              <option value="evenement">Frais d'inscription compétition / stage</option>
              <option value="autre">Autre règlement fédéral</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Montant (USD) *</label>
            <input class="form-control" type="number" step="0.5" name="amount" id="pay-amount-in" value="${payInfo.license_fee_usd}" required />
          </div>
        </div>
        <div class="form-group">
          <label class="form-label">Libellé *</label>
          <input class="form-control" name="description" value="Licence fédérale annuelle ${new Date().getFullYear()}" required />
        </div>
        <div class="grid-2">
          <div class="form-group">
            <label class="form-label">Mode de paiement *</label>
            <select class="form-control" name="method" id="pay-method-sel">
              <option value="virement_bancaire" ${defaultMethod === 'virement_bancaire' ? 'selected' : ''}>🏦 Virement Bancaire (EquityBCDC — Compte Officiel)</option>
              <option value="mpesa" ${defaultMethod === 'mpesa' ? 'selected' : ''}>M-Pesa (RDC)</option>
              <option value="airtel_money" ${defaultMethod === 'airtel_money' ? 'selected' : ''}>Airtel Money (RDC)</option>
              <option value="orange_money" ${defaultMethod === 'orange_money' ? 'selected' : ''}>Orange Money (RDC)</option>
              <option value="carte_bancaire" ${defaultMethod === 'carte_bancaire' ? 'selected' : ''}>Carte Bancaire (validation instantanée)</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Téléphone payeur (Mobile Money ou contact)</label>
            <input class="form-control" name="payer_phone" placeholder="+243..." />
          </div>
        </div>
        <div class="form-group">
          <label class="form-label">Référence virement / transaction (bordereau EquityBCDC ou ID Mobile Money)</label>
          <input class="form-control" name="external_reference" placeholder="Ex: BCDC-2026-... ou MPESA-..." />
        </div>
        <div class="form-group">
          <label class="form-label">Preuve de virement / Bordereau bancaire (photo ou PDF, compressée auto)</label>
          <input class="form-control" type="file" id="pay-proof-file" accept="image/*,application/pdf" />
        </div>
        <button class="btn btn-primary btn-block" type="submit">Enregistrer le paiement &amp; Générer le Reçu PDF</button>
      </form>
    `);
    const methodSel = document.getElementById('pay-method-sel');
    const ribBox = document.getElementById('modal-rib-box');
    if (methodSel && ribBox) {
      methodSel.onchange = () => {
        ribBox.classList.toggle('hidden', methodSel.value !== 'virement_bancaire');
      };
    }
    document.getElementById('pay-type-sel').onchange = (e) => {
      const amt = document.getElementById('pay-amount-in');
      if (e.target.value === 'licence') amt.value = payInfo.license_fee_usd;
      else if (e.target.value === 'cotisation') amt.value = payInfo.annual_membership_fee_usd;
      else if (e.target.value === 'evenement') amt.value = 20;
    };
    document.getElementById('new-pay-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        const pay = await API.request('/api/finance/payments', {
          method: 'POST',
          body: JSON.stringify({
            payment_type: fd.get('payment_type'),
            description: fd.get('description'),
            amount: parseFloat(fd.get('amount')),
            method: fd.get('method'),
            payer_phone: fd.get('payer_phone') || null,
            external_reference: fd.get('external_reference') || null
          })
        });
        const proofFile = document.getElementById('pay-proof-file').files[0];
        if (proofFile) {
          const { blob } = await compressImageFile(proofFile, 1200, 0.8);
          const pfd = new FormData();
          pfd.append('file', blob, proofFile.name);
          await API.request(`/api/finance/payments/${pay.id}/proof`, { method: 'POST', body: pfd });
        }
        closeModal();
        showToast(pay.issued_license_number
          ? `Paiement confirmé ! Licence officielle émise : ${pay.issued_license_number} !`
          : `Paiement enregistré (${pay.receipt_number}) !`, 'success');
        this.renderFinance(container);
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
  },

  async validatePayment(paymentId, decision) {
    const note = prompt(decision === 'confirm' ? 'Note Trésorier (optionnel) :' : 'Motif du rejet :');
    if (note === null) return;
    try {
      const res = await API.request(`/api/finance/payments/${paymentId}/validate`, {
        method: 'POST',
        body: JSON.stringify({ decision, treasurer_note: note || null })
      });
      showToast(res.issued_license_number
        ? `Paiement confirmé ! Licence émise et envoyée au danseur : ${res.issued_license_number}`
        : 'Décision comptable enregistrée !', 'success');
      this.renderFinance(document.getElementById('page-content'));
    } catch (err) {
      showToast(err.message, 'error');
    }
  },

  openNewExpenseModal(container) {
    openModal(`
      <div class="card-header">
        <div class="card-title">Enregistrer une dépense fédérale</div>
        <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
      </div>
      <form id="new-exp-form">
        <div class="grid-2">
          <div class="form-group">
            <label class="form-label">Catégorie *</label>
            <select class="form-control" name="category">
              <option value="competition">Organisation compétition</option>
              <option value="deplacement">Déplacement délégation</option>
              <option value="wdsf">Cotisation / Frais WDSF</option>
              <option value="materiel">Matériel &amp; Sonorisation</option>
              <option value="administration">Administration &amp; Bureau</option>
              <option value="communication">Communication</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Montant (USD) *</label>
            <input class="form-control" type="number" step="0.5" name="amount" required />
          </div>
        </div>
        <div class="grid-2">
          <div class="form-group">
            <label class="form-label">Date *</label>
            <input class="form-control" type="date" name="expense_date" value="${new Date().toISOString().slice(0, 10)}" required />
          </div>
          <div class="form-group">
            <label class="form-label">Bénéficiaire</label>
            <input class="form-control" name="beneficiary" />
          </div>
        </div>
        <div class="form-group">
          <label class="form-label">Description *</label>
          <input class="form-control" name="description" required />
        </div>
        <button class="btn btn-danger btn-block" type="submit">Enregistrer la dépense</button>
      </form>
    `);
    document.getElementById('new-exp-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        await API.request('/api/finance/expenses', {
          method: 'POST',
          body: JSON.stringify({
            category: fd.get('category'),
            amount: parseFloat(fd.get('amount')),
            expense_date: fd.get('expense_date'),
            beneficiary: fd.get('beneficiary') || null,
            description: fd.get('description')
          })
        });
        closeModal();
        showToast('Dépense ajoutée au journal comptable.', 'success');
        this.renderFinance(container);
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
  },

  // ---------------------------------------------------------------------------
  // 2B. REGISTRE OFFICIEL FECODAS (3 Livres : Athlètes, Officiels, Direction)
  // ---------------------------------------------------------------------------
  async renderRegistry(container) {
    container.innerHTML = `<div class="card">Chargement du Registre Officiel FECODAS...</div>`;
    try {
      const [catalog, reg] = await Promise.all([
        API.request('/api/members/catalog'),
        API.request('/api/registry')
      ]);

      let activeBook = 'athletes'; // athletes | officiels | direction

      container.innerHTML = `
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">📖 Registre Officiel FECODAS</div>
              <div class="card-subtitle">Registre national des Athlètes / Danseurs, Officiels (Technique &amp; Médical) et Membres de la Direction</div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <a class="btn btn-primary btn-sm" id="btn-reg-pdf" href="${API.downloadUrl('/api/registry/export/pdf')}" target="_blank">📄 Registre PDF Officiel</a>
              <a class="btn btn-success btn-sm" id="btn-reg-xlsx" href="${API.downloadUrl('/api/registry/export/excel')}" target="_blank">📊 Registre Excel (.xlsx)</a>
            </div>
          </div>

          <div class="grid-4" style="margin-bottom:16px;">
            <div class="kpi-card">
              <div class="kpi-label">Total Registre</div>
              <div class="kpi-value">${reg.summary.total}</div>
              <div class="kpi-sub">Périmètre autorisé (${esc(t('role_' + reg.viewer_role))})</div>
            </div>
            <div class="kpi-card green">
              <div class="kpi-label">Livre I : Athlètes</div>
              <div class="kpi-value">${reg.summary.athletes_count}</div>
              <div class="kpi-sub">${reg.summary.active_licenses} licence(s) active(s)</div>
            </div>
            <div class="kpi-card gold">
              <div class="kpi-label">Livre II : Officiels</div>
              <div class="kpi-value">${reg.summary.officiels_count}</div>
              <div class="kpi-sub">Staff Technique &amp; Médical</div>
            </div>
            <div class="kpi-card">
              <div class="kpi-label">Livre III : Direction</div>
              <div class="kpi-value">${reg.summary.direction_count}</div>
              <div class="kpi-sub">Membres du Bureau Exécutif</div>
            </div>
          </div>

          <div class="tabs" id="reg-book-tabs">
            <button class="tab-btn active" data-book="athletes">🏅 Livre I — Athlètes &amp; Danseurs (${reg.summary.athletes_count})</button>
            <button class="tab-btn" data-book="officiels">🎓 Livre II — Officiels (${reg.summary.officiels_count})</button>
            <button class="tab-btn" data-book="direction">🏛️ Livre III — Direction (${reg.summary.direction_count})</button>
          </div>

          <div class="grid-4" style="margin-bottom:14px;">
            <select class="form-control" id="reg-disc">
              <option value="">Discipline : Toutes</option>
              ${catalog.disciplines.map((d) => `<option value="${d.id}">${esc(d.name)}</option>`).join('')}
            </select>
            <select class="form-control" id="reg-club">
              <option value="">Club : Tous</option>
              ${catalog.clubs.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join('')}
            </select>
            <select class="form-control" id="reg-status">
              <option value="">Statut Licence : Tous</option>
              <option value="approved">Active / Validée</option>
              <option value="awaiting_payment">En attente paiement</option>
              <option value="pending_step1">Étape 1 (DT/Coach)</option>
              <option value="pending_step2">Étape 2 (Prés/VP/SG)</option>
              <option value="none">Sans licence</option>
            </select>
            <input class="form-control" id="reg-search" placeholder="Nom, surnom, FCD/..., FCD-MAT-..., ville..." />
          </div>

          <div id="reg-table-area"></div>
        </div>
      `;

      const refreshBook = async () => {
        const disc = document.getElementById('reg-disc').value;
        const club = document.getElementById('reg-club').value;
        const st = document.getElementById('reg-status').value;
        const q = document.getElementById('reg-search').value.trim();

        const qs = new URLSearchParams();
        qs.set('section', activeBook);
        if (disc) qs.set('discipline_id', disc);
        if (club) qs.set('club_id', club);
        if (st) qs.set('license_status', st);
        if (q) qs.set('q', q);

        document.getElementById('btn-reg-pdf').href = API.downloadUrl(`/api/registry/export/pdf?${qs.toString()}`);
        document.getElementById('btn-reg-xlsx').href = API.downloadUrl(`/api/registry/export/excel?${qs.toString()}`);

        const data = await API.request(`/api/registry?${qs.toString()}`);
        const rows = data.books[activeBook] || [];
        const area = document.getElementById('reg-table-area');

        if (activeBook === 'athletes') {
          area.innerHTML = `
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th>N° Licence</th><th>Athlète &amp; Surnom</th><th>Club, Ligue &amp; Ville</th><th>Disciplines</th><th>Niveau / WDSF</th><th>Statut</th><th>Dossier</th></tr></thead>
                <tbody>
                  ${rows.map((a) => `
                    <tr>
                      <td><b>${esc(a.license_number || 'En cours')}</b></td>
                      <td><b>${esc(a.full_name)}</b> ${a.athlete_nickname ? `<span class="badge badge-gold">« ${esc(a.athlete_nickname)} »</span>` : ''}</td>
                      <td>${esc(a.club)}${a.league_name ? `<br/><span class="badge badge-gray" style="margin-top:2px;">${esc(a.league_name)}</span>` : ''}<br/><span style="font-size:0.75rem;color:var(--muted);">${esc(a.city)}</span></td>
                      <td>${a.disciplines.map((d) => `<span class="badge badge-blue" style="margin:1px;">${esc(d)}</span>`).join('') || '—'}</td>
                      <td>${esc(a.level || '—')}<br/><span style="font-size:0.75rem;color:var(--muted);">${esc(a.wdsf_license_id || '—')}</span></td>
                      <td>${statusBadge(a.license_status)}</td>
                      <td><button class="btn btn-outline btn-sm" onclick="ViewsModules.openMemberDossierModal(${a.profile_id})">👁️ Fiche</button></td>
                    </tr>
                  `).join('') || '<tr><td colspan="7" class="card-subtitle">Aucun athlète enregistré pour ce filtre.</td></tr>'}
                </tbody>
              </table>
            </div>
          `;
        } else if (activeBook === 'officiels') {
          area.innerHTML = `
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th>N° Matricule</th><th>Officiel</th><th>Catégorie &amp; Fonction</th><th>Rôle</th><th>Habilitation</th><th>Contact</th><th>Dossier</th></tr></thead>
                <tbody>
                  ${rows.map((o) => `
                    <tr>
                      <td><b style="color:var(--royal);">${esc(o.official_matricule || 'En attente')}</b></td>
                      <td><b>${esc(o.full_name)}</b></td>
                      <td><span class="badge badge-navy">${esc(t('cat_' + o.category))}</span><br/><span style="font-size:0.76rem;">${esc(o.function)}</span>${o.league_name ? `<br/><span style="font-size:0.72rem;color:var(--royal);">${esc(o.league_name)}</span>` : ''}</td>
                      <td><span class="badge badge-gray">${esc(t('role_' + o.role))}</span></td>
                      <td><span class="badge ${o.validator_approved ? 'badge-green' : 'badge-red'}">${o.validator_approved ? '✓ Habilité' : '⏳ En attente'}</span></td>
                      <td style="font-size:0.78rem;">${esc(o.email || '—')}<br/>${esc(o.phone || '—')}</td>
                      <td><button class="btn btn-outline btn-sm" onclick="ViewsModules.openMemberDossierModal(${o.profile_id})">👁️ Fiche</button></td>
                    </tr>
                  `).join('') || '<tr><td colspan="7" class="card-subtitle">Aucun officiel enregistré dans votre périmètre.</td></tr>'}
                </tbody>
              </table>
            </div>
          `;
        } else {
          area.innerHTML = `
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th>N° Matricule</th><th>Membre de la Direction</th><th>Fonction Bureau Exécutif</th><th>Rôle</th><th>Instance</th><th>Contact Officiel</th><th>Dossier</th></tr></thead>
                <tbody>
                  ${rows.map((d) => `
                    <tr>
                      <td><b style="color:var(--navy);">${esc(d.official_matricule || '—')}</b></td>
                      <td><b>${esc(d.full_name)}</b></td>
                      <td>${esc((d.function || '').replace(/\(Compte Privilégié\)/gi, '').trim())}</td>
                      <td><span class="badge badge-gold">${esc(t('role_' + d.role))}</span></td>
                      <td>Direction Nationale</td>
                      <td style="font-size:0.78rem;">${esc(d.email || '—')}<br/>${esc(d.phone || '—')}</td>
                      <td><button class="btn btn-outline btn-sm" onclick="ViewsModules.openMemberDossierModal(${d.profile_id})">👁️ Fiche</button></td>
                    </tr>
                  `).join('') || '<tr><td colspan="7" class="card-subtitle">Aucun membre de la direction visible dans votre périmètre.</td></tr>'}
                </tbody>
              </table>
            </div>
          `;
        }
      };

      container.querySelectorAll('#reg-book-tabs .tab-btn').forEach((btn) => {
        btn.onclick = () => {
          container.querySelectorAll('#reg-book-tabs .tab-btn').forEach((b) => b.classList.remove('active'));
          btn.classList.add('active');
          activeBook = btn.dataset.book;
          refreshBook();
        };
      });

      document.getElementById('reg-disc').onchange = refreshBook;
      document.getElementById('reg-club').onchange = refreshBook;
      document.getElementById('reg-status').onchange = refreshBook;
      document.getElementById('reg-search').oninput = refreshBook;
      refreshBook();
    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  },

  // ---------------------------------------------------------------------------
  // 3. INTERACTIVE FILTERABLE MEMBERS FILE & RBAC (On-demand consultation by category/discipline)
  // ---------------------------------------------------------------------------
  async renderMembers(container) {
    const { user, permissions } = window.AppState.session;
    container.innerHTML = `<div class="card">Chargement du fichier des membres...</div>`;
    try {
      const [catalog, pendingAccounts] = await Promise.all([
        API.request('/api/members/catalog'),
        permissions.can_admin ? API.request('/api/members').then((list) => list.filter((m) => m.account_status === 'pending_approval')) : Promise.resolve([])
      ]);

      const isDirector = ['president', 'vice_president'].includes(user.role);
      const isSG = ['secretaire_general', 'secretaire_general_adjoint', 'tresorier', 'observateur', 'interprete'].includes(user.role);
      const isTechOrCoach = ['directeur_technique', 'directeur_technique_adjoint', 'entraineur', 'coach_national', 'coach_adjoint', 'staff_medical', 'president_ligue', 'dt_ligue'].includes(user.role);

      const scopeBanner = isDirector
        ? '🔑 <b>Accès Direction (Président / Vice-Président)</b> : vous avez accès à tous les dossiers de la fédération (Athlètes, Ligues, DT, Coachs, Médical, SG, Présidence).'
        : (isSG
          ? '📋 <b>Accès Secrétariat Général / Administration</b> : vous avez accès aux dossiers des Athlètes, Ligues, DT, Coachs, Staff Médical et Adjoints (les dossiers de la Présidence restent confidentiels).'
          : '🏅 <b>Accès Sportif / Ligue (Président Ligue / DT / Coach / Médical)</b> : vous avez accès aux dossiers des Athlètes / Danseurs de votre périmètre.');

      const allowedCats = isDirector
        ? [
            ['danseur', 'Danseurs / Athlètes'],
            ['staff_technique', 'Staff Technique & Officiels'],
            ['staff_medical', 'Staff Médical'],
            ['direction', 'Direction / Bureau Exécutif']
          ]
        : (isSG
          ? [
              ['danseur', 'Danseurs / Athlètes'],
              ['staff_technique', 'Staff Technique & Officiels'],
              ['staff_medical', 'Staff Médical'],
              ['direction', 'Administration / Bureau (hors Présidence)']
            ]
          : [['danseur', 'Danseurs / Athlètes']]);

      container.innerHTML = `
        ${permissions.can_admin && pendingAccounts.length > 0 ? `
          <div class="card" style="border-left:4px solid var(--gold);background:#FFFDF5;">
            <div class="card-header">
              <div>
                <div class="card-title">⏳ Comptes Officiels en attente de validation (${pendingAccounts.length})</div>
                <div class="card-subtitle">Validez les inscriptions SG, DT, DT Adjoint, Coach National, Coach Adjoint, Interprète, Juge, Staff Médical, Trésorier…</div>
              </div>
            </div>
            ${pendingAccounts.map((pa) => `
              <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 0;border-bottom:1px solid #F1F5F9;">
                <div>
                  <b>${esc(pa.full_name)}</b> — <span class="badge badge-gold">Rôle demandé : ${esc(t('role_' + (pa.requested_role || pa.role)))}</span>
                  <div style="font-size:0.78rem;color:var(--muted);">${esc(pa.email || '—')} • ${esc(pa.phone_primary || '—')}</div>
                </div>
                <div style="display:flex;gap:6px;">
                  <button class="btn btn-success btn-sm" onclick="ViewsModules.approveOfficialAccount(${pa.user_id}, '${esc(pa.requested_role || pa.role)}', true)">✓ Valider &amp; Activer le compte</button>
                  <button class="btn btn-danger btn-sm" onclick="ViewsModules.approveOfficialAccount(${pa.user_id}, '${esc(pa.requested_role || pa.role)}', false)">✗ Refuser</button>
                </div>
              </div>
            `).join('')}
          </div>
        ` : ''}

        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">📂 Fichier Interactif des Membres &amp; Athlètes</div>
              <div class="card-subtitle">Choisissez une catégorie ou une discipline pour ouvrir et filtrer les dossiers autorisés</div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <a class="btn btn-success btn-sm" id="btn-export-mem-xlsx" href="${API.downloadUrl('/api/members/export/excel')}" target="_blank">📊 Excel par Catégorie (.xlsx)</a>
              <a class="btn btn-outline btn-sm" id="btn-export-mem-csv" href="${API.downloadUrl('/api/members/export/csv')}" target="_blank">📄 Export CSV</a>
            </div>
          </div>

          <div class="alert" style="font-size:0.84rem;">
            ${scopeBanner}<br/>
            ${permissions.can_edit_members_file
              ? `<span class="badge badge-green" style="margin-top:6px;">✏️ Écriture autorisée dans le Fichier (Président / Vice-Président / SG)</span>`
              : `<span class="badge badge-gold" style="margin-top:6px;">🔒 Lecture seule dans le Fichier Membres${(permissions.can_validate_licenses || permissions.can_validate_member_cards) ? ' — Validateur habilité (Licences / Cartes)' : ''}</span>`}
            ${permissions.can_manage_rights
              ? ` <button class="btn btn-gold btn-sm" style="margin-left:8px;margin-top:4px;" onclick="ViewsCore.renderLicenses(document.getElementById('page-content'), 'rights')">🔑 Droits &amp; Validations</button>`
              : ''}
          </div>

          <div style="margin-bottom:14px;">
            <div class="form-label">Accès rapide par Catégorie :</div>
            <div class="chip-group" id="quick-cat-chips">
              ${allowedCats.map(([k, lbl]) => `<button type="button" class="chip-toggle" data-cat="${k}">${esc(lbl)}</button>`).join('')}
              ${(isDirector || isSG) ? `<button type="button" class="chip-toggle" data-cat="ALL">Tout mon périmètre</button>` : ''}
            </div>
          </div>

          <div style="margin-bottom:14px;">
            <div class="form-label">Accès rapide par Discipline (ex: Salsa, Breaking, Latine…) :</div>
            <div class="chip-group" id="quick-disc-chips">
              ${catalog.disciplines.map((d) => `<button type="button" class="chip-toggle" data-disc="${d.id}">${esc(d.name)}</button>`).join('')}
            </div>
          </div>

          <div class="grid-4" style="margin-bottom:12px;">
            <select class="form-control" id="m-cat">
              <option value="">Catégorie : Toutes autorisées</option>
              ${allowedCats.map(([k, lbl]) => `<option value="${k}">${esc(lbl)}</option>`).join('')}
            </select>
            <select class="form-control" id="m-disc">
              <option value="">Discipline : Toutes</option>
              ${catalog.disciplines.map((d) => `<option value="${d.id}">${esc(d.name)}</option>`).join('')}
            </select>
            <select class="form-control" id="m-club">
              <option value="">Club : Tous</option>
              ${catalog.clubs.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join('')}
            </select>
            <input class="form-control" id="m-search" placeholder="Nom, surnom, ville, licence..." />
          </div>

          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px;">
            <button class="btn btn-primary btn-sm" id="btn-run-member-query" type="button">🔍 Consulter les dossiers sélectionnés</button>
            <button class="btn btn-outline btn-sm" id="btn-reset-member-query" type="button">Effacer les filtres</button>
          </div>

          <div id="members-result-area">
            <div style="text-align:center;padding:34px 16px;background:#F8FAFC;border:1.5px dashed #CBD5E1;border-radius:12px;">
              <div style="font-size:1.5rem;margin-bottom:6px;">📂</div>
              <div style="font-weight:800;color:var(--navy);font-size:1rem;">Sélectionnez une catégorie ou une discipline ci-dessus</div>
              <div style="font-size:0.84rem;color:var(--muted);margin-top:4px;">
                Exemple : cliquez sur <b>Salsa</b>, <b>Break / Breaking</b> ou <b>Danseurs / Athlètes</b> pour ouvrir uniquement les dossiers correspondants.
              </div>
            </div>
          </div>
        </div>
      `;

      const updateExportLinks = () => {
        const cat = document.getElementById('m-cat').value;
        const disc = document.getElementById('m-disc').value;
        const qs = new URLSearchParams();
        if (cat) qs.set('category', cat);
        if (disc) qs.set('discipline_id', disc);
        const qStr = qs.toString() ? `?${qs.toString()}` : '';
        document.getElementById('btn-export-mem-xlsx').href = API.downloadUrl(`/api/members/export/excel${qStr}`);
        document.getElementById('btn-export-mem-csv').href = API.downloadUrl(`/api/members/export/csv${qStr}`);
      };

      const loadFilteredMembers = async () => {
        updateExportLinks();
        const cat = document.getElementById('m-cat').value;
        const disc = document.getElementById('m-disc').value;
        const club = document.getElementById('m-club').value;
        const q = document.getElementById('m-search').value.trim();

        const qs = new URLSearchParams();
        if (cat) qs.set('category', cat);
        if (disc) qs.set('discipline_id', disc);
        if (club) qs.set('club_id', club);
        if (q) qs.set('q', q);

        const area = document.getElementById('members-result-area');
        area.innerHTML = `<div class="card-subtitle">Chargement des dossiers filtrés...</div>`;
        try {
          const members = await API.request(`/api/members?${qs.toString()}`);
          area.innerHTML = `
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;flex-wrap:wrap;gap:8px;">
              <div style="font-weight:800;color:var(--navy);">${members.length} dossier(s) trouvé(s)</div>
            </div>
            <div class="table-wrap">
              <table class="data-table">
                <thead>
                  <tr><th>Membre</th><th>Catégorie &amp; Club</th><th>Disciplines / Fonction</th><th>Licence (Athlète) / Carte de Service</th><th>Rôle &amp; Habilitation</th><th>Dossier / Actions</th></tr>
                </thead>
                <tbody>
                  ${members.map((m) => {
                    const isSvcMember = m.profile_category !== 'danseur' || m.role !== 'danseur';
                    return `
                    <tr>
                      <td>
                        <b>${esc(m.full_name)}</b> ${!isSvcMember && m.athlete_nickname ? `<span class="badge badge-gold">« ${esc(m.athlete_nickname)} »</span>` : ''}<br/>
                        <span style="font-size:0.76rem;color:var(--muted);">${esc(m.residence_city || '—')} • ${esc(m.email || 'Sans email')} • ${esc(m.phone_primary || '—')}</span>
                      </td>
                      <td>
                        <span class="badge ${isSvcMember ? 'badge-navy' : 'badge-blue'}">${isSvcMember ? '🪪 Carte de Service' : '🏅 Licence Athlète'}</span>
                        <span class="badge badge-gray">${esc(t('cat_' + m.profile_category))}</span><br/>
                        <span style="font-size:0.76rem;color:var(--muted);">
                          ${m.profile_category === 'direction'
                            ? 'Direction Nationale'
                            : esc([m.league_name, m.club_name || 'FECODAS Direct'].filter(Boolean).join(' • '))}
                        </span>
                      </td>
                      <td>
                        ${!isSvcMember
                          ? (m.disciplines.map((d) => `<span class="badge badge-blue" style="margin:1px;">${esc(d.name)}</span>`).join('') || esc(m.sub_category || 'Athlète'))
                          : esc(m.federation_function || m.sub_category || t('role_' + m.role))}
                      </td>
                      <td>
                        ${isSvcMember
                          ? `${m.official_matricule ? `<div style="font-weight:800;font-size:0.78rem;color:var(--navy);">🪪 ${esc(m.official_matricule)}</div>` : ''}${statusBadge(m.card_validation_status && m.card_validation_status !== 'none' ? m.card_validation_status : m.license_status)}`
                          : `${m.license_number ? `<div style="font-weight:800;font-size:0.8rem;color:var(--royal);">🏅 ${esc(m.license_number)}</div>` : ''}${statusBadge(m.license_status)}`}
                      </td>
                      <td>
                        <span class="badge badge-gray">${esc(t('role_' + m.role))}</span>
                        ${m.is_admin ? ` <span class="badge badge-navy" style="color:#FDE68A;">🛡️ Admin</span>` : ''}
                        ${!m.is_active ? ` <span class="badge badge-red">🚫 Banni</span>` : ''}<br/>
                        <span class="badge ${m.members_file_write ? 'badge-green' : 'badge-gold'}" style="margin-top:3px;">
                          ${m.members_file_write ? '✏️ Écriture Fichier' : '🔒 Lecture seule'}
                        </span>
                        ${m.can_validate_licenses ? `<br/><span class="badge badge-blue" style="margin-top:3px;">✓ Valide Licences</span>` : ''}
                        ${m.can_validate_member_cards ? `<br/><span class="badge badge-green" style="margin-top:3px;">✓ Valide Cartes de Service</span>` : ''}
                      </td>
                      <td style="white-space:nowrap;">
                        <button class="btn btn-primary btn-sm" onclick="ViewsModules.openMemberDossierModal(${m.id})">👁️ Dossier</button>
                        ${permissions.can_edit_members_file && !(user.role === 'secretaire_general' && ['president', 'vice_president'].includes(m.role)) ? `
                          <button class="btn btn-outline btn-sm" onclick="ViewsModules.openEditMemberModal(${m.id})">✏️ Modifier</button>
                        ` : ''}
                        ${isSvcMember && m.card_validation_status === 'pending_card_step1' && ['secretaire_general', 'secretaire_general_adjoint', 'directeur_technique', 'president_ligue'].includes(user.role) ? `
                          <button class="btn btn-success btn-sm" onclick="ViewsModules.memberCardStepDecision(${m.id}, 'card-step1', 'approve', '${esc(m.full_name)}')">✓ Valider Carte de Service (Étape 1)</button>
                          <button class="btn btn-danger btn-sm" onclick="ViewsModules.memberCardStepDecision(${m.id}, 'card-step1', 'reject', '${esc(m.full_name)}')">✗ Refuser</button>
                        ` : ''}
                        ${isSvcMember && m.card_validation_status === 'pending_card_step2' && ['secretaire_general', 'president', 'vice_president'].includes(user.role) ? `
                          <button class="btn btn-success btn-sm" onclick="ViewsModules.memberCardStepDecision(${m.id}, 'card-step2', 'approve', '${esc(m.full_name)}')">✓ Valider Carte de Service (Étape 2)</button>
                          <button class="btn btn-danger btn-sm" onclick="ViewsModules.memberCardStepDecision(${m.id}, 'card-step2', 'reject', '${esc(m.full_name)}')">✗ Refuser</button>
                        ` : ''}
                        ${isSvcMember && permissions.can_validate_member_cards && !['president', 'vice_president'].includes(m.role) && (permissions.is_admin || ['president', 'vice_president', 'secretaire_general', 'directeur_technique', 'admin_systeme'].includes(user.role)) ? `
                          <button class="btn btn-success btn-sm" onclick="ViewsModules.memberCardDecision(${m.id}, 'validate', '${esc(m.full_name)}')">✓ Valider Carte de Service</button>
                          <button class="btn btn-danger btn-sm" onclick="ViewsModules.memberCardDecision(${m.id}, '${m.card_validation_status === 'approved' ? 'invalidate' : 'refuse'}', '${esc(m.full_name)}')">✗ ${m.card_validation_status === 'approved' ? 'Invalider' : 'Refuser'} Carte de Service</button>
                        ` : ''}
                        ${isSvcMember && permissions.can_validate_presidency_cards && ['president', 'vice_president'].includes(m.role) ? `
                          <button class="btn btn-success btn-sm" onclick="ViewsModules.memberCardDecision(${m.id}, 'validate', '${esc(m.full_name)}')">✓ Valider Carte de Service (Admin Système)</button>
                          <button class="btn btn-danger btn-sm" onclick="ViewsModules.memberCardDecision(${m.id}, 'invalidate', '${esc(m.full_name)}')">✗ Invalider</button>
                        ` : ''}
                        ${permissions.is_admin ? `
                          <button class="btn btn-outline btn-sm" onclick='ViewsModules.openRoleModal(${JSON.stringify({
                            user_id: m.user_id,
                            name: m.full_name,
                            role: m.role,
                            access_mode: m.access_mode,
                            validator_approved: m.validator_approved,
                            can_validate_licenses: m.can_validate_licenses,
                            can_validate_member_cards: m.can_validate_member_cards,
                            is_active: m.is_active,
                            managed_club_id: m.managed_club_id
                          })}, ${JSON.stringify(catalog.clubs)})'>Droits</button>
                          ${m.user_id !== user.id ? `
                            <button class="btn ${m.is_admin ? 'btn-outline' : 'btn-gold'} btn-sm" onclick="ViewsModules.toggleUserAdmin(${m.user_id}, ${!m.is_admin}, '${esc(m.full_name)}')">
                              ${m.is_admin ? 'Retirer Admin' : '🛡️ Promouvoir Admin'}
                            </button>
                            <button class="btn ${m.is_active ? 'btn-danger' : 'btn-success'} btn-sm" onclick="ViewsModules.toggleBanUser(${m.user_id}, ${m.is_active}, '${esc(m.full_name)}')">
                              ${m.is_active ? '🚫 Bannir' : '✓ Débannir'}
                            </button>
                            <button class="btn btn-danger btn-sm" onclick="ViewsModules.deleteUserAccount(${m.user_id}, '${esc(m.full_name)}')">🗑️ Supprimer</button>
                          ` : ''}
                        ` : ''}
                      </td>
                    </tr>
                  `;
                  }).join('') || '<tr><td colspan="6" class="card-subtitle">Aucun dossier ne correspond à ce filtre.</td></tr>'}
                </tbody>
              </table>
            </div>
          `;
        } catch (err) {
          area.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
        }
      };

      // Quick Category chips
      container.querySelectorAll('#quick-cat-chips .chip-toggle').forEach((chip) => {
        chip.onclick = () => {
          container.querySelectorAll('#quick-cat-chips .chip-toggle').forEach((c) => c.classList.remove('selected'));
          chip.classList.add('selected');
          document.getElementById('m-cat').value = chip.dataset.cat === 'ALL' ? '' : chip.dataset.cat;
          loadFilteredMembers();
        };
      });

      // Quick Discipline chips (e.g. Salsa, Breaking, Latine...)
      container.querySelectorAll('#quick-disc-chips .chip-toggle').forEach((chip) => {
        chip.onclick = () => {
          const already = chip.classList.contains('selected');
          container.querySelectorAll('#quick-disc-chips .chip-toggle').forEach((c) => c.classList.remove('selected'));
          if (already) {
            document.getElementById('m-disc').value = '';
          } else {
            chip.classList.add('selected');
            document.getElementById('m-disc').value = chip.dataset.disc;
            if (!document.getElementById('m-cat').value) document.getElementById('m-cat').value = 'danseur';
          }
          loadFilteredMembers();
        };
      });

      document.getElementById('btn-run-member-query').onclick = loadFilteredMembers;
      document.getElementById('m-cat').onchange = loadFilteredMembers;
      document.getElementById('m-disc').onchange = loadFilteredMembers;
      document.getElementById('m-club').onchange = loadFilteredMembers;
      document.getElementById('m-search').onkeydown = (e) => { if (e.key === 'Enter') loadFilteredMembers(); };
      document.getElementById('btn-reset-member-query').onclick = () => this.renderMembers(container);
      // Immediately load ALL visible members in the database on open!
      loadFilteredMembers();
    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  },

  async openMemberDossierModal(profileId) {
    openModal(`<div class="card-title">Ouverture du dossier...</div>`);
    try {
      const m = await API.request(`/api/members/${profileId}`);
      const waDigits = (m.whatsapp_number || m.phone_primary || '').replace(/[^0-9]/g, '');
      openModal(`
        <div class="card-header">
          <div>
            <div class="card-title">Dossier Individuel — ${esc(m.full_name)} ${m.athlete_nickname ? '« ' + esc(m.athlete_nickname) + ' »' : ''}</div>
            <div class="card-subtitle">${esc(t('cat_' + m.profile_category))} ${m.sub_category ? '• ' + esc(m.sub_category) : ''}</div>
          </div>
          <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
        </div>
        <div style="display:flex;gap:14px;align-items:center;margin-bottom:14px;">
          ${m.photo_url ? `<img src="${esc(m.photo_url)}" class="avatar" />` : `<div class="avatar">${esc((m.first_name[0] || '') + (m.last_name[0] || ''))}</div>`}
          <div style="font-size:0.86rem;">
            ${m.license_number ? `<div><b>N° Licence :</b> <span style="color:var(--navy);font-weight:800;">${esc(m.license_number)}</span></div>` : ''}
            ${m.official_matricule ? `<div><b>Matricule Officiel :</b> <span style="color:var(--royal);font-weight:800;">${esc(m.official_matricule)}</span></div>` : ''}
            <div><b>Statut :</b> ${statusBadge(m.license_status)}</div>
            ${m.profile_category === 'direction'
              ? `<div><b>Instance :</b> Direction Nationale FECODAS</div>`
              : `${m.league_name ? `<div><b>Ligue :</b> ${esc(m.league_name)}</div>` : ''}<div><b>Club :</b> ${esc(m.club_name || 'FECODAS Direct')}</div>`}
          </div>
        </div>
        <div style="background:#F8FAFC;border:1px solid var(--border);border-radius:10px;padding:12px;font-size:0.84rem;line-height:1.75;">
          <div><b>Sexe / Naissance :</b> ${esc(m.gender || '—')} • ${fmtDate(m.birth_date)} (${esc(m.birth_city || '—')}) • ${esc(m.nationality || '—')}</div>
          ${m.profile_category !== 'direction' ? `<div><b>Résidence :</b> ${esc(m.residence_city || '—')} — ${esc(m.physical_address || '—')}</div>` : ''}
          <div><b>Email :</b> ${esc(m.email || '—')} • <b>Tél / WhatsApp :</b> ${esc(m.phone_primary || '—')} / ${esc(m.whatsapp_number || '—')}</div>
          <div><b>Pièce ID :</b> ${esc(m.id_doc_type || '—')} — <code>${esc(m.id_doc_number || 'Non renseigné')}</code></div>
          ${m.profile_category !== 'direction' ? `<div><b>Disciplines :</b> ${esc(m.disciplines.map((d) => d.name).join(', ') || '—')}</div>` : ''}
          ${m.profile_category !== 'direction' ? `<div><b>Niveau / Classement :</b> ${esc(m.level || '—')} • Classement : ${esc(m.national_ranking || '—')} (${esc(m.ranking_year || '—')}) • ID WDSF : ${esc(m.wdsf_license_id || '—')}</div>` : ''}
          ${m.federation_function ? `<div><b>Fonction :</b> ${esc(m.federation_function.replace(/\(Compte Privilégié\)/gi, '').trim())} • <b>Diplômes :</b> ${esc(m.qualifications || '—')}</div>` : ''}
          <div><b>Réseaux :</b> FB: ${esc(m.facebook_handle || '—')} • IG: ${esc(m.instagram_handle || '—')} • TikTok: ${esc(m.tiktok_handle || '—')}</div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px;">
          ${m.has_id_scan ? `<a class="btn btn-royal btn-sm" href="${API.downloadUrl('/api/members/' + m.id + '/id-document')}" target="_blank">🪪 Voir scan pièce ID chiffré</a>` : ''}
          ${waDigits ? `<a class="btn btn-success btn-sm" href="https://wa.me/${waDigits}" target="_blank">💬 Contacter sur WhatsApp</a>` : ''}
          ${m.email ? `<a class="btn btn-outline btn-sm" href="mailto:${esc(m.email)}">✉️ Envoyer Email</a>` : ''}
        </div>
      `);
    } catch (err) {
      closeModal();
      showToast(err.message, 'error');
    }
  },

  openRoleModal(target, clubs) {
    const roles = [
      'danseur', 'entraineur', 'coach_national', 'coach_adjoint',
      'president_ligue', 'secretaire_ligue', 'dt_ligue',
      'directeur_technique', 'directeur_technique_adjoint',
      'secretaire_general', 'secretaire_general_adjoint',
      'tresorier', 'president', 'vice_president', 'admin_systeme',
      'staff_technique', 'staff_medical', 'juge', 'interprete', 'observateur'
    ];
    openModal(`
      <div class="card-header">
        <div class="card-title">Droits d'accès — ${esc(target.name)}</div>
        <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
      </div>
      <form id="rbac-edit-form">
        <div class="form-group">
          <label class="form-label">Rôle Fédéral</label>
          <select class="form-control" name="role">
            ${roles.map((r) => `<option value="${r}" ${target.role === r ? 'selected' : ''}>${esc(t('role_' + r))}</option>`).join('')}
          </select>
        </div>
        <div class="form-group">
          <label class="form-label">Niveau de droits (Écriture vs Lecture seule)</label>
          <select class="form-control" name="access_mode">
            <option value="read_write" ${target.access_mode === 'read_write' ? 'selected' : ''}>✏️ Lecture &amp; Écriture (peut modifier / valider)</option>
            <option value="read_only" ${target.access_mode === 'read_only' ? 'selected' : ''}>🔒 Lecture seule uniquement (consultation sans écriture)</option>
          </select>
        </div>
        <div class="form-group">
          <label class="form-label">Club rattaché (si Entraîneur)</label>
          <select class="form-control" name="managed_club_id">
            <option value="">Aucun filtre club</option>
            ${clubs.map((c) => `<option value="${c.id}" ${target.managed_club_id === c.id ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}
          </select>
        </div>
        <div class="form-group">
          <label><input type="checkbox" name="can_validate_licenses" ${target.can_validate_licenses ? 'checked' : ''} /> <b>Droit de valider / invalider les Licences</b></label>
        </div>
        <div class="form-group">
          <label><input type="checkbox" name="can_validate_member_cards" ${target.can_validate_member_cards ? 'checked' : ''} /> <b>Droit de valider / invalider les Cartes de Membre</b></label>
        </div>
        <div class="form-group">
          <label><input type="checkbox" name="is_active" ${target.is_active ? 'checked' : ''} /> Compte actif</label>
        </div>
        <button class="btn btn-primary btn-block" type="submit">Appliquer les permissions RBAC</button>
      </form>
    `);
    document.getElementById('rbac-edit-form').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        const res = await API.request(`/api/members/users/${target.user_id}/role`, {
          method: 'PUT',
          body: JSON.stringify({
            role: fd.get('role'),
            access_mode: fd.get('access_mode'),
            can_validate_licenses: fd.get('can_validate_licenses') === 'on',
            can_validate_member_cards: fd.get('can_validate_member_cards') === 'on',
            validator_approved: (fd.get('can_validate_licenses') === 'on') || (fd.get('can_validate_member_cards') === 'on'),
            is_active: fd.get('is_active') === 'on',
            managed_club_id: fd.get('managed_club_id') ? parseInt(fd.get('managed_club_id'), 10) : null
          })
        });
        closeModal();
        showToast(`Droits mis à jour${res.official_matricule ? ' (Matricule : ' + res.official_matricule + ')' : ''}.`, 'success');
        this.renderMembers(document.getElementById('page-content'));
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
  },

  memberCardStepDecision(profileId, stepEndpoint, decision, memberName = '') {
    const isApprove = decision === 'approve';
    const stepLbl = stepEndpoint === 'card-step1' ? 'Étape 1' : 'Étape 2';
    openModal(`
      <div class="card-header">
        <div class="card-title">${isApprove ? '✓ Valider la Carte de Membre (' + stepLbl + ')' : '✗ Refuser la Carte de Membre (' + stepLbl + ')'}${memberName ? ' — ' + esc(memberName) : ''}</div>
        <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
      </div>
      <form id="card-step-form">
        <div class="form-group">
          <label class="form-label">${isApprove ? 'Observation (optionnel)' : 'Raison / Motif du refus * (obligatoire — envoyé au demandeur par Email/WhatsApp)'}</label>
          <textarea class="form-control" name="comment" ${isApprove ? '' : 'required'} placeholder="${isApprove ? 'Ex: Dossier conforme...' : 'Expliquez clairement la raison du refus...'}"></textarea>
        </div>
        <button class="btn ${isApprove ? 'btn-success' : 'btn-danger'} btn-block" type="submit">
          ${isApprove ? '✓ Confirmer la validation (' + stepLbl + ')' : '✗ Confirmer le refus &amp; Aviser le demandeur'}
        </button>
      </form>
    `);
    document.getElementById('card-step-form').onsubmit = async (e) => {
      e.preventDefault();
      const comment = (new FormData(e.target).get('comment') || '').trim();
      if (!isApprove && !comment) return showToast('Indiquez la raison du refus.', 'error');
      try {
        await API.request(`/api/licenses/member/${profileId}/${stepEndpoint}`, {
          method: 'POST',
          body: JSON.stringify({ decision, comment: comment || null })
        });
        closeModal();
        showToast(isApprove ? `Carte validée (${stepLbl}) et notifications envoyées !` : 'Demande de carte refusée et motif envoyé.', 'success');
        const cur = window.AppState.currentRoute;
        if (cur === 'messaging') this.renderMessaging(document.getElementById('page-content'));
        else if (cur === 'rights') this.renderRightsManager(document.getElementById('page-content'));
        else this.renderMembers(document.getElementById('page-content'));
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
  },

  memberCardDecision(profileId, decision, memberName = '') {
    const isValidate = decision === 'validate';
    const isRefuse = decision === 'refuse';
    openModal(`
      <div class="card-header">
        <div class="card-title">${isValidate ? '✓ Valider la Carte de Service' : (isRefuse ? '✗ Refuser la Carte de Service' : '✗ Invalider la Carte de Service')}${memberName ? ' — ' + esc(memberName) : ''}</div>
        <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
      </div>
      <form id="card-dec-form">
        <div class="form-group">
          <label class="form-label">${isValidate ? 'Observation (optionnel)' : 'Raison / Motif du refus ou de l\'invalidation * (envoyé au demandeur par Email/WhatsApp)'}</label>
          <textarea class="form-control" name="comment" ${isValidate ? '' : 'required'} placeholder="${isValidate ? 'Ex: Dossier conforme...' : 'Expliquez clairement la raison pour aviser le demandeur...'}"></textarea>
        </div>
        <button class="btn ${isValidate ? 'btn-success' : 'btn-danger'} btn-block" type="submit">
          ${isValidate ? '✓ Confirmer la validation de la Carte de Service' : '✗ Confirmer &amp; Aviser le demandeur'}
        </button>
      </form>
    `);
    document.getElementById('card-dec-form').onsubmit = async (e) => {
      e.preventDefault();
      const comment = (new FormData(e.target).get('comment') || '').trim();
      if (!isValidate && !comment) return showToast('Veuillez indiquer la raison du refus pour aviser le demandeur.', 'error');
      try {
        await API.request(`/api/licenses/member/${profileId}/card-decision`, {
          method: 'POST',
          body: JSON.stringify({ decision, comment: comment || null })
        });
        closeModal();
        showToast(isValidate ? 'Carte de Service validée et membre avisé !' : 'Refus / Invalidation enregistré et motif envoyé au membre.', 'success');
        const cur = window.AppState.currentRoute;
        const unifiedSlot = document.getElementById('unified-rights-slot');
        if (unifiedSlot) this.renderServiceCardsAndRights(unifiedSlot);
        else if (cur === 'rights') this.renderRightsManager(document.getElementById('page-content'));
        else if (cur === 'messaging') this.renderMessaging(document.getElementById('page-content'));
        else this.renderMembers(document.getElementById('page-content'));
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
  },

  async openEditMemberModal(profileId) {
    openModal(`<div class="card-title">Chargement du dossier pour modification...</div>`);
    try {
      const [m, catalog] = await Promise.all([
        API.request(`/api/members/${profileId}`),
        API.request('/api/members/catalog')
      ]);
      openModal(`
        <div class="card-header">
          <div>
            <div class="card-title">✏️ Modifier le dossier — ${esc(m.full_name)}</div>
            <div class="card-subtitle">Réservé exclusivement au Président, Vice-Président et Secrétaire Général</div>
          </div>
          <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
        </div>
        <form id="edit-member-file-form">
          <div class="grid-2">
            <div class="form-group">
              <label class="form-label">Prénom(s) *</label>
              <input class="form-control" name="first_name" value="${esc(m.first_name)}" required />
            </div>
            <div class="form-group">
              <label class="form-label">Nom *</label>
              <input class="form-control" name="last_name" value="${esc(m.last_name)}" required />
            </div>
          </div>
          <div class="grid-2">
            <div class="form-group">
              <label class="form-label">Fonction</label>
              <input class="form-control" name="federation_function" value="${esc((m.federation_function || '').replace(/\(Compte Privilégié\)/gi, '').trim())}" />
            </div>
            <div class="form-group">
              <label class="form-label">Ligue d'appartenance</label>
              <input class="form-control" name="league_name" list="edit-lg-list" value="${esc(m.league_name || '')}" />
              <datalist id="edit-lg-list">
                ${(catalog.leagues || []).map((l) => `<option value="${esc(l)}"></option>`).join('')}
              </datalist>
            </div>
          </div>
          <div class="grid-2">
            <div class="form-group">
              <label class="form-label">Ville</label>
              <input class="form-control" name="residence_city" value="${esc(m.residence_city || '')}" />
            </div>
            <div class="form-group">
              <label class="form-label">Niveau</label>
              <input class="form-control" name="level" value="${esc(m.level || '')}" />
            </div>
          </div>
          <button class="btn btn-primary btn-block" type="submit">Enregistrer les modifications</button>
        </form>
      `);
      document.getElementById('edit-member-file-form').onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await API.request(`/api/members/${profileId}`, {
            method: 'PUT',
            body: JSON.stringify({
              first_name: fd.get('first_name'),
              last_name: fd.get('last_name'),
              federation_function: fd.get('federation_function') || null,
              league_name: fd.get('league_name') || null,
              residence_city: fd.get('residence_city') || null,
              level: fd.get('level') || null
            })
          });
          closeModal();
          showToast('Dossier membre mis à jour dans le Fichier !', 'success');
          this.renderMembers(document.getElementById('page-content'));
        } catch (err) {
          showToast(err.message, 'error');
        }
      };
    } catch (err) {
      closeModal();
      showToast(err.message, 'error');
    }
  },

  // ---------------------------------------------------------------------------
  // 3B. CARTES DE SERVICE (ADMIN, STAFF, PRÉSIDENCE, VICE-PRÉSIDENCE) & DROITS
  // ---------------------------------------------------------------------------
  async renderServiceCardsAndRights(container) {
    const { user, permissions } = window.AppState.session;
    container.innerHTML = `<div class="card">Chargement des Cartes de Service (Administration, Staff &amp; Direction)...</div>`;
    try {
      const allMembers = await API.request('/api/members');
      const serviceHolders = allMembers.filter((m) => m.profile_category !== 'danseur' || m.role !== 'danseur');

      container.innerHTML = `
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">🪪 Cartes de Service — Administration, Staff, Présidence &amp; Vice-Présidence (${serviceHolders.length})</div>
              <div class="card-subtitle">
                Distinctes des Licences Athlètes : validées par la hiérarchie (<b>Président, Vice-Président, SG ou DTN</b>). Hachurées « EN COURS » tant que la hiérarchie n'a pas validé.
              </div>
            </div>
            <button class="btn btn-outline btn-sm" onclick="ViewsModules.renderServiceCardsAndRights(document.getElementById('unified-rights-slot') || document.getElementById('page-content'))">Actualiser</button>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Titulaire &amp; Instance</th>
                  <th>Catégorie &amp; Fonction</th>
                  <th>Matricule</th>
                  <th>Statut Carte de Service</th>
                  <th>Validation Hiérarchique</th>
                </tr>
              </thead>
              <tbody>
                ${serviceHolders.map((m) => {
                  const isPres = ['president', 'vice_president'].includes(m.role);
                  const cStatus = (m.card_validation_status && m.card_validation_status !== 'none') ? m.card_validation_status : m.license_status;
                  return `
                    <tr>
                      <td>
                        <b>${esc(m.full_name)}</b><br/>
                        <span style="font-size:0.75rem;color:var(--muted);">${m.profile_category === 'direction' ? 'Direction Nationale' : esc(m.league_name || m.club_name || 'National')} • ${esc(m.email || m.phone_primary || '—')}</span>
                      </td>
                      <td>
                        <span class="badge badge-navy">${esc(t('cat_' + m.profile_category))}</span><br/>
                        <span style="font-size:0.76rem;color:var(--muted);">${esc((m.federation_function || m.sub_category || t('role_' + m.role)).replace(/\(Compte Privilégié\)/gi, '').trim())}</span>
                      </td>
                      <td><b>${esc(m.official_matricule || 'En attente')}</b></td>
                      <td>${statusBadge(cStatus)}</td>
                      <td style="white-space:nowrap;">
                        ${!isPres && m.card_validation_status === 'pending_card_step1' && ['secretaire_general', 'secretaire_general_adjoint', 'directeur_technique', 'president_ligue'].includes(user.role) ? `
                          <button class="btn btn-success btn-sm" onclick="ViewsModules.memberCardStepDecision(${m.id}, 'card-step1', 'approve', '${esc(m.full_name)}')">✓ Étape 1</button>
                          <button class="btn btn-danger btn-sm" onclick="ViewsModules.memberCardStepDecision(${m.id}, 'card-step1', 'reject', '${esc(m.full_name)}')">✗ Refuser</button>
                        ` : ''}
                        ${!isPres && m.card_validation_status === 'pending_card_step2' && ['secretaire_general', 'president', 'vice_president'].includes(user.role) ? `
                          <button class="btn btn-success btn-sm" onclick="ViewsModules.memberCardStepDecision(${m.id}, 'card-step2', 'approve', '${esc(m.full_name)}')">✓ Étape 2</button>
                          <button class="btn btn-danger btn-sm" onclick="ViewsModules.memberCardStepDecision(${m.id}, 'card-step2', 'reject', '${esc(m.full_name)}')">✗ Refuser</button>
                        ` : ''}
                        ${!isPres && (permissions.is_admin || ['president', 'vice_president', 'secretaire_general', 'directeur_technique', 'admin_systeme'].includes(user.role)) ? `
                          <button class="btn btn-success btn-sm" onclick="ViewsModules.memberCardDecision(${m.id}, 'validate', '${esc(m.full_name)}')">✓ Valider</button>
                          <button class="btn btn-danger btn-sm" onclick="ViewsModules.memberCardDecision(${m.id}, '${cStatus === 'approved' ? 'invalidate' : 'refuse'}', '${esc(m.full_name)}')">✗ ${cStatus === 'approved' ? 'Invalider' : 'Refuser'}</button>
                        ` : ''}
                        ${isPres && permissions.can_validate_presidency_cards ? `
                          <button class="btn btn-success btn-sm" onclick="ViewsModules.memberCardDecision(${m.id}, 'validate', '${esc(m.full_name)}')">✓ Valider (Admin Système)</button>
                          <button class="btn btn-danger btn-sm" onclick="ViewsModules.memberCardDecision(${m.id}, 'invalidate', '${esc(m.full_name)}')">✗ Invalider</button>
                        ` : (isPres ? `<span class="badge badge-gold">★ Direction Nationale</span>` : '')}
                      </td>
                    </tr>
                  `;
                }).join('') || '<tr><td colspan="5" class="card-subtitle">Aucune Carte de Service enregistrée dans votre périmètre.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
        ${permissions.can_manage_rights ? `<div id="embedded-rights-matrix"></div>` : ''}
      `;

      if (permissions.can_manage_rights) {
        const slot = document.getElementById('embedded-rights-matrix');
        if (slot) await this.renderRightsManager(slot);
      }
    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  },

  async renderRightsManager(container) {
    container.innerHTML = `<div class="card">Chargement du Fichier des Droits &amp; Validations...</div>`;
    try {
      const items = await API.request('/api/members/rights');

      container.innerHTML = `
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">🔑 Fichier d'Attribution des Droits &amp; Validations (Président / Vice-Président)</div>
              <div class="card-subtitle">Octroyez ou retirez en 1 clic le droit de valider/invalider les licences et les Cartes de Service</div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <a class="btn btn-success btn-sm" href="${API.downloadUrl('/api/members/rights/export/excel')}" target="_blank">📊 Exporter le Fichier Droits (.xlsx)</a>
              <button class="btn btn-outline btn-sm" onclick="ViewsModules.renderRightsManager(document.getElementById('page-content'))">Actualiser</button>
            </div>
          </div>

          <div class="alert" style="font-size:0.83rem;line-height:1.55;">
            <b>Règles de gouvernance FECODAS :</b><br/>
            • <b>Écriture / Modification du Fichier Membres :</b> strictement réservée au <b>Président</b>, au <b>Vice-Président</b> et au <b>Secrétaire Général (SG)</b>. Tous les autres membres sont en <b>Lecture seule</b>.<br/>
            • <b>Validation Licences, Cartes de Service &amp; Compétitions :</b> hiérarchie habilitée (<b>Président, Vice-Président, SG, DTN</b> + validateurs autorisés).<br/>
            • Utilisez les boutons ci-dessous pour <b>octroyer ou retirer</b> à un membre le droit de <b>valider / invalider les licences</b> ou les <b>Cartes de Service</b>.
          </div>

          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px;">
            <input class="form-control" id="rights-search" placeholder="Filtrer par nom, rôle, ligue, fonction..." style="max-width:340px;" />
          </div>

          <div id="rights-table-wrap"></div>
        </div>
      `;

      const drawRightsTable = () => {
        const q = (document.getElementById('rights-search')?.value || '').trim().toLowerCase();
        const filtered = items.filter((it) => !q || `${it.full_name} ${it.role} ${it.function} ${it.league_name || ''} ${it.email || ''}`.toLowerCase().includes(q));
        document.getElementById('rights-table-wrap').innerHTML = `
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Membre &amp; Ligue</th>
                  <th>Rôle &amp; Fonction</th>
                  <th>Fichier Membres</th>
                  <th>Droit Validation / Invalidation Licences</th>
                  <th>Droit Validation / Invalidation Cartes de Service</th>
                  <th>Statut Carte de Service</th>
                </tr>
              </thead>
              <tbody>
                ${filtered.map((it) => {
                  const isTop = ['president', 'vice_president'].includes(it.role);
                  return `
                    <tr>
                      <td>
                        <b>${esc(it.full_name)}</b><br/>
                        <span style="font-size:0.75rem;color:var(--muted);">${esc(it.league_name || 'National')} • ${esc(it.email || it.phone || '—')}</span>
                      </td>
                      <td>
                        <span class="badge badge-navy">${esc(t('role_' + it.role))}</span>
                        ${it.is_admin ? ` <span class="badge badge-gold">🛡️ Admin</span>` : ''}<br/>
                        <span style="font-size:0.76rem;color:var(--muted);">${esc(it.function)}</span>
                      </td>
                      <td>
                        <span class="badge ${it.members_file_write ? 'badge-green' : 'badge-gold'}">
                          ${it.members_file_write ? '✏️ Écriture (Prés/VP/SG)' : '🔒 Lecture seule'}
                        </span>
                      </td>
                      <td>
                        ${isTop ? `<span class="badge badge-green">★ Permanent</span>` : `
                          <button class="btn btn-sm ${it.can_validate_licenses ? 'btn-success' : 'btn-outline'}"
                            onclick="ViewsModules.toggleMemberRight(${it.user_id}, 'can_validate_licenses', ${!it.can_validate_licenses})">
                            ${it.can_validate_licenses ? '✓ Octroyé (Retirer)' : '✗ Non (Octroyer)'}
                          </button>
                        `}
                      </td>
                      <td>
                        ${isTop ? `<span class="badge badge-green">★ Permanent</span>` : `
                          <button class="btn btn-sm ${it.can_validate_member_cards ? 'btn-success' : 'btn-outline'}"
                            onclick="ViewsModules.toggleMemberRight(${it.user_id}, 'can_validate_member_cards', ${!it.can_validate_member_cards})">
                            ${it.can_validate_member_cards ? '✓ Octroyé (Retirer)' : '✗ Non (Octroyer)'}
                          </button>
                        `}
                      </td>
                      <td style="white-space:nowrap;">
                        ${statusBadge(it.license_status)}
                        ${!isTop ? `
                          <button class="btn btn-sm btn-success" style="margin-left:4px;"
                            onclick="ViewsModules.memberCardDecision(${it.profile_id}, 'validate', '${esc(it.full_name)}')">✓ Valider</button>
                          <button class="btn btn-sm btn-danger" style="margin-left:2px;"
                            onclick="ViewsModules.memberCardDecision(${it.profile_id}, '${it.license_status === 'approved' ? 'invalidate' : 'refuse'}', '${esc(it.full_name)}')">✗ ${it.license_status === 'approved' ? 'Invalider' : 'Refuser'}</button>
                        ` : ''}
                      </td>
                    </tr>
                  `;
                }).join('') || '<tr><td colspan="6" class="card-subtitle">Aucun membre trouvé.</td></tr>'}
              </tbody>
            </table>
          </div>
        `;
      };

      document.getElementById('rights-search').oninput = drawRightsTable;
      drawRightsTable();
    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  },

  async toggleUserAdmin(userId, makeAdmin, memberName) {
    const ok = confirm(makeAdmin
      ? `Promouvoir ${memberName} en mode ADMINISTRATEUR (accès complet : bannir, supprimer, promouvoir, Paiements & Trésorerie) ?`
      : `Retirer les privilèges ADMINISTRATEUR à ${memberName} ?`);
    if (!ok) return;
    try {
      await API.request(`/api/members/users/${userId}/admin`, {
        method: 'POST',
        body: JSON.stringify({ is_admin: makeAdmin })
      });
      showToast(makeAdmin ? `${memberName} est maintenant Administrateur 🛡️ !` : `Droits Administrateur retirés à ${memberName}.`, 'success');
      this.renderMembers(document.getElementById('page-content'));
    } catch (err) {
      showToast(err.message, 'error');
    }
  },

  toggleBanUser(userId, banNow, memberName) {
    if (!banNow) {
      API.request(`/api/members/users/${userId}/ban`, {
        method: 'POST',
        body: JSON.stringify({ banned: false, reason: 'Réactivation par un Administrateur.' })
      }).then(() => {
        showToast(`${memberName} a été débanni et réactivé.`, 'success');
        this.renderMembers(document.getElementById('page-content'));
      }).catch((err) => showToast(err.message, 'error'));
      return;
    }
    openModal(`
      <div class="card-header">
        <div class="card-title">🚫 Bannir ${esc(memberName)}</div>
        <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
      </div>
      <form id="ban-user-form">
        <div class="form-group">
          <label class="form-label">Motif du bannissement * (le compte sera bloqué immédiatement)</label>
          <textarea class="form-control" name="reason" required placeholder="Indiquez la raison du bannissement..."></textarea>
        </div>
        <button class="btn btn-danger btn-block" type="submit">🚫 Confirmer le bannissement</button>
      </form>
    `);
    document.getElementById('ban-user-form').onsubmit = async (e) => {
      e.preventDefault();
      const reason = (new FormData(e.target).get('reason') || '').trim();
      try {
        await API.request(`/api/members/users/${userId}/ban`, {
          method: 'POST',
          body: JSON.stringify({ banned: true, reason })
        });
        closeModal();
        showToast(`${memberName} a été banni.`, 'success');
        this.renderMembers(document.getElementById('page-content'));
      } catch (err) {
        showToast(err.message, 'error');
      }
    };
  },

  async deleteUserAccount(userId, memberName) {
    const ok = confirm(`⚠️ ATTENTION : Supprimer DÉFINITIVEMENT le compte et tout le dossier de ${memberName} de la base de données ? Cette action est irréversible.`);
    if (!ok) return;
    try {
      await API.request(`/api/members/users/${userId}`, { method: 'DELETE' });
      showToast(`Compte de ${memberName} supprimé définitivement.`, 'success');
      this.renderMembers(document.getElementById('page-content'));
    } catch (err) {
      showToast(err.message, 'error');
    }
  },

  async toggleMemberRight(userId, field, newValue) {
    try {
      const body = {};
      body[field] = newValue;
      await API.request(`/api/members/users/${userId}/rights`, {
        method: 'PUT',
        body: JSON.stringify(body)
      });
      const label = field === 'can_validate_licenses' ? 'Droit de validation des licences' : 'Droit de validation des cartes de service';
      showToast(`${label} ${newValue ? 'octroyé ✓' : 'retiré ✗'} !`, 'success');
      this.renderRightsManager(document.getElementById('unified-rights-slot') || document.getElementById('page-content'));
    } catch (err) {
      showToast(err.message, 'error');
    }
  },

  async approveOfficialAccount(userId, role, approved, memberName = '') {
    if (!approved) {
      openModal(`
        <div class="card-header">
          <div class="card-title">✗ Refuser la demande de compte / carte${memberName ? ' — ' + esc(memberName) : ''}</div>
          <button class="btn btn-outline btn-sm" onclick="closeModal()">✕</button>
        </div>
        <form id="refuse-acc-form">
          <div class="form-group">
            <label class="form-label">Raison du refus * (obligatoire — sera envoyée au demandeur par Email/WhatsApp)</label>
            <textarea class="form-control" name="comment" required placeholder="Ex: Pièce manquante, fonction non reconnue, ligue incorrecte..."></textarea>
          </div>
          <button class="btn btn-danger btn-block" type="submit">✗ Confirmer le refus &amp; Aviser le demandeur</button>
        </form>
      `);
      document.getElementById('refuse-acc-form').onsubmit = async (e) => {
        e.preventDefault();
        const comment = (new FormData(e.target).get('comment') || '').trim();
        if (!comment) return showToast('Indiquez la raison du refus.', 'error');
        try {
          await API.request(`/api/members/users/${userId}/approve-account`, {
            method: 'POST',
            body: JSON.stringify({ approved: false, role, comment })
          });
          closeModal();
          showToast('Demande refusée et motif envoyé au demandeur (Email / WhatsApp).', 'success');
          if (window.AppState.currentRoute === 'messaging') this.renderMessaging(document.getElementById('page-content'));
          else this.renderMembers(document.getElementById('page-content'));
        } catch (err) {
          showToast(err.message, 'error');
        }
      };
      return;
    }
    try {
      const res = await API.request(`/api/members/users/${userId}/approve-account`, {
        method: 'POST',
        body: JSON.stringify({ approved: true, role })
      });
      showToast(`Compte officiel & carte validés (${res.role})${res.official_matricule ? ' • Matricule ' + res.official_matricule : ''} ! Confirmation envoyée.`, 'success');
      if (window.AppState.currentRoute === 'messaging') this.renderMessaging(document.getElementById('page-content'));
      else this.renderMembers(document.getElementById('page-content'));
    } catch (err) {
      showToast(err.message, 'error');
    }
  },

  async toggleValidatorApproval(userId, approved) {
    try {
      const res = await API.request(`/api/members/users/${userId}/approve-validator`, {
        method: 'POST',
        body: JSON.stringify({ approved })
      });
      showToast(approved
        ? `Validateur habilité par la Présidence${res.official_matricule ? ' — ' + res.official_matricule : ''} !`
        : 'Habilitation de validateur révoquée.', 'success');
      this.renderMembers(document.getElementById('page-content'));
    } catch (err) {
      showToast(err.message, 'error');
    }
  },

  // ---------------------------------------------------------------------------
  // 4. BULK MESSAGING & EMAIL / WHATSAPP OUTBOX
  // ---------------------------------------------------------------------------
  async renderMessaging(container) {
    const { permissions } = window.AppState.session;
    container.innerHTML = `<div class="card">Chargement de la messagerie...</div>`;
    try {
      const [catalog, outbox, events] = await Promise.all([
        API.request('/api/members/catalog'),
        API.request('/api/messaging/outbox?limit=40'),
        API.request('/api/events')
      ]);

      container.innerHTML = `
        ${permissions.can_send_messages ? `
          <div class="card">
            <div class="card-header">
              <div>
                <div class="card-title">Communication Groupée Ciblée (Email &amp; WhatsApp)</div>
                <div class="card-subtitle">Diffusez des convocations, rappels de compétition ou annonces officielles</div>
              </div>
            </div>
            <form id="broadcast-form">
              <div class="grid-3">
                <div class="form-group">
                  <label class="form-label">Audience cible *</label>
                  <select class="form-control" name="target_audience" id="bc-audience">
                    <option value="all">Tous les membres</option>
                    <option value="dancers_staff">Tous les danseurs + Staff</option>
                    <option value="dancers">Danseurs uniquement</option>
                    <option value="staff">Staff Technique uniquement</option>
                    <option value="medical">Staff Médical uniquement</option>
                    <option value="direction">Direction uniquement</option>
                    <option value="discipline">Par discipline (ex: Breaking)</option>
                    <option value="club">Par club / groupe</option>
                    <option value="event">Participants d'un événement</option>
                  </select>
                </div>
                <div class="form-group" id="bc-filter-box" style="display:none;">
                  <label class="form-label">Filtre précis</label>
                  <select class="form-control" name="filter_value" id="bc-filter-val"></select>
                </div>
                <div class="form-group">
                  <label class="form-label">Canal d'envoi *</label>
                  <select class="form-control" name="channel">
                    <option value="both">Email + WhatsApp</option>
                    <option value="whatsapp">WhatsApp uniquement</option>
                    <option value="email">Email uniquement</option>
                  </select>
                </div>
              </div>
              <div id="bc-preview-badge" class="alert" style="padding:8px 12px;font-size:0.82rem;">Calcul des destinataires...</div>
              <div class="form-group">
                <label class="form-label">Objet *</label>
                <input class="form-control" name="subject" required placeholder="Ex: Convocation Présélections Nationales Breaking" />
              </div>
              <div class="form-group">
                <label class="form-label">Message *</label>
                <textarea class="form-control" name="body" required placeholder="Rédigez votre message officiel..."></textarea>
              </div>
              <button class="btn btn-primary" type="submit">Envoyer la communication groupée</button>
            </form>
            <div id="bc-wa-results" style="margin-top:12px;"></div>
          </div>
        ` : ''}

        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Boîte d'envoi &amp; Notifications (Email &amp; WhatsApp)</div>
              <div class="card-subtitle">Historique en direct des emails de validation (DT / Président), confirmations et liens WhatsApp</div>
            </div>
            <button class="btn btn-outline btn-sm" onclick="ViewsModules.renderMessaging(document.getElementById('page-content'))">Actualiser</button>
          </div>
          ${outbox.map((n) => `
            <div style="border:1px solid var(--border);border-radius:10px;padding:12px;margin-bottom:10px;background:#FCFDFE;">
              <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                <div>
                  <span class="badge ${n.channel === 'whatsapp' ? 'badge-green' : 'badge-navy'}">${n.channel === 'whatsapp' ? '💬 WhatsApp' : '✉️ Email'}</span>
                  <b>${esc(n.subject || 'Notification FECODAS')}</b>
                  <span style="font-size:0.78rem;color:var(--muted);">→ ${esc(n.recipient_name || '')} (${esc(n.recipient_address)})</span>
                </div>
                <span style="font-size:0.74rem;color:var(--muted);">${fmtDateTime(n.created_at)} • ${esc(n.status)}</span>
              </div>
              <div style="font-size:0.83rem;color:#334155;margin-top:6px;white-space:pre-line;">${esc(n.body)}</div>
              <div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap;align-items:center;">
                ${n.action_context && n.action_context.type === 'license_step1' ? `
                  <button class="btn btn-success btn-sm" onclick="ViewsCore.openDecisionModal(${n.action_context.target_id}, 'validate-step1', 'Valider la licence #${n.action_context.target_id} — ${esc(n.action_context.member_name)}', 'approve')">✓ Valider la Licence</button>
                  <button class="btn btn-danger btn-sm" onclick="ViewsCore.openDecisionModal(${n.action_context.target_id}, 'validate-step1', 'Refuser la licence #${n.action_context.target_id} — ${esc(n.action_context.member_name)}', 'reject')">✗ Refuser (avec motif)</button>
                ` : ''}
                ${n.action_context && n.action_context.type === 'license_step2' ? `
                  <button class="btn btn-success btn-sm" onclick="ViewsCore.openDecisionModal(${n.action_context.target_id}, 'validate-step2', 'Valider la licence #${n.action_context.target_id} — ${esc(n.action_context.member_name)}', 'approve')">✓ Valider la Licence</button>
                  <button class="btn btn-danger btn-sm" onclick="ViewsCore.openDecisionModal(${n.action_context.target_id}, 'validate-step2', 'Refuser la licence #${n.action_context.target_id} — ${esc(n.action_context.member_name)}', 'reject')">✗ Refuser (avec motif)</button>
                ` : ''}
                ${n.action_context && n.action_context.type === 'official_account' ? `
                  <button class="btn btn-success btn-sm" onclick="ViewsModules.approveOfficialAccount(${n.action_context.target_id}, '${esc(n.action_context.requested_role)}', true, '${esc(n.action_context.member_name)}')">✓ Valider Compte &amp; Carte de Service</button>
                  <button class="btn btn-danger btn-sm" onclick="ViewsModules.approveOfficialAccount(${n.action_context.target_id}, '${esc(n.action_context.requested_role)}', false, '${esc(n.action_context.member_name)}')">✗ Refuser (avec motif)</button>
                ` : ''}
                ${n.action_context && n.action_context.type === 'member_card_step1' ? `
                  <button class="btn btn-success btn-sm" onclick="ViewsModules.memberCardStepDecision(${n.action_context.profile_id}, 'card-step1', 'approve', '${esc(n.action_context.member_name)}')">✓ Valider Carte de Service (Étape 1)</button>
                  <button class="btn btn-danger btn-sm" onclick="ViewsModules.memberCardStepDecision(${n.action_context.profile_id}, 'card-step1', 'reject', '${esc(n.action_context.member_name)}')">✗ Refuser (avec motif)</button>
                ` : ''}
                ${n.action_context && n.action_context.type === 'member_card_step2' ? `
                  <button class="btn btn-success btn-sm" onclick="ViewsModules.memberCardStepDecision(${n.action_context.profile_id}, 'card-step2', 'approve', '${esc(n.action_context.member_name)}')">✓ Valider Carte de Service (Étape 2)</button>
                  <button class="btn btn-danger btn-sm" onclick="ViewsModules.memberCardStepDecision(${n.action_context.profile_id}, 'card-step2', 'reject', '${esc(n.action_context.member_name)}')">✗ Refuser (avec motif)</button>
                ` : ''}
                ${n.action_context && n.action_context.type === 'member_card_presidency' ? `
                  <button class="btn btn-success btn-sm" onclick="ViewsModules.memberCardDecision(${n.action_context.profile_id}, 'validate', '${esc(n.action_context.member_name)}')">✓ Valider (Admin Système)</button>
                  <button class="btn btn-danger btn-sm" onclick="ViewsModules.memberCardDecision(${n.action_context.profile_id}, 'refuse', '${esc(n.action_context.member_name)}')">✗ Refuser (avec motif)</button>
                ` : ''}
                ${n.action_context && n.action_context.type === 'event_reg' ? `
                  <button class="btn btn-success btn-sm" onclick="ViewsModules.updateRegStatus(${n.action_context.target_id}, 'inscrit', ${n.action_context.event_id}, '${esc(n.action_context.event_title)}')">✓ Valider Inscription Compétition</button>
                  <button class="btn btn-danger btn-sm" onclick="ViewsModules.refuseEventRegistration(${n.action_context.target_id}, ${n.action_context.event_id}, '${esc(n.action_context.event_title)}', '${esc(n.action_context.member_name)}')">✗ Refuser (avec motif)</button>
                ` : ''}
                ${n.whatsapp_link ? `<a class="btn btn-outline btn-sm" href="${esc(n.whatsapp_link)}" target="_blank">💬 Ouvrir WhatsApp</a>` : ''}
                ${n.action_url ? `<a class="btn btn-gold btn-sm" href="${esc(n.action_url)}">🔗 Ouvrir le lien</a>` : ''}
              </div>
            </div>
          `).join('') || '<p class="card-subtitle">Aucune notification enregistrée.</p>'}
        </div>
      `;

      if (permissions.can_send_messages) {
        const audSel = document.getElementById('bc-audience');
        const filterBox = document.getElementById('bc-filter-box');
        const filterSel = document.getElementById('bc-filter-val');

        const refreshPreview = async () => {
          const aud = audSel.value;
          const fv = filterBox.style.display === 'none' ? '' : filterSel.value;
          const prev = await API.request(`/api/messaging/preview?target_audience=${encodeURIComponent(aud)}&filter_value=${encodeURIComponent(fv)}`);
          document.getElementById('bc-preview-badge').innerHTML =
            `🎯 Destinataires ciblés : <b>${prev.count} membre(s)</b> ${prev.sample.length ? '— ' + prev.sample.slice(0, 5).map((s) => esc(s.name)).join(', ') : ''}`;
        };

        audSel.onchange = () => {
          const v = audSel.value;
          if (v === 'discipline') {
            filterBox.style.display = 'block';
            filterSel.innerHTML = catalog.disciplines.map((d) => `<option value="${d.id}">${esc(d.name)}</option>`).join('');
          } else if (v === 'club') {
            filterBox.style.display = 'block';
            filterSel.innerHTML = catalog.clubs.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join('');
          } else if (v === 'event') {
            filterBox.style.display = 'block';
            filterSel.innerHTML = events.map((ev) => `<option value="${ev.id}">${esc(ev.title)}</option>`).join('');
          } else {
            filterBox.style.display = 'none';
            filterSel.innerHTML = '';
          }
          refreshPreview();
        };
        filterSel.onchange = refreshPreview;
        refreshPreview();

        document.getElementById('broadcast-form').onsubmit = async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            const res = await API.request('/api/messaging/broadcast', {
              method: 'POST',
              body: JSON.stringify({
                target_audience: fd.get('target_audience'),
                filter_value: filterBox.style.display === 'none' ? null : fd.get('filter_value'),
                channel: fd.get('channel'),
                subject: fd.get('subject'),
                body: fd.get('body')
              })
            });
            showToast(`Message diffusé à ${res.recipient_count} destinataire(s) !`, 'success');
            this.renderMessaging(container);
          } catch (err) {
            showToast(err.message, 'error');
          }
        };
      }
    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  },

  // ---------------------------------------------------------------------------
  // 5. ADMIN SETTINGS (Official Emails DT / President / SG, Workflow, Backup) & AUDIT LOGS
  // ---------------------------------------------------------------------------
  async renderAdmin(container) {
    const { permissions } = window.AppState.session;
    container.innerHTML = `<div class="card">Chargement des paramètres et journaux d'audit...</div>`;
    try {
      const [cfg, logs] = await Promise.all([
        API.request('/api/admin/settings'),
        API.request('/api/admin/audit-logs?limit=60')
      ]);
      const roAttr = permissions.can_admin ? '' : 'disabled';

      container.innerHTML = `
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Paramètres Officiels FECODAS (Emails Validation, Workflow &amp; Tarifs)</div>
              <div class="card-subtitle">Configurez les emails &amp; WhatsApp du Président et du Directeur Technique pour les réponses et validations</div>
            </div>
            ${permissions.can_admin ? `<button class="btn btn-royal btn-sm" id="btn-trigger-backup">💾 Sauvegarde Base de Données</button>` : ''}
          </div>
          <form id="admin-settings-form">
            <div class="form-group">
              <label class="form-label">Email Officiel de la Fédération (FECODAS) *</label>
              <input class="form-control" name="federation_email" type="email" value="${esc(cfg.federation_email || 'contact.fecodas@gmail.com')}" ${roAttr} />
            </div>
            <div class="grid-2">
              <div class="form-group">
                <label class="form-label">Email Officiel du Président *</label>
                <input class="form-control" name="president_email" value="${esc(cfg.president_email)}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">WhatsApp / Téléphone Président</label>
                <input class="form-control" name="president_phone" value="${esc(cfg.president_phone)}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Email Officiel du Vice-Président *</label>
                <input class="form-control" name="vice_president_email" value="${esc(cfg.vice_president_email || 'tmateta.feco@gmail.com')}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">WhatsApp / Téléphone Vice-Président</label>
                <input class="form-control" name="vice_president_phone" value="${esc(cfg.vice_president_phone || '+33628094966')}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Email Officiel du Directeur Technique (DT — Étape 1) *</label>
                <input class="form-control" name="technical_director_email" value="${esc(cfg.technical_director_email)}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">WhatsApp / Téléphone Directeur Technique (DT)</label>
                <input class="form-control" name="technical_director_phone" value="${esc(cfg.technical_director_phone)}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Email Coach National (Étape 1)</label>
                <input class="form-control" name="coach_email" value="${esc(cfg.coach_email || 'coach.national@fecodas.cd')}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">WhatsApp / Téléphone Coach National</label>
                <input class="form-control" name="coach_phone" value="${esc(cfg.coach_phone || '+243810000005')}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Email Secrétaire Général (SG)</label>
                <input class="form-control" name="sg_email" value="${esc(cfg.sg_email)}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Téléphone / WhatsApp Secrétaire Général</label>
                <input class="form-control" name="sg_phone" value="${esc(cfg.sg_phone)}" ${roAttr} />
              </div>
            </div>

            <div class="grid-3">
              <div class="form-group">
                <label class="form-label">Tarif Licence Annuelle (USD)</label>
                <input class="form-control" type="number" name="license_fee_usd" value="${cfg.license_fee_usd}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Cotisation Annuelle (USD)</label>
                <input class="form-control" type="number" name="annual_membership_fee_usd" value="${cfg.annual_membership_fee_usd}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Circuit de validation des licences</label>
                <select class="form-control" name="require_sg_step" ${roAttr}>
                  <option value="false" ${!cfg.require_sg_step ? 'selected' : ''}>Double validation (DT → Président + copie SG)</option>
                  <option value="true" ${cfg.require_sg_step ? 'selected' : ''}>Triple validation obligatoire (DT → SG → Président)</option>
                </select>
              </div>
            </div>

            <div class="grid-2">
              <div class="form-group">
                <label class="form-label">Banque Officielle FECODAS</label>
                <input class="form-control" name="bank_name" value="${esc(cfg.bank_name)}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Titulaire du Compte Bancaire</label>
                <input class="form-control" name="bank_holder" value="${esc(cfg.bank_holder || 'FEDERATION CONGOLAISE DE DANSES SPORTIVES')}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Numéro de Compte Courant (USD)</label>
                <input class="form-control" name="bank_account" value="${esc(cfg.bank_account || '00011150-511200274619204')}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Code SWIFT / BIC</label>
                <input class="form-control" name="bank_swift" value="${esc(cfg.bank_swift || 'BCDCCDKIXXX')}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Banque Correspondante (USD)</label>
                <input class="form-control" name="bank_corresp_usd" value="${esc(cfg.bank_corresp_usd || 'CITI BANK US — SWIFT : CITIUS33XXX')}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Banque Correspondante (EUR / ZAR / GBP / CHF)</label>
                <input class="form-control" name="bank_corresp_eur" value="${esc(cfg.bank_corresp_eur || 'COMMERZBANK — SWIFT : COBADEFFXXX')}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Lien Officiel Infos WDSF</label>
                <input class="form-control" name="wdsf_info_url" value="${esc(cfg.wdsf_info_url || 'https://www.worlddancesport.org/')}" ${roAttr} />
              </div>
              <div class="form-group">
                <label class="form-label">Lien Officiel Calendrier WDSF</label>
                <input class="form-control" name="wdsf_calendar_url" value="${esc(cfg.wdsf_calendar_url || 'https://www.worlddancesport.org/Calendar/Competition')}" ${roAttr} />
              </div>
            </div>

            <div class="form-group" style="background:#F8FAFC;border:1px solid var(--border);border-radius:10px;padding:12px 14px;">
              <label class="form-label">Google OAuth 2.0 — Client ID (Connexion Google officielle)</label>
              <input class="form-control" name="google_client_id" value="${esc(cfg.google_client_id || '')}" placeholder="Ex: 1234567890-xxxxx.apps.googleusercontent.com (laisser vide = mode local)" ${roAttr} />
              <div style="font-size:0.76rem;color:var(--muted);margin-top:5px;">
                Dans <b>Google Cloud Console → Identifiants → ID client OAuth 2.0 (Application Web)</b>, ajoutez comme origine JavaScript autorisée : <code>${esc(window.location.origin)}</code> (et votre domaine de production).
              </div>
            </div>

            ${permissions.can_admin ? `<button class="btn btn-primary" type="submit">Enregistrer les paramètres fédéraux</button>` : ''}
          </form>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Journal d'Audit Horodaté (Traçabilité Complète)</div>
              <div class="card-subtitle">Historique immuable des validations, paiements, accès pièces ID et modifications RBAC</div>
            </div>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Horodatage</th><th>Acteur &amp; Rôle</th><th>Action</th><th>Détails</th></tr></thead>
              <tbody>
                ${logs.map((l) => `
                  <tr>
                    <td style="white-space:nowrap;font-size:0.78rem;">${fmtDateTime(l.created_at)}</td>
                    <td><b>${esc(l.actor_name)}</b><br/><span class="badge badge-gray">${esc(l.actor_role)}</span></td>
                    <td><span class="badge badge-navy">${esc(l.action)}</span></td>
                    <td style="font-size:0.82rem;">${esc(l.details || '—')}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;

      if (permissions.can_admin) {
        document.getElementById('admin-settings-form').onsubmit = async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            await API.request('/api/admin/settings', {
              method: 'PUT',
              body: JSON.stringify({
                federation_email: fd.get('federation_email'),
                president_email: fd.get('president_email'),
                president_phone: fd.get('president_phone'),
                vice_president_email: fd.get('vice_president_email'),
                vice_president_phone: fd.get('vice_president_phone'),
                technical_director_email: fd.get('technical_director_email'),
                technical_director_phone: fd.get('technical_director_phone'),
                sg_email: fd.get('sg_email'),
                sg_phone: fd.get('sg_phone'),
                coach_email: fd.get('coach_email'),
                coach_phone: fd.get('coach_phone'),
                license_fee_usd: parseFloat(fd.get('license_fee_usd')),
                annual_membership_fee_usd: parseFloat(fd.get('annual_membership_fee_usd')),
                require_sg_step: fd.get('require_sg_step') === 'true',
                bank_name: fd.get('bank_name'),
                bank_holder: fd.get('bank_holder'),
                bank_account: fd.get('bank_account'),
                bank_iban: `${fd.get('bank_account')} (USD)`,
                bank_swift: fd.get('bank_swift'),
                bank_corresp_usd: fd.get('bank_corresp_usd'),
                bank_corresp_eur: fd.get('bank_corresp_eur'),
                wdsf_info_url: fd.get('wdsf_info_url'),
                wdsf_calendar_url: fd.get('wdsf_calendar_url'),
                google_client_id: fd.get('google_client_id')
              })
            });
            await window.refreshSession();
            showToast('Paramètres fédéraux enregistrés !', 'success');
          } catch (err) {
            showToast(err.message, 'error');
          }
        };

        document.getElementById('btn-trigger-backup').onclick = async () => {
          try {
            const res = await API.request('/api/admin/backup', { method: 'POST' });
            showToast(`Sauvegarde créée : ${res.filename}`, 'success');
            window.open(API.downloadUrl(res.download_url), '_blank');
          } catch (err) {
            showToast(err.message, 'error');
          }
        };
      }
    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  }
};
