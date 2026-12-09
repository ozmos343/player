// assets/recaps.js — renders /recaps/ from /api/player/stats.
//
// spa shape: init() wires the (fresh) year selector and loads the
// stats for the current page, destroy() is a no-op — no timers, and
// the listeners live on nodes discarded when the content swaps out.
// the script auto-runs on a full load; the player calls
// window.__spaRecaps.init() after an in-app navigation to /recaps/.
(function () {
  function init() {
    var box = document.getElementById('stats');
    var sel = document.getElementById('year');
    if (!box || !sel) return;

    function esc(s) {
      return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }
    function mins(sec) {
      return (sec / 60).toFixed(1);
    }
    function table(rows, head) {
      var h = '<table class="stats"><tr><th>' + head[0] + '</th><th class="n">' + head[1] + '</th><th class="n">' + head[2] + '</th></tr>';
      rows.forEach(function (r) {
        h += '<tr><td>' + r[0] + '</td><td class="n">' + r[1] + '</td><td class="n">' + r[2] + '</td></tr>';
      });
      return h + '</table>';
    }

    function render(d) {
      if (!d || !d.ok) {
        box.innerHTML = '<div class="empty">recaps are unavailable right now.</div>';
        return;
      }
      if (!d.total_plays && !d.total_seconds) {
        var label = d.year === 'all' ? 'yet' : 'in ' + d.year + ' yet';
        box.innerHTML = '<div class="empty">no plays logged ' + label + '.<br/>play a track past 30 seconds and it will show up here.</div>';
        return;
      }
      var h = '';
      h += '<p><b class="green">' + d.total_plays + ' plays</b> &middot; ' + mins(d.total_seconds) + ' minutes &middot; ' + d.distinct_tracks + ' different tracks</p>';
      h += '<h2>top tracks</h2>';
      h += table(d.top_tracks.map(function (t) {
        return [esc(t.title) + ' <span class="sub">— ' + esc(t.artist) + '</span>', t.plays, mins(t.seconds) + ' min'];
      }), ['track', 'plays', 'minutes']);
      h += '<h2>top artists</h2>';
      h += table(d.top_artists.map(function (a) {
        return [esc(a.artist), a.plays, mins(a.seconds) + ' min'];
      }), ['artist', 'plays', 'minutes']);
      h += '<h2>by source</h2>';
      h += table(Object.keys(d.by_source).map(function (s) {
        var v = d.by_source[s];
        return [esc(s), v.plays, mins(v.seconds) + ' min'];
      }), ['source', 'plays', 'minutes']);
      if (d.by_day && d.by_day.length) {
        h += '<h2>plays by day</h2>';
        h += table(d.by_day.map(function (x) {
          return [esc(x.day), x.plays, mins(x.seconds) + ' min'];
        }), ['day', 'plays', 'minutes']);
      }
      box.innerHTML = h;
    }

    function load() {
      box.innerHTML = '<p class="sub">loading&hellip;</p>';
      fetch('/api/player/stats?year=' + encodeURIComponent(sel.value))
        .then(function (r) { return r.json(); })
        .then(render)
        .catch(function () {
          box.innerHTML = '<div class="empty">recaps are unavailable right now.</div>';
        });
    }
    sel.addEventListener('change', load);
    load();
  }

  window.__spaRecaps = {
    init: init,
    destroy: function () { /* no timers; listeners die with the nodes */ },
  };
  if (document.getElementById('stats')) init();
})();
