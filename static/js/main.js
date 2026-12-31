/* ===== VidSnip - Main JS ===== */

// 🔥 JADOO: Ab yeh khud detect karega ke app localhost par chal rahi hai ya internet par
const BASE_URL = window.location.origin;

let currentMode     = 'single';
let currentPlatform = 'tiktok';
let isLoading       = false;
let singleTaskId    = null;
let singleInterval  = null;

const urlInput     = document.getElementById('url-input');
const dlBtn        = document.getElementById('dl-btn');
const resultArea   = document.getElementById('result-area');
const modeBtns     = document.querySelectorAll('.mode-btn');
const tabBtns      = document.querySelectorAll('.tab-btn');
const playlistNote = document.getElementById('playlist-note');

const PLATFORMS = {
  tiktok:    { name: 'TikTok',    regex: /tiktok\.com|vm\.tiktok|vt\.tiktok/i },
  douyin:    { name: 'Douyin',    regex: /douyin\.com|iesdouyin\.com|v\.douyin\.com/i },
  instagram: { name: 'Instagram', regex: /instagram\.com|instagr\.am/i },
  facebook:  { name: 'Facebook',  regex: /facebook\.com|fb\.watch|fb\.com/i }
};

function detectPlatform(url) {
  for (const [key, val] of Object.entries(PLATFORMS)) {
    if (val.regex.test(url)) return key;
  }
  return 'unknown';
}

function fmtDuration(sec) {
  if (!sec) return '--';
  const m = Math.floor(sec / 60);
  const s = String(sec % 60).padStart(2, '0');
  return `${m}:${s}`;
}

modeBtns.forEach(btn => {
  btn.addEventListener('click', () => {
    modeBtns.forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentMode = btn.dataset.mode;
    urlInput.placeholder = currentMode === 'playlist'
      ? 'Go to Playlist Page for bulk downloads'
      : 'Paste video or photo link here...';
    playlistNote.style.display = currentMode === 'playlist' ? 'block' : 'none';
  });
});

tabBtns.forEach(btn => {
  btn.addEventListener('click', () => {
    tabBtns.forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentPlatform = btn.dataset.platform;
  });
});

urlInput.addEventListener('paste', e => {
  setTimeout(() => {
    let rawText = urlInput.value.trim();
    // 🔥 STRICT REGEX
    let match = rawText.match(/https?:\/\/[a-zA-Z0-9./\-_%?=&]+/);
    let val = match ? match[0] : rawText;

    const plat = detectPlatform(val);
    if (plat !== 'unknown') {
      tabBtns.forEach(b => b.classList.toggle('active', b.dataset.platform === plat));
      currentPlatform = plat;
    }
  }, 100);
});

dlBtn.addEventListener('click', handleDownload);
urlInput.addEventListener('keydown', e => { if (e.key === 'Enter') handleDownload(); });

async function handleDownload() {
  let rawText = urlInput.value.trim();
  if (!rawText) { showToast('⚠️ Please paste a link first', 'error'); return; }

  // 🔥 STRICT REGEX
  let match = rawText.match(/https?:\/\/[a-zA-Z0-9./\-_%?=&]+/);
  let url = match ? match[0] : rawText;

  if (isLoading) return;
  const plat = detectPlatform(url) === 'unknown' ? currentPlatform : detectPlatform(url);
  await fetchSingleVideo(url, plat);
}

async function fetchSingleVideo(url, platform) {
  showLoader('Fetching details...');
  
  try {
    // Ab sari information sirf hamare python backend se aayegi
    const resp = await fetch('/api/info', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ link: url }),
    });
    const data = await resp.json();
    if (data.error) throw new Error(data.error);

    if (data.is_gallery) {
      renderPhotoGrid(data, url);
      return;
    }

    const platformName = data.platform || PLATFORMS[platform]?.name || platform;
    const qualities = [
      { label: 'HD Video',        badge: 'HD',  mode: 'video' },
      { label: 'Audio Only (MP3)', badge: 'MP3', mode: 'audio' },
    ];

    renderSingleResult({
      title:    data.title || 'Video',
      author:   data.author || platformName,
      thumb:    data.thumb || '',
      duration: fmtDuration(data.duration),
      platform: platformName,
      qualities,
      originalUrl: url,
    }, platform);

  } catch (err) {
    hideResult();
    showToast('❌ Could not fetch video. Check the URL.', 'error');
  }
}

function renderPhotoGrid(data, originalUrl) {
  const images = data.images;
  const title  = data.title || 'TikTok Slideshow';
  const author = data.author || 'User';
  const avatar = data.thumb || '';

  let html = `
    <div class="result-card">
      <div class="result-header">
        ${avatar ? `<img class="result-thumb" style="border-radius:50%;" src="${escHtml(avatar)}" alt="avatar" onerror="this.style.display='none'">` : ''}
        <div class="result-info">
          <h3>${escHtml(title)}</h3>
          <p>${escHtml(author)} • ${images.length} Photos</p>
          <span class="result-platform">📸 Slideshow</span>
        </div>
      </div>
      <div class="photo-grid">
  `;

  images.forEach((imgUrl, idx) => {
    html += `
      <div class="photo-card">
        <img src="${escHtml(imgUrl)}" alt="Photo ${idx + 1}" loading="lazy">
        <button class="quality-btn" style="width:100%; justify-content:center;" onclick="androidSafeDownload('${escHtml(imgUrl)}')">
          <span>⬇ Save Image</span>
        </button>
      </div>
    `;
  });
  if (data.music) {
    html += `<div style="grid-column: 1 / -1; margin-top: 15px;">
        <button class="quality-btn" style="width:100%; justify-content:center;" onclick="androidSafeDownload('${escHtml(data.music)}')">
          <span>🎵 Download Audio (MP3)</span>
        </button>
      </div>`;
  }
  html += `</div></div>`;
  resultArea.innerHTML = html;
  resultArea.style.display = 'block';
  resultArea.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  isLoading = false;
  dlBtn.disabled = false;
  dlBtn.textContent = 'Download';
}

function renderSingleResult(data, platform) {
  resultArea.innerHTML = `
    <div class="result-card">
      <div class="result-header">
        ${data.thumb ? `<img class="result-thumb" src="${escHtml(data.thumb)}" alt="thumb" onerror="this.style.display='none'">` : ''}
        <div class="result-info">
          <h3>${escHtml(data.title)}</h3>
          <p>${escHtml(data.author)}${data.duration ? ' • ' + data.duration : ''}</p>
          <span class="result-platform">⬇ ${escHtml(data.platform)}</span>
        </div>
      </div>
      <div class="quality-grid">
        ${data.qualities.map(q => `
          <button class="quality-btn" onclick="startSingleBackendDownload('${encodeURIComponent(data.originalUrl)}', '${q.mode}', this)">
            <span>${escHtml(q.label)}</span>
            <span class="quality-badge">${q.badge}</span>
          </button>
        `).join('')}
      </div>
      <div id="dl-progress" style="display:none;" class="dl-progress">
        <div class="progress-label">
          <span id="dl-status-txt">Downloading...</span>
          <span class="pct-text" id="dl-pct">0%</span>
        </div>
        <div class="progress-bar"><div class="progress-fill" id="dl-bar" style="width:0%"></div></div>
        <div id="dl-log" style="max-height:140px; overflow-y:auto; font-size:0.78rem; color:var(--text-muted); margin-top:8px; white-space:pre-wrap;"></div>
      </div>
    </div>`;
  resultArea.style.display = 'block';
  resultArea.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  isLoading = false;
  dlBtn.disabled = false;
  dlBtn.textContent = 'Download';
}

window.startSingleBackendDownload = async function(encodedUrl, mode, btn) {
  const url = decodeURIComponent(encodedUrl);
  const barEl = document.getElementById('dl-bar');
  const pctEl = document.getElementById('dl-pct');
  const txtEl = document.getElementById('dl-status-txt');
  const logEl = document.getElementById('dl-log');
  const wrapEl = document.getElementById('dl-progress');

  document.querySelectorAll('.quality-btn').forEach(b => b.disabled = true);
  if (btn) btn.textContent = '⏳ Starting...';
  if (wrapEl) wrapEl.style.display = 'block';

  try {
    const resp = await fetch('/download/single', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ link: url, mode }),
    });
    const data = await resp.json();
    if (data.error) { showToast('❌ ' + data.error, 'error'); resetSingleBtns(); return; }

    singleTaskId = data.task_id;
    clearInterval(singleInterval);

    singleInterval = setInterval(() => {
      fetch('/progress/' + encodeURIComponent(singleTaskId))
        .then(r => r.json())
        .then(d => {
          if (barEl) barEl.style.width = d.percent + '%';
          if (pctEl) pctEl.textContent = d.percent + '%';
          if (logEl) { logEl.textContent = (d.log || []).join('\n'); logEl.scrollTop = logEl.scrollHeight; }

          if (d.status === 'done') {
            clearInterval(singleInterval);
            if (txtEl) txtEl.textContent = '✅ Ready! Downloading...';
            if (d.zip_url) { androidSafeDownload(d.zip_url); }
            resetSingleBtns();
          } else if (d.status === 'error') {
            clearInterval(singleInterval);
            if (txtEl) txtEl.textContent = '❌ Download failed';
            showToast('❌ Download failed.', 'error');
            resetSingleBtns();
          }
        });
    }, 1200);

  } catch (err) {
    showToast('❌ Network error', 'error');
    resetSingleBtns();
  }
};

function resetSingleBtns() { document.querySelectorAll('.quality-btn').forEach(b => b.disabled = false); }

// 🔥 JADOO: Yahan ab URL automatically sahi path banayega aur "Not Found" nahi aayega
function androidSafeDownload(url) {
  let absoluteUrl = url.startsWith('http') ? BASE_URL + '/download-external?url=' + encodeURIComponent(url) : BASE_URL + url;
  const a = document.createElement('a');
  a.href = absoluteUrl;
  a.download = '';
  a.style.display = 'none';
  document.body.appendChild(a);
  a.click();
  setTimeout(() => document.body.removeChild(a), 500);
}

function showLoader(msg) {
  resultArea.innerHTML = `<div class="loader"><div class="spinner"></div><p style="color:var(--text-muted);font-size:.9rem;">${msg}</p></div>`;
  resultArea.style.display = 'block';
  isLoading = true;
  dlBtn.disabled = true;
}

function hideResult() {
  resultArea.style.display = 'none';
  isLoading = false;
  dlBtn.disabled = false;
  dlBtn.textContent = 'Download';
}

function showToast(msg, type = 'success') {
  const old = document.querySelector('.toast');
  if (old) old.remove();
  const t = document.createElement('div');
  t.className = `toast ${type === 'error' ? 'error' : ''}`;
  t.innerHTML = `<span class="toast-icon">${type === 'error' ? '❌' : '✅'}</span> ${msg}`;
  document.body.appendChild(t);
  setTimeout(() => t.style.opacity = '0', 3000);
  setTimeout(() => t.remove(), 3500);
  isLoading = false;
  dlBtn.disabled = false;
  dlBtn.textContent = 'Download';
}

function escHtml(str) {
  return String(str || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}