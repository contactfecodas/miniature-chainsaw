window.AppState = {
  session: null,
  currentRoute: 'dashboard',
  deferredInstallPrompt: null
};

async function refreshSession() {
  if (!API.getToken()) {
    window.AppState.session = null;
    return null;
  }
  try {
    window.AppState.session = await API.request('/api/auth/me');
    return window.AppState.session;
  } catch {
    API.setToken(null);
    window.AppState.session = null;
    return null;
  }
}
window.refreshSession = refreshSession;

function navigate(route) {
  closeMobileSidebar();
  window.location.hash = `#/${route}`;
}
window.navigate = navigate;

function toggleMobileSidebar(forceOpen) {
  const sb = document.getElementById('app-sidebar');
  const bd = document.getElementById('sidebar-backdrop');
  if (!sb || !bd) return;
  const open = typeof forceOpen === 'boolean' ? forceOpen : !sb.classList.contains('open');
  sb.classList.toggle('open', open);
  bd.classList.toggle('open', open);
}
window.toggleMobileSidebar = toggleMobileSidebar;

function closeMobileSidebar() {
  toggleMobileSidebar(false);
}
window.closeMobileSidebar = closeMobileSidebar;

function logout() {
  API.setToken(null);
  window.AppState.session = null;
  navigate('login');
}
window.logout = logout;

async function renderApp() {
  const root = document.getElementById('app-root');
  const hash = (window.location.hash || '#/dashboard').replace(/^#\/?/, '');

  // Public routes (accessible without login)
  if (hash.startsWith('verify/')) {
    const licNum = decodeURIComponent(hash.slice('verify/'.length));
    return ViewsCore.renderPublicVerify(root, licNum);
  }
  if (hash.startsWith('direct-validate/')) {
    const token = decodeURIComponent(hash.slice('direct-validate/'.length));
    return ViewsCore.renderDirectValidate(root, token);
  }
  if (hash.startsWith('reset-password/')) {
    const token = decodeURIComponent(hash.slice('reset-password/'.length));
    return ViewsCore.renderResetPassword(root, token);
  }
  if (hash === 'public-calendar') {
    root.innerHTML = `
      <div style="background:var(--navy);color:#FFF;padding:16px 24px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
        <div style="display:flex;align-items:center;gap:10px;">
          <img src="/static/icons/fecodas-logo.svg" style="width:38px;height:38px;" alt="FECODAS" />
          <div>
            <div style="font-size:0.7rem;color:#FDE68A;font-weight:800;letter-spacing:0.6px;">RÉPUBLIQUE DÉMOCRATIQUE DU CONGO • MINISTÈRE DES SPORTS ET LOISIRS</div>
            <div style="font-weight:800;font-size:1.05rem;">FECODAS — Calendrier Officiel Public</div>
            <div style="font-size:0.78rem;color:#CBD5E1;">Fédération Congolaise de Danses Sportives • CNO • WDSF • Contact : <a href="mailto:contact.fecodas@gmail.com" style="color:#FDE68A;">contact.fecodas@gmail.com</a></div>
          </div>
        </div>
        <a href="#/login" class="btn btn-gold btn-sm">Accès Portail Membre</a>
      </div>
      <div id="public-cal-container" class="page-content"></div>
    `;
    return ViewsModules.renderEvents(document.getElementById('public-cal-container'), true);
  }

  // Authenticated routes
  if (!window.AppState.session && API.getToken()) {
    await refreshSession();
  }
  if (!window.AppState.session || hash === 'login') {
    return ViewsCore.renderAuth(root);
  }

  const route = hash || 'dashboard';
  window.AppState.currentRoute = route;
  const { user, profile, permissions } = window.AppState.session;
  const isServiceCardHolder = profile
    ? (profile.profile_category !== 'danseur' || user.role !== 'danseur')
    : (user.role !== 'danseur');

  const navItems = [
    { id: 'dashboard', icon: '🏠', label: t('nav_dashboard'), mobileLabel: 'Accueil', show: true },
    {
      id: 'card',
      icon: isServiceCardHolder ? '🪪' : '🏅',
      label: isServiceCardHolder ? t('nav_card_service') : t('nav_card_license'),
      mobileLabel: isServiceCardHolder ? 'Service' : 'Licence',
      show: true
    },
    { id: 'profile', icon: '👤', label: t('nav_profile'), mobileLabel: 'Profil', show: true },
    {
      id: 'licenses',
      icon: isServiceCardHolder ? '📋' : '📝',
      label: isServiceCardHolder ? t('nav_licenses') : t('nav_licenses_athlete'),
      mobileLabel: isServiceCardHolder ? 'Validations' : 'Demande',
      show: true
    },
    { id: 'events', icon: '📅', label: t('nav_events'), mobileLabel: 'Compétitions', show: true },
    { id: 'finance', icon: '💳', label: t('nav_finance'), mobileLabel: 'Trésorerie', show: !!permissions.can_view_finance },
    { id: 'registry', icon: '📖', label: t('nav_registry'), mobileLabel: 'Registre', show: permissions.can_view_registry },
    { id: 'members', icon: '👥', label: t('nav_members'), mobileLabel: 'Membres', show: permissions.can_view_members },
    { id: 'messaging', icon: '💬', label: t('nav_messaging'), mobileLabel: 'Messages', show: true },
    { id: 'admin', icon: '⚙️', label: t('nav_admin'), mobileLabel: 'Admin', show: permissions.can_view_audit || permissions.can_admin }
  ].filter((i) => i.show);

  const activeItem = navItems.find((i) => i.id === route) || navItems[0];

  root.innerHTML = `
    <div id="sidebar-backdrop" class="sidebar-backdrop" onclick="closeMobileSidebar()"></div>
    <div class="app-shell">
      <aside id="app-sidebar" class="sidebar">
        <div class="brand-box">
          <img src="/static/icons/fecodas-logo.svg" alt="FECODAS" />
          <div>
            <div style="font-size:0.62rem;color:#FDE68A;font-weight:800;letter-spacing:0.4px;line-height:1.2;">RÉPUBLIQUE DÉMOCRATIQUE DU CONGO</div>
            <div style="font-size:0.6rem;color:#E2E8F0;font-weight:700;line-height:1.2;">Ministère des Sports et Loisirs</div>
            <div class="brand-title" style="margin-top:2px;">FECODAS</div>
            <div class="brand-sub">Affiliée WDSF</div>
          </div>
          <button class="sidebar-close-btn" type="button" aria-label="Fermer le menu" onclick="closeMobileSidebar()">✕</button>
        </div>
        <nav class="nav-list">
          ${navItems.map((item) => `
            <button class="nav-item ${item.id === activeItem.id ? 'active' : ''}" onclick="navigate('${item.id}')">
              <span>${item.icon}</span><span>${esc(item.label)}</span>
            </button>
          `).join('')}
          <div style="margin-top:12px;padding-top:10px;border-top:1px solid rgba(255,255,255,0.12);">
            <div style="font-size:0.7rem;text-transform:uppercase;letter-spacing:0.6px;color:#94A3B8;padding:0 13px 6px;font-weight:700;">Liens Officiels WDSF</div>
            <a class="nav-item" href="${esc(window.AppState.session.federation?.wdsf_info_url || 'https://www.worlddancesport.org/')}" target="_blank" rel="noopener">
              <span>🌐</span><span>Infos WDSF ↗</span>
            </a>
            <a class="nav-item" href="${esc(window.AppState.session.federation?.wdsf_calendar_url || 'https://www.worlddancesport.org/Calendar/Competition')}" target="_blank" rel="noopener">
              <span>🗓️</span><span>Calendrier WDSF ↗</span>
            </a>
            <a class="nav-item" href="mailto:${esc(window.AppState.session.federation?.federation_email || 'contact.fecodas@gmail.com')}" style="font-size:0.8rem;">
              <span>✉️</span><span>${esc(window.AppState.session.federation?.federation_email || 'contact.fecodas@gmail.com')}</span>
            </a>
          </div>
        </nav>
        <div class="sidebar-footer">
          <div class="user-chip">
            <div class="user-chip-name">${esc(profile?.first_name || '')} ${esc(profile?.last_name || '')}</div>
            <div class="user-chip-role">
              ${esc(t('role_' + user.role))}
              ${permissions.is_admin ? ' <span class="badge badge-gold" style="font-size:0.65rem;padding:1px 5px;margin-left:3px;">🛡️ Admin</span>' : ''}
              ${user.access_mode === 'read_only' ? ' • 🔒' : ''}
            </div>
          </div>
          <button class="btn btn-outline btn-sm btn-block" style="background:rgba(255,255,255,0.08);color:#FDE68A;border-color:rgba(253,230,138,0.3);margin-bottom:6px;" onclick="forcePwaUpdate()">🔄 Mettre à jour l'App</button>
          <button class="btn btn-outline btn-sm btn-block" style="background:rgba(255,255,255,0.1);color:#FFF;border-color:rgba(255,255,255,0.2);" onclick="logout()">${esc(t('logout'))}</button>
        </div>
      </aside>

      <div class="main-area">
        <header class="topbar">
          <div style="display:flex;align-items:center;gap:10px;min-width:0;">
            <button class="mobile-menu-btn" type="button" aria-label="Ouvrir le menu" onclick="toggleMobileSidebar(true)">☰</button>
            <div style="min-width:0;">
              <div style="font-size:0.64rem;font-weight:800;color:var(--royal);letter-spacing:0.4px;">RÉPUBLIQUE DÉMOCRATIQUE DU CONGO • MINISTÈRE DES SPORTS ET LOISIRS</div>
              <div class="topbar-title">${activeItem.icon} ${esc(activeItem.label)}</div>
            </div>
          </div>
          <div class="topbar-actions">
            ${permissions.is_admin ? `<span class="badge badge-navy" style="border:1px solid var(--gold);color:#FDE68A;">🛡️ ADMINISTRATEUR</span>` : ''}
            ${user.access_mode === 'read_only' ? `<span class="badge badge-gold">🔒 ${esc(t('read_only_badge'))}</span>` : ''}
            <button id="btn-install-pwa" class="btn btn-gold btn-sm ${window.AppState.deferredInstallPrompt ? '' : 'hidden'}">📲 Installer l'App</button>
            <button class="btn btn-outline btn-sm" onclick="setLang('${window.FECODAS_I18N.lang === 'fr' ? 'en' : 'fr'}')">
              🌐 ${window.FECODAS_I18N.lang.toUpperCase()}
            </button>
            <button class="btn btn-outline btn-sm" onclick="logout()">${esc(t('logout'))}</button>
          </div>
        </header>
        <main id="page-content" class="page-content"></main>
      </div>
    </div>

    <nav class="mobile-nav">
      ${navItems.slice(0, 4).map((item) => `
        <button class="${item.id === activeItem.id ? 'active' : ''}" onclick="navigate('${item.id}')">
          <span class="m-ico">${item.icon}</span>
          <span>${esc(item.mobileLabel || item.label.split(' ')[0])}</span>
        </button>
      `).join('')}
      <button type="button" onclick="toggleMobileSidebar(true)">
        <span class="m-ico">☰</span>
        <span>Menu</span>
      </button>
    </nav>
  `;

  const installBtn = document.getElementById('btn-install-pwa');
  if (installBtn && window.AppState.deferredInstallPrompt) {
    installBtn.onclick = async () => {
      window.AppState.deferredInstallPrompt.prompt();
      await window.AppState.deferredInstallPrompt.userChoice;
      window.AppState.deferredInstallPrompt = null;
      installBtn.classList.add('hidden');
    };
  }

  const content = document.getElementById('page-content');
  switch (activeItem.id) {
    case 'dashboard': return ViewsCore.renderDashboard(content);
    case 'card': return ViewsCore.renderMobileCard(content);
    case 'profile': return ViewsCore.renderProfile(content);
    case 'licenses': return ViewsCore.renderLicenses(content);
    case 'events': return ViewsModules.renderEvents(content, false);
    case 'finance': return permissions.can_view_finance ? ViewsModules.renderFinance(content) : ViewsCore.renderDashboard(content);
    case 'registry': return ViewsModules.renderRegistry(content);
    case 'members': return ViewsModules.renderMembers(content);
    case 'rights': return ViewsCore.renderLicenses(content, 'rights');
    case 'messaging': return ViewsModules.renderMessaging(content);
    case 'admin': return ViewsModules.renderAdmin(content);
    default: return ViewsCore.renderDashboard(content);
  }
}
window.renderApp = renderApp;

// Offline / Online listeners & PWA Service Worker registration
function updateOnlineStatus() {
  const banner = document.getElementById('offline-banner');
  if (banner) banner.classList.toggle('hidden', navigator.onLine);
}
window.addEventListener('online', updateOnlineStatus);
window.addEventListener('offline', updateOnlineStatus);
window.addEventListener('hashchange', renderApp);
window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  window.AppState.deferredInstallPrompt = e;
  const btn = document.getElementById('btn-install-pwa');
  if (btn) btn.classList.remove('hidden');
});

async function forcePwaUpdate() {
  try {
    if ('caches' in window) {
      const keys = await caches.keys();
      await Promise.all(keys.map((k) => caches.delete(k)));
    }
    if ('serviceWorker' in navigator) {
      const regs = await navigator.serviceWorker.getRegistrations();
      await Promise.all(regs.map((r) => r.update().catch(() => {})));
    }
  } catch {}
  window.location.reload();
}
window.forcePwaUpdate = forcePwaUpdate;

if ('serviceWorker' in navigator) {
  let reloadingForSw = false;
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (reloadingForSw) return;
    reloadingForSw = true;
    window.location.reload();
  });

  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' }).then((reg) => {
      reg.update().catch(() => {});
      document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') {
          reg.update().catch(() => {});
        }
      });
    }).catch(() => {});
  });
}

document.addEventListener('DOMContentLoaded', () => {
  updateOnlineStatus();
  renderApp();
});
