// assets/settings.js — settings page wiring (/settings/). the page has
// no track list, so it needs its own small script. same localstorage
// keys as the player (player:tapAction, player:openPlayer), so a
// preference set here applies on the library and artist pages.
//
// spa shape: init() wires the (fresh) settings controls on the current
// page, destroy() is a no-op — the listeners live on nodes that are
// discarded when the content swaps out. the script auto-runs on a full
// load; the player calls window.__spaSettings.init() after an in-app
// navigation to /settings/.
(function () {
  var LS_TAP = 'player:tapAction';
  var LS_OPEN = 'player:openPlayer';

  function init() {
    var tap = 'here';
    var openPlayer = false;
    try {
      var st = window.localStorage.getItem(LS_TAP);
      if (st === 'here' || st === 'add' || st === 'replace') tap = st;
      openPlayer = window.localStorage.getItem(LS_OPEN) === '1';
    } catch (e) { /* private mode: settings just don't persist */ }
    function save() {
      try {
        window.localStorage.setItem(LS_TAP, tap);
        window.localStorage.setItem(LS_OPEN, openPlayer ? '1' : '0');
      } catch (e) {}
    }
    document.querySelectorAll('input[name="tap-action"]').forEach(function (r) {
      if (r.value === tap) r.checked = true;
      r.addEventListener('change', function () {
        if (r.checked) {
          tap = r.value;
          save();
        }
      });
    });
    var openChk = document.getElementById('set-open-player');
    if (openChk) {
      openChk.checked = openPlayer;
      openChk.addEventListener('change', function () {
        openPlayer = !!openChk.checked;
        save();
      });
    }
  }

  window.__spaSettings = {
    init: init,
    destroy: function () { /* listeners die with the swapped-out nodes */ },
  };
  if (document.getElementById('settings')) init();
})();
