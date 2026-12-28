window.FECODAS_I18N = {
  lang: localStorage.getItem('fecodas_lang') || 'fr',
  dict: {
    fr: {
      app_subtitle: 'Fédération Congolaise de Danses Sportives • Affiliée WDSF',
      nav_dashboard: 'Tableau de bord',
      nav_profile: 'Mon Profil',
      nav_licenses: 'Licences & Validations',
      nav_events: 'Compétitions & Calendrier',
      nav_finance: 'Paiements & Trésorerie',
      nav_members: 'Annuaire & Rôles',
      nav_messaging: 'Messagerie & Envois',
      nav_admin: 'Paramètres & Audit',
      logout: 'Déconnexion',
      read_only_badge: 'Lecture seule',
      read_only_notice: 'Votre compte dispose uniquement des droits de lecture (consultation sans modification ni validation).',
      login_title: 'Connexion au Portail FECODAS',
      register_title: 'Créer un compte Membre',
      status_pending_dt: 'En attente Directeur Technique',
      status_pending_sg: 'Contrôle Secrétaire Général',
      status_pending_president: 'En attente Validation Président',
      status_approved: 'Licence Validée',
      status_rejected: 'Refusée / Correction requise',
      status_none: 'Aucune licence',
      cat_danseur: 'Danseur / Athlète',
      cat_staff_technique: 'Staff Technique & Officiel',
      cat_direction: 'Direction / Membre',
      role_danseur: 'Danseur / Membre',
      role_entraineur: 'Entraîneur / Club',
      role_directeur_technique: 'Directeur Technique',
      role_secretaire_general: 'Secrétaire Général (SG)',
      role_tresorier: 'Trésorier Général',
      role_president: 'Président (Admin)',
      role_vice_president: 'Vice-Président (Admin)',
      role_observateur: 'Observateur / Commission'
    },
    en: {
      app_subtitle: 'Congolese DanceSport Federation • WDSF Member',
      nav_dashboard: 'Dashboard',
      nav_profile: 'My Profile',
      nav_licenses: 'Licenses & Approvals',
      nav_events: 'Competitions & Calendar',
      nav_finance: 'Payments & Treasury',
      nav_members: 'Directory & Roles',
      nav_messaging: 'Messaging & Outbox',
      nav_admin: 'Settings & Audit',
      logout: 'Sign Out',
      read_only_badge: 'Read-only',
      read_only_notice: 'Your account has read-only access (viewing only, no editing or approval actions).',
      login_title: 'FECODAS Portal Sign In',
      register_title: 'Create Member Account',
      status_pending_dt: 'Pending Technical Director',
      status_pending_sg: 'Pending Secretary General',
      status_pending_president: 'Pending President Final Approval',
      status_approved: 'Active License',
      status_rejected: 'Rejected / Action Required',
      status_none: 'No License',
      cat_danseur: 'Dancer / Athlete',
      cat_staff_technique: 'Technical Staff & Official',
      cat_direction: 'Executive Board / Member',
      role_danseur: 'Dancer / Member',
      role_entraineur: 'Coach / Club Lead',
      role_directeur_technique: 'Technical Director',
      role_secretaire_general: 'Secretary General',
      role_tresorier: 'Treasurer',
      role_president: 'President (Admin)',
      role_vice_president: 'Vice-President (Admin)',
      role_observateur: 'Observer / Committee'
    }
  }
};

function t(key) {
  const store = window.FECODAS_I18N;
  return (store.dict[store.lang] && store.dict[store.lang][key]) || store.dict.fr[key] || key;
}

function setLang(lang) {
  window.FECODAS_I18N.lang = lang === 'en' ? 'en' : 'fr';
  localStorage.setItem('fecodas_lang', window.FECODAS_I18N.lang);
  if (window.renderApp) window.renderApp();
}

function esc(str) {
  if (str === null || str === undefined) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function fmtDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(window.FECODAS_I18N.lang === 'en' ? 'en-GB' : 'fr-FR', {
    day: '2-digit', month: 'short', year: 'numeric'
  });
}

function fmtDateTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleString(window.FECODAS_I18N.lang === 'en' ? 'en-GB' : 'fr-FR', {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'
  });
}
