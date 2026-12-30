window.API = {
  getToken() {
    return localStorage.getItem('fecodas_token');
  },
  setToken(token) {
    if (token) localStorage.setItem('fecodas_token', token);
    else localStorage.removeItem('fecodas_token');
  },
  async request(path, options = {}) {
    const headers = Object.assign({}, options.headers || {});
    const token = this.getToken();
    if (token && !headers.Authorization) {
      headers.Authorization = `Bearer ${token}`;
    }
    if (options.body && !(options.body instanceof FormData) && !headers['Content-Type']) {
      headers['Content-Type'] = 'application/json';
    }
    const resp = await fetch(path, { ...options, headers });
    const contentType = resp.headers.get('content-type') || '';
    let data = null;
    if (contentType.includes('application/json')) {
      data = await resp.json();
    } else {
      data = await resp.text();
    }
    if (!resp.ok) {
      const msg = (data && data.detail) ? (typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)) : `Erreur HTTP ${resp.status}`;
      if (resp.status === 401 && path !== '/api/auth/login' && path !== '/api/auth/phone-otp/verify') {
        this.setToken(null);
      }
      throw new Error(msg);
    }
    return data;
  },
  downloadUrl(path) {
    const token = this.getToken();
    const sep = path.includes('?') ? '&' : '?';
    return token ? `${path}${sep}token=${encodeURIComponent(token)}` : path;
  }
};

function showToast(message, type = 'info') {
  const container = document.getElementById('toast-container');
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    el.style.transition = 'opacity 0.25s';
    setTimeout(() => el.remove(), 260);
  }, 4000);
}

function openModal(html) {
  const backdrop = document.getElementById('modal-backdrop');
  const card = document.getElementById('modal-card');
  card.innerHTML = html;
  backdrop.classList.remove('hidden');
  backdrop.onclick = (e) => {
    if (e.target === backdrop) closeModal();
  };
}

function closeModal() {
  document.getElementById('modal-backdrop').classList.add('hidden');
}

// Client-side lightweight image compression for unstable RDC mobile networks
function compressImageFile(file, maxDim = 1200, quality = 0.78) {
  return new Promise((resolve) => {
    if (!file || !file.type.startsWith('image/')) {
      resolve({ blob: file, originalKB: Math.round((file?.size || 0) / 1024), compressedKB: Math.round((file?.size || 0) / 1024) });
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        let w = img.width, h = img.height;
        if (w > maxDim || h > maxDim) {
          const ratio = Math.min(maxDim / w, maxDim / h);
          w = Math.round(w * ratio);
          h = Math.round(h * ratio);
        }
        const canvas = document.createElement('canvas');
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext('2d');
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(0, 0, w, h);
        ctx.drawImage(img, 0, 0, w, h);
        canvas.toBlob((blob) => {
          resolve({
            blob: blob || file,
            originalKB: Math.round(file.size / 1024),
            compressedKB: Math.round((blob ? blob.size : file.size) / 1024)
          });
        }, 'image/jpeg', quality);
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

// Interactive Square Photo Cropper + Compression Modal for Identity Photos
function openPhotoCropper(file, onConfirmBlob) {
  const reader = new FileReader();
  reader.onload = () => {
    const img = new Image();
    img.onload = () => {
      openModal(`
        <div class="card-header">
          <div>
            <div class="card-title">Recadrer la photo d'identité</div>
            <div class="card-subtitle">Compression automatique optimisée pour connexions mobiles</div>
          </div>
          <button class="btn btn-outline btn-sm" onclick="closeModal()">Fermer</button>
        </div>
        <div style="display:flex;flex-direction:column;align-items:center;gap:12px;">
          <canvas id="crop-canvas" width="280" height="280" style="border-radius:14px;border:2px solid var(--gold);background:#0f172a;max-width:100%;"></canvas>
          <div style="width:100%;">
            <label class="form-label">Zoom</label>
            <input id="crop-zoom" type="range" min="1" max="3" step="0.05" value="1.1" style="width:100%;" />
            <label class="form-label">Position horizontale</label>
            <input id="crop-x" type="range" min="-100" max="100" step="1" value="0" style="width:100%;" />
            <label class="form-label">Position verticale</label>
            <input id="crop-y" type="range" min="-100" max="100" step="1" value="0" style="width:100%;" />
          </div>
          <div style="display:flex;gap:10px;width:100%;">
            <button class="btn btn-outline btn-block" onclick="closeModal()">Annuler</button>
            <button class="btn btn-primary btn-block" id="crop-confirm-btn">Valider &amp; Compresser</button>
          </div>
        </div>
      `);

      const canvas = document.getElementById('crop-canvas');
      const ctx = canvas.getContext('2d');
      const zIn = document.getElementById('crop-zoom');
      const xIn = document.getElementById('crop-x');
      const yIn = document.getElementById('crop-y');

      function draw() {
        const zoom = parseFloat(zIn.value);
        const ox = parseFloat(xIn.value);
        const oy = parseFloat(yIn.value);
        const size = canvas.width;
        const baseScale = Math.max(size / img.width, size / img.height);
        const drawW = img.width * baseScale * zoom;
        const drawH = img.height * baseScale * zoom;
        const dx = (size - drawW) / 2 + ox;
        const dy = (size - drawH) / 2 + oy;
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(0, 0, size, size);
        ctx.drawImage(img, dx, dy, drawW, drawH);
      }

      zIn.oninput = xIn.oninput = yIn.oninput = draw;
      draw();

      document.getElementById('crop-confirm-btn').onclick = () => {
        const outCanvas = document.createElement('canvas');
        outCanvas.width = 480;
        outCanvas.height = 480;
        const octx = outCanvas.getContext('2d');
        octx.drawImage(canvas, 0, 0, 480, 480);
        outCanvas.toBlob((blob) => {
          closeModal();
          onConfirmBlob(blob, Math.round(file.size / 1024), Math.round(blob.size / 1024));
        }, 'image/jpeg', 0.82);
      };
    };
    img.src = reader.result;
  };
  reader.readAsDataURL(file);
}

function statusBadge(st) {
  const map = {
    approved: ['badge-green', t('status_approved')],
    pending_step1: ['badge-gold', t('status_pending_step1')],
    pending_step2: ['badge-navy', t('status_pending_step2')],
    awaiting_payment: ['badge-blue', t('status_awaiting_payment')],
    pending_coach: ['badge-gold', t('status_pending_coach')],
    pending_dt: ['badge-blue', t('status_pending_dt')],
    pending_sg: ['badge-blue', t('status_pending_sg')],
    pending_president: ['badge-navy', t('status_pending_president')],
    pending_card_step1: ['badge-gold', t('status_pending_card_step1')],
    pending_card_step2: ['badge-navy', t('status_pending_card_step2')],
    pending_presidency: ['badge-navy', t('status_pending_presidency')],
    pending_admin_systeme: ['badge-navy', t('status_pending_admin_systeme')],
    rejected: ['badge-red', t('status_rejected')],
    revoked: ['badge-red', t('status_revoked')],
    none: ['badge-gray', t('status_none')],
    confirmed: ['badge-green', 'Confirmé'],
    pending: ['badge-gold', 'En attente'],
    en_attente: ['badge-gold', t('status_en_attente')],
    inscrit: ['badge-green', t('status_inscrit')],
    preselectionne: ['badge-gold', t('status_preselectionne')],
    qualifie: ['badge-green', t('status_qualifie')],
    forfait: ['badge-gray', t('status_forfait')],
    refuse: ['badge-red', t('status_refuse')]
  };
  const pair = map[st] || ['badge-gray', st || '—'];
  return `<span class="badge ${pair[0]}">${esc(pair[1])}</span>`;
}

// Universal show/hide password eye button attached automatically to every password input
const _EYE_OPEN_SVG = '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';
const _EYE_OFF_SVG = '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94"/><path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';

function enhancePasswordInputs(root = document) {
  const inputs = root.querySelectorAll ? root.querySelectorAll('input[type="password"]:not([data-pw-enhanced])') : [];
  inputs.forEach((inp) => {
    inp.dataset.pwEnhanced = '1';
    const wrap = document.createElement('div');
    wrap.className = 'pw-field-wrap';
    if (inp.style.marginTop) {
      wrap.style.marginTop = inp.style.marginTop;
      inp.style.marginTop = '';
    }
    inp.parentNode.insertBefore(wrap, inp);
    wrap.appendChild(inp);

    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'pw-toggle-btn';
    btn.setAttribute('aria-label', 'Afficher le mot de passe');
    btn.setAttribute('title', 'Afficher le mot de passe');
    btn.innerHTML = _EYE_OPEN_SVG;
    btn.onclick = () => {
      const showing = inp.type === 'text';
      inp.type = showing ? 'password' : 'text';
      btn.innerHTML = showing ? _EYE_OPEN_SVG : _EYE_OFF_SVG;
      const lbl = showing ? 'Afficher le mot de passe' : 'Masquer le mot de passe';
      btn.setAttribute('aria-label', lbl);
      btn.setAttribute('title', lbl);
      inp.focus();
    };
    wrap.appendChild(btn);
  });
}
window.enhancePasswordInputs = enhancePasswordInputs;

document.addEventListener('DOMContentLoaded', () => {
  enhancePasswordInputs(document);
  const obs = new MutationObserver(() => enhancePasswordInputs(document));
  obs.observe(document.body, { childList: true, subtree: true });
});
