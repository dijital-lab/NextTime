// Single source of truth for settings, loaded before content.js in the content
// script world and by popup.html.
const NEXTTIME_DEFAULTS = {
  enabled: false,
  minDelayMs: 2000,
  maxDelayMs: 3000,
  timerSelector: 'in-timer h5, in-timer .dx-item h5, #ders-sayac',
  nextSelector: 'dx-button[aria-label="İleri"], dx-button[aria-label="Ileri"], [aria-label="İleri"][role="button"], #ders-sonraki a[href]',
  // Shown instead of Next on a lesson's last page; matched by visible text.
  finishText: 'Dersi Tamamla',
  autoScroll: true,
  showHud: false, // off by default: with no badge the extension makes zero DOM changes

  requireCountdown: false,
  lang: 'en'
};

// The popup saves every field, so anyone who opened it has the old default
// selectors stored. Stored values equal to an old default follow the new one.
const NEXTTIME_OLD_DEFAULTS = {
  timerSelector: ['in-timer h5, in-timer .dx-item h5'],
  nextSelector: ['dx-button[aria-label="İleri"], dx-button[aria-label="Ileri"], [aria-label="İleri"][role="button"]']
};

function nextTimeMigrate(cfg) {
  for (const [key, olds] of Object.entries(NEXTTIME_OLD_DEFAULTS)) {
    if (olds.includes(cfg[key])) cfg[key] = NEXTTIME_DEFAULTS[key];
  }
  return cfg;
}
