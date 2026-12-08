const D = NEXTTIME_DEFAULTS;

const I18N = {
  en: {
    enabled: 'Auto-click enabled',
    delay: 'Delay after 00:00',
    min: 'Min (s)',
    max: 'Max (s)',
    autoScroll: 'Scroll the button into view first',
    showHud: 'Show status badge on the page',
    requireCountdown: 'Only fire after seeing a real countdown',
    advanced: 'Selectors (advanced)',
    timerSel: 'Timer element',
    nextSel: 'Next button',
    finishSel: 'Finish button text',
    reset: 'Reset to defaults',
    test: 'Test click now',
    off: 'Paused. Turn on to arm the watcher.',
    noPage: 'No page detected. Reload the tab after installing.',
    noTimer: 'Timer not found on this page.',
    found: (t, b) => `Timer: ${t} · Next button: ${b}`,
    btnOk: 'ready',
    btnDisabled: 'disabled',
    btnMissing: 'not found',
    clicks: n => `${n} clicks so far`,
    testOk: 'Test click sent.',
    testFail: 'Next button not found.',
    trust: {
      unknown: 'isTrusted check: unknown — shown after the first click',
      accepted: 'isTrusted check: none — site accepts synthetic clicks',
      ignored: 'isTrusted check: likely — click had no effect'
    }
  },
  tr: {
    enabled: 'Otomatik tıklama açık',
    delay: '00:00 sonrası bekleme',
    min: 'En az (sn)',
    max: 'En çok (sn)',
    autoScroll: 'Önce butona kadar kaydır',
    showHud: 'Sayfada durum rozeti göster',
    requireCountdown: 'Sadece gerçek geri sayım görülünce çalış',
    advanced: 'Seçiciler (gelişmiş)',
    timerSel: 'Sayaç elementi',
    nextSel: 'İleri butonu',
    finishSel: 'Bitirme butonu yazısı',
    reset: 'Varsayılana dön',
    test: 'Şimdi test tıkla',
    off: 'Duraklatıldı. Açınca izlemeye başlar.',
    noPage: 'Sayfa algılanmadı. Kurulumdan sonra sekmeyi yenileyin.',
    noTimer: 'Bu sayfada sayaç bulunamadı.',
    found: (t, b) => `Sayaç: ${t} · İleri butonu: ${b}`,
    btnOk: 'hazır',
    btnDisabled: 'pasif',
    btnMissing: 'yok',
    clicks: n => `Toplam ${n} tıklama`,
    testOk: 'Test tıklaması gönderildi.',
    testFail: 'İleri butonu bulunamadı.',
    trust: {
      unknown: 'isTrusted kontrolü: bilinmiyor — ilk tıklamadan sonra görünür',
      accepted: 'isTrusted kontrolü: yok — site yapay tıklamayı kabul ediyor',
      ignored: 'isTrusted kontrolü: muhtemelen var — tıklama sonuç vermedi'
    }
  }
};

const $ = id => document.getElementById(id);
let lang = 'en';
const t = () => I18N[lang] || I18N.en;

const FIELDS = {
  enabled: $('enabled'),
  autoScroll: $('autoScroll'),
  showHud: $('showHud'),
  requireCountdown: $('requireCountdown'),
  timerSelector: $('timerSelector'),
  nextSelector: $('nextSelector'),
  finishText: $('finishText')
};

function applyLanguage() {
  document.querySelectorAll('[data-i18n]').forEach(el => {
    const value = t()[el.dataset.i18n];
    if (typeof value === 'string') el.textContent = value;
  });
  $('lang').value = lang;
}

function load() {
  chrome.storage.sync.get(D, cfg => {
    nextTimeMigrate(cfg);
    lang = cfg.lang;
    applyLanguage();
    for (const [key, el] of Object.entries(FIELDS)) {
      if (el.type === 'checkbox') el.checked = cfg[key];
      else el.value = cfg[key];
    }
    $('minDelay').value = (cfg.minDelayMs / 1000).toFixed(1);
    $('maxDelay').value = (cfg.maxDelayMs / 1000).toFixed(1);
    $('dot').dataset.on = String(cfg.enabled);
    refreshStatus();
  });
  chrome.storage.local.get({ clickCount: 0 }, v => {
    $('counter').textContent = t().clicks(v.clickCount);
  });
}

function save() {
  const min = Math.max(0, Number($('minDelay').value) || 0);
  const max = Math.max(min, Number($('maxDelay').value) || min);
  const cfg = {
    enabled: FIELDS.enabled.checked,
    autoScroll: FIELDS.autoScroll.checked,
    showHud: FIELDS.showHud.checked,
    requireCountdown: FIELDS.requireCountdown.checked,
    timerSelector: FIELDS.timerSelector.value.trim() || D.timerSelector,
    nextSelector: FIELDS.nextSelector.value.trim() || D.nextSelector,
    finishText: FIELDS.finishText.value.trim(),
    minDelayMs: Math.round(min * 1000),
    maxDelayMs: Math.round(max * 1000),
    lang
  };
  $('dot').dataset.on = String(cfg.enabled);
  chrome.storage.sync.set(cfg, refreshStatus);
}

function withActiveTab(fn) {
  chrome.tabs.query({ active: true, currentWindow: true }, tabs => {
    if (!tabs.length) return fn(null);
    fn(tabs[0].id);
  });
}

function showTrust(verdict) {
  const line = $('trust');
  line.hidden = !verdict;
  if (!verdict) return;
  line.dataset.verdict = verdict;
  line.textContent = t().trust[verdict] || t().trust.unknown;
}

function refreshStatus() {
  const box = $('status');
  withActiveTab(tabId => {
    if (tabId == null) { box.textContent = t().noPage; showTrust(null); return; }
    chrome.tabs.sendMessage(tabId, { type: 'nexttime:status' }, { frameId: 0 }, res => {
      if (chrome.runtime.lastError || !res) { box.textContent = t().noPage; showTrust(null); return; }
      // The verdict is per site and stays useful while the watcher is paused.
      showTrust(res.trustVerdict);
      if (!FIELDS.enabled.checked) { box.textContent = t().off; return; }
      if (!res.timerFound) { box.textContent = t().noTimer; return; }
      const btn = !res.buttonFound ? t().btnMissing : res.buttonDisabled ? t().btnDisabled : t().btnOk;
      box.textContent = t().found(res.timerText || '—', btn);
    });
  });
}

document.addEventListener('input', save);
document.addEventListener('change', save);

$('lang').addEventListener('change', () => {
  lang = $('lang').value;
  applyLanguage();
  chrome.storage.local.get({ clickCount: 0 }, v => {
    $('counter').textContent = t().clicks(v.clickCount);
  });
  save();
});

$('resetSelectors').addEventListener('click', e => {
  e.preventDefault();
  FIELDS.timerSelector.value = D.timerSelector;
  FIELDS.nextSelector.value = D.nextSelector;
  FIELDS.finishText.value = D.finishText;
  save();
});

$('testClick').addEventListener('click', () => {
  withActiveTab(tabId => {
    if (tabId == null) { $('status').textContent = t().noPage; return; }
    chrome.tabs.sendMessage(tabId, { type: 'nexttime:testClick' }, { frameId: 0 }, res => {
      if (chrome.runtime.lastError || !res) { $('status').textContent = t().noPage; return; }
      $('status').textContent = res.ok ? t().testOk : t().testFail;
    });
  });
});

load();
setInterval(refreshStatus, 800);
