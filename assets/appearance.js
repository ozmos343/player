// assets/appearance.js — font + theme choice for la.playa. mirrors the
// hardchats pattern: the choice persists in localStorage and is applied
// on load. adding a font later is one @font-face + one :root[data-font]
// rule in assets/fonts.css + one <option> in the settings panel;
// adding a theme is one :root[data-theme] rule in assets/themes.css +
// one <option>. the inline script in head() already applied the stored
// values before first paint; this file wires the settings selects and
// re-applies (idempotent) on load and after spa navigation.
// the defaults are the global ones: hub theme, gohu font.
(function () {
  var FONT_KEY = 'player:font';
  var FONT_DEFAULT = 'gohu';
  var FONTS = ['gohu', '3270', 'bigblueterm', 'daddytimemono', 'departuremono', 'fantasquesansm', 'hack', 'heavydata', 'hurmit', 'iosevkatermslab', 'lekton', 'monofur', 'monoid', 'mononoki', 'mplus', 'opendyslexic', 'profont', 'proggyclean', 'shuretechmono', 'terminess', 'symbols', 'system'];
  var THEME_KEY = 'player:theme';
  var SCHEME_KEY = 'player:scheme';
  var THEMES = ['hub', 'playa', 'bbs', 'terminal'];
  var SCHEMES = ['solarized-dark', 'solarized-light', 'monokai', 'dracula', 'nord', 'gruvbox-dark', 'gruvbox-light', 'one-dark', 'one-light', 'tokyo-night', 'catppuccin-mocha', 'catppuccin-latte', 'catppuccin-macchiato', 'catppuccin-frappe', 'everforest-dark', 'everforest-light', 'kanagawa', 'kanagawa-lotus', 'night-owl', 'ayu-dark', 'ayu-mirage', 'ayu-light', 'rose-pine', 'rose-pine-moon', 'rose-pine-dawn', 'oxocarbon', 'tomorrow-night', 'tomorrow-night-bright', 'tango-dark', 'ubuntu', 'afterglow', 'argonaut', 'atom', 'batman'];

  function storedFont() {
    try { return localStorage.getItem(FONT_KEY) || FONT_DEFAULT; } catch (e) { return FONT_DEFAULT; }
  }
  function storedTheme() {
    try { return localStorage.getItem(THEME_KEY) || 'hub'; } catch (e) { return 'hub'; }
  }
  function storedScheme() {
    try { return localStorage.getItem(SCHEME_KEY) || 'solarized-dark'; } catch (e) { return 'solarized-dark'; }
  }
  function applyFont(name) {
    var value = FONTS.indexOf(name) > -1 ? name : FONT_DEFAULT;
    document.documentElement.dataset.font = value;
    var sel = document.getElementById('fontSelect');
    if (sel) sel.value = value;
    try { localStorage.setItem(FONT_KEY, value); } catch (e) { /* no storage */ }
  }
  function applyTheme(name) {
    var value = THEMES.indexOf(name) > -1 ? name : 'hub';
    document.documentElement.dataset.theme = value;
    var sel = document.getElementById('themeSelect');
    if (sel) sel.value = value;
    var row = document.getElementById('schemeRow');
    if (row) row.hidden = value !== 'terminal';
    try { localStorage.setItem(THEME_KEY, value); } catch (e) { /* no storage */ }
  }
  function applyScheme(name) {
    var value = SCHEMES.indexOf(name) > -1 ? name : 'solarized-dark';
    document.documentElement.dataset.scheme = value;
    var sel = document.getElementById('schemeSelect');
    if (sel) sel.value = value;
    try { localStorage.setItem(SCHEME_KEY, value); } catch (e) { /* no storage */ }
  }

  function init() {
    var fs = document.getElementById('fontSelect');
    if (fs && !fs.dataset.appearanceWired) {
      fs.dataset.appearanceWired = '1';
      fs.addEventListener('change', function () { applyFont(fs.value); });
    }
    var ts = document.getElementById('themeSelect');
    if (ts && !ts.dataset.appearanceWired) {
      ts.dataset.appearanceWired = '1';
      ts.addEventListener('change', function () { applyTheme(ts.value); });
    }
    var ss = document.getElementById('schemeSelect');
    if (ss && !ss.dataset.appearanceWired) {
      ss.dataset.appearanceWired = '1';
      ss.addEventListener('change', function () { applyScheme(ss.value); });
    }
    applyFont(storedFont());
    applyTheme(storedTheme());
    applyScheme(storedScheme());
  }

  window.__appearance = {
    init: init,
    applyFont: applyFont,
    applyTheme: applyTheme,
    applyScheme: applyScheme,
    storedFont: storedFont,
    storedTheme: storedTheme,
    storedScheme: storedScheme,
    FONTS: FONTS,
    THEMES: THEMES,
    SCHEMES: SCHEMES,
  };
  init();
})();
