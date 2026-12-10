// assets/now.js — renders /now/ from /api/player/now.
//
// oz's now-playing, live: the track, artist, cover when the track has
// one, since when, playing/paused, and a link to the track's share
// page (/listen/<id>/ — the /np irc command reads the same api).
// /now/<sid>/ shows one fingerprint session's now-playing instead
// (the sid comes from the pathname). polls every 15s; a stale state
// (no heartbeat for ~90s) renders as paused with a "last seen" note.
// an empty state means nothing is playing and nothing ever was.
//
// spa shape: init() wires the (fresh) state box and starts polling,
// destroy() stops the timer. the script auto-runs on a full load; the
// player calls window.__spaNow.init() after an in-app navigation to
// /now/ (or /now/<sid>/).
(function () {
  var POLL_MS = 15000;
  var timer = null;

  function esc(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function fmt(s) {
    s = Math.max(0, Math.floor(s || 0));
    return Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2);
  }
  function ago(iso) {
    var t = Date.parse(iso || '');
    if (!Number.isFinite(t)) return '';
    var sec = Math.max(0, Math.round((Date.now() - t) / 1000));
    if (sec < 60) return sec + 's ago';
    if (sec < 3600) return Math.floor(sec / 60) + 'm ago';
    return Math.floor(sec / 3600) + 'h ago';
  }

  function render(box, d) {
    if (!d || !d.ok) {
      box.innerHTML = '<div class="empty">now playing is unavailable right now.</div>';
      return;
    }
    if (!d.track) {
      box.innerHTML = '<div class="empty">nothing playing.<br/>play a track in the library and it will show up here.</div>';
      return;
    }
    var t = d.track;
    var h = '';
    if (t.cover_url) {
      h += '<p><img class="album-cover" src="' + esc(t.cover_url) + '" alt="" /></p>';
    }
    h += '<h2>' + esc(t.title) + '</h2>';
    h += '<p class="sub">' + esc(t.artist) + '</p>';
    h += '<p class="meta">' + (d.is_playing ? '<b class="green">playing</b>' : '<b>paused</b>')
      + ' &middot; ' + fmt(d.position) + ' / ' + fmt(d.duration)
      + (d.started_at ? ' &middot; since ' + esc(new Date(d.started_at).toLocaleTimeString()) : '')
      + '</p>';
    if (d.stale && d.last_seen) {
      h += '<p class="sub">last seen ' + esc(ago(d.last_seen)) + ' — the player stopped reporting, so this is the last track, paused.</p>';
    }
    h += '<p class="meta"><a href="' + esc(t.listen_url) + '">open the track</a> &middot; <a href="/api/player/now">api</a></p>';
    box.innerHTML = h;
  }

  function init() {
    var box = document.getElementById('now-state');
    if (!box) return;
    // /now/<sid>/ shows one fingerprint session; /now/ shows oz.
    var m = window.location.pathname.match(/^\/now\/([^/]+)\/?$/);
    var url = '/api/player/now' + (m ? '?session=' + encodeURIComponent(m[1]) : '');
    function load() {
      fetch(url)
        .then(function (r) { return r.json(); })
        .then(function (d) { render(box, d); })
        .catch(function () {
          box.innerHTML = '<div class="empty">now playing is unavailable right now.</div>';
        });
    }
    load();
    if (timer) clearInterval(timer);
    timer = setInterval(load, POLL_MS);
  }

  function destroy() {
    if (timer) { clearInterval(timer); timer = null; }
  }

  window.__spaNow = {
    init: init,
    destroy: destroy,
  };
  if (document.getElementById('now-state')) init();
})();
