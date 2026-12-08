// assets/index-player.js — inline playback, queue and playlists on the
// library index. the <audio> element is the streaming engine (progressive
// playback, seeking works, fine on ios safari); js owns the controls and
// the tracking. tapping a track link plays it here instead of opening its
// page — plain clicks only: ctrl/cmd/shift/middle click still open the
// track page, and with js off the links work exactly as before.
// tap = play now; the queue becomes that track plus everything after it
// in the current visible list order (filtered order, when a filter is on).
// prev restarts the track when more than ~3s in, otherwise goes back.
// tracking follows the same rules as assets/player.js: a play counts once
// 30 seconds of actual listening have accumulated (or the whole track,
// for tracks under 30 seconds); listened time is raw seconds actually
// played, pause-aware, with a 0–1.5s sanity cap per tick; the play event
// sends only the seconds not already reported as listen deltas, so time is
// never double-counted. deltas go out on pause, track end, track switch
// and pagehide (sendbeacon so the last chunk survives tab close).
(function () {
  var audio = document.getElementById('player');
  if (!audio) return;

  // ---- track registry, built from the list (no extra fetch) --------
  var tracks = {};
  var order = [];
  document.querySelectorAll('a.t').forEach(function (a) {
    var t = {
      id: a.getAttribute('data-id'),
      title: a.textContent,
      artist: a.getAttribute('data-artist') || '',
      durationMs: parseInt(a.getAttribute('data-dur') || '0', 10),
      audioUrl: a.getAttribute('data-url') || '',
      href: a.getAttribute('href'),
      link: a,
    };
    if (!t.id || !t.audioUrl) return;
    tracks[t.id] = t;
    order.push(t.id);
  });

  // ---- elements ------------------------------------------------------
  var nowbar = document.getElementById('nowbar');
  var nbPlay = document.getElementById('nb-play');
  var nbPrev = document.getElementById('nb-prev');
  var nbNext = document.getElementById('nb-next');
  var nbTitle = document.getElementById('nb-title');
  var nbSeek = document.getElementById('nb-seek');
  var nbElapsed = document.getElementById('nb-elapsed');
  var nbTotal = document.getElementById('nb-total');
  var upnextSec = document.getElementById('upnext');
  var upnextList = document.getElementById('upnext-list');
  var npNow = document.getElementById('np-now');
  var plSec = document.getElementById('playlists');
  var plList = document.getElementById('playlist-list');
  var plEmpty = document.getElementById('pl-empty');
  var plName = document.getElementById('pl-name');
  var plCreateBtn = document.getElementById('pl-create-btn');
  var chooser = null;

  // ---- state ---------------------------------------------------------
  var queue = [];      // track ids in play order
  var queuePos = -1;   // index into queue of the current track
  var currentId = null;
  var listened = 0;    // raw seconds actually played, current load
  var reported = 0;    // seconds already sent to the server
  var logged = false;  // play event sent for this load
  var lastTime = null; // currenttime at the last timeupdate while playing
  var scrubbing = false;

  function fmt(s) {
    s = Math.max(0, Math.floor(s || 0));
    return Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2);
  }
  function setButtons(state) {
    var label = state === 'playing' ? 'pause' : 'play';
    if (nbPlay) nbPlay.textContent = label;
  }
  function toggle() {
    if (!currentId) return;
    if (audio.paused) audio.play().catch(function () {});
    else audio.pause();
  }

  // ---- tracking (same semantics as assets/player.js) -----------------
  function playThreshold() {
    var t = currentId && tracks[currentId];
    var ms = t ? t.durationMs : 0;
    if (!ms || ms <= 0) return 30;
    return Math.min(30, ms / 1000);
  }
  function postListen(beacon) {
    var delta = Math.round(listened) - reported;
    if (delta < 1 || !currentId) return;
    reported += delta;
    var body = JSON.stringify({ track_id: currentId, listened_seconds: delta });
    if (beacon && navigator.sendBeacon) {
      navigator.sendBeacon('/api/player/listen', new Blob([body], { type: 'application/json' }));
    } else {
      fetch('/api/player/listen', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: body,
      }).catch(function () {});
    }
  }
  function logPlay() {
    if (logged || !currentId) return;
    logged = true;
    // send only the seconds not already reported as listen deltas, so the
    // play event never double-counts time the server already has.
    var delta = Math.round(listened) - reported;
    reported = Math.round(listened);
    fetch('/api/player/play', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ track_id: currentId, listened_seconds: delta }),
    }).catch(function () {});
  }
  function maybeLogPlay() {
    if (!logged && listened >= playThreshold()) logPlay();
  }
  function finishTrack() {
    // flush the tail + play check + listen delta before a switch or at
    // track end, exactly like 'ended' on track pages.
    if (!currentId) return;
    if (lastTime !== null && !audio.paused) {
      var tail = audio.currentTime - lastTime;
      if (tail >= 0 && tail <= 1.5) listened += tail;
    }
    lastTime = null;
    maybeLogPlay();
    postListen(false);
  }

  // ---- queue / playback ----------------------------------------------
  function visibleIds() {
    // tracks whose row is actually rendered: closed groups and
    // filter-hidden rows have no boxes, so they drop out of the queue.
    return order.filter(function (id) {
      var li = tracks[id].link.closest('li');
      return li && li.getClientRects().length > 0;
    });
  }
  function markPlayingRow() {
    document.querySelectorAll('li.playing').forEach(function (li) {
      li.classList.remove('playing');
    });
    var t = currentId && tracks[currentId];
    if (t && t.link) {
      var li = t.link.closest('li');
      if (li) li.classList.add('playing');
    }
  }
  function loadTrack(id, autoplay) {
    var t = tracks[id];
    if (!t) return;
    finishTrack();
    currentId = id;
    listened = 0; reported = 0; logged = false; lastTime = null;
    audio.src = t.audioUrl;
    audio.load();
    if (nbTitle) {
      nbTitle.textContent = t.title + ' — ' + t.artist;
      nbTitle.href = t.href;
    }
    if (nbTotal) nbTotal.textContent = fmt(t.durationMs / 1000);
    if (nbSeek) { nbSeek.max = Math.floor(t.durationMs / 1000); nbSeek.value = 0; }
    if (nbElapsed) nbElapsed.textContent = '0:00';
    if (nowbar) nowbar.hidden = false;
    markPlayingRow();
    renderUpNext();
    if (autoplay) audio.play().catch(function () {});
  }
  function playFromList(id) {
    var vis = visibleIds();
    var i = vis.indexOf(id);
    queue = i < 0 ? [id] : vis.slice(i);
    queuePos = 0;
    loadTrack(id, true);
  }
  function playNext() {
    if (queuePos < 0) return;
    if (queuePos + 1 < queue.length) {
      queuePos += 1;
      loadTrack(queue[queuePos], true);
    } else {
      audio.pause();
    }
  }
  function playPrev() {
    if (!currentId) return;
    if (audio.currentTime > 3) {
      // restart: same load, counters keep going, no second play.
      audio.currentTime = 0;
      lastTime = audio.currentTime;
      return;
    }
    if (queuePos > 0) {
      queuePos -= 1;
      loadTrack(queue[queuePos], true);
    } else {
      audio.currentTime = 0;
      lastTime = audio.currentTime;
    }
  }

  // ---- up next ---------------------------------------------------------
  function renderUpNext() {
    if (!upnextSec) return;
    upnextSec.hidden = false;
    var t = currentId && tracks[currentId];
    if (npNow) {
      npNow.textContent = t
        ? 'now playing: ' + t.title + ' — ' + t.artist
        : 'nothing playing — tap a track to start.';
    }
    if (!upnextList) return;
    upnextList.innerHTML = '';
    if (queuePos < 0) return;
    for (var i = queuePos + 1; i < queue.length; i++) {
      (function (idx) {
        var qt = tracks[queue[idx]];
        if (!qt) return;
        var li = document.createElement('li');
        var name = document.createElement('button');
        name.type = 'button';
        name.className = 'qn';
        name.textContent = qt.title + ' — ' + qt.artist;
        name.addEventListener('click', function () {
          queuePos = idx;
          loadTrack(queue[idx], true);
        });
        li.appendChild(name);
        var up = document.createElement('button');
        up.type = 'button'; up.textContent = '↑';
        up.setAttribute('aria-label', 'move up');
        up.addEventListener('click', function () {
          if (idx > queuePos + 1) {
            var tmp = queue[idx - 1];
            queue[idx - 1] = queue[idx];
            queue[idx] = tmp;
            renderUpNext();
          }
        });
        var down = document.createElement('button');
        down.type = 'button'; down.textContent = '↓';
        down.setAttribute('aria-label', 'move down');
        down.addEventListener('click', function () {
          if (idx < queue.length - 1) {
            var tmp2 = queue[idx + 1];
            queue[idx + 1] = queue[idx];
            queue[idx] = tmp2;
            renderUpNext();
          }
        });
        var rm = document.createElement('button');
        rm.type = 'button'; rm.textContent = '✕';
        rm.setAttribute('aria-label', 'remove from queue');
        rm.addEventListener('click', function () {
          queue.splice(idx, 1);
          renderUpNext();
        });
        li.appendChild(up);
        li.appendChild(down);
        li.appendChild(rm);
        upnextList.appendChild(li);
      })(i);
    }
  }

  // ---- playlists ---------------------------------------------------------
  function api(path, opts) {
    return fetch(path, opts).then(function (r) { return r.json(); });
  }
  function renderPlaylists() {
    if (!plSec || !plList) return;
    plSec.hidden = false;
    api('/api/player/playlists').then(function (d) {
      var lists = (d && d.playlists) || [];
      plList.innerHTML = '';
      if (plEmpty) plEmpty.style.display = lists.length ? 'none' : '';
      lists.forEach(function (p) {
        var li = document.createElement('li');
        var name = document.createElement('span');
        name.className = 'pl-name';
        name.textContent = p.name + ' (' + p.track_count + ' track' + (p.track_count === 1 ? '' : 's') + ')';
        var playBtn = document.createElement('button');
        playBtn.type = 'button';
        playBtn.textContent = 'play';
        playBtn.addEventListener('click', function () { playPlaylist(p.id); });
        var delBtn = document.createElement('button');
        delBtn.type = 'button';
        delBtn.textContent = 'delete';
        delBtn.className = 'danger';
        delBtn.addEventListener('click', function () {
          // two-step inline confirm: window.confirm is suppressed in
          // some browsers/webviews (the delete silently did nothing),
          // so the button arms itself instead of asking the browser.
          if (delBtn.getAttribute('data-armed')) {
            fetch('/api/player/playlist?id=' + encodeURIComponent(p.id), { method: 'DELETE' })
              .then(function () { renderPlaylists(); });
            return;
          }
          delBtn.setAttribute('data-armed', '1');
          delBtn.textContent = 'confirm delete?';
          setTimeout(function () {
            if (delBtn.parentNode) {
              delBtn.removeAttribute('data-armed');
              delBtn.textContent = 'delete';
            }
          }, 5000);
        });
        li.appendChild(name);
        li.appendChild(playBtn);
        li.appendChild(delBtn);
        plList.appendChild(li);
      });
    }).catch(function () { /* playlists are optional; the library still works */ });
  }
  function playPlaylist(id) {
    api('/api/player/playlist?id=' + encodeURIComponent(id)).then(function (d) {
      var ids = (d && d.playlist && d.playlist.tracks) || [];
      ids = ids.filter(function (tid) { return tracks[tid]; });
      if (!ids.length) return;
      queue = ids.slice();
      queuePos = 0;
      loadTrack(queue[0], true);
    });
  }
  function createPlaylist(name, done) {
    return fetch('/api/player/playlists', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name }),
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (d && d.ok) {
        renderPlaylists();
        if (done) done(d.playlist);
      }
      return d;
    });
  }
  function closeChooser() {
    if (chooser && chooser.parentNode) chooser.parentNode.removeChild(chooser);
    chooser = null;
  }
  function openChooser(trackId) {
    closeChooser();
    var t = tracks[trackId];
    if (!t) return;
    chooser = document.createElement('div');
    chooser.id = 'pl-chooser';
    chooser.setAttribute('role', 'dialog');
    chooser.setAttribute('aria-label', 'add to playlist');
    var h = document.createElement('h3');
    h.textContent = 'add "' + t.title + '" to…';
    chooser.appendChild(h);
    var ul = document.createElement('ul');
    chooser.appendChild(ul);
    api('/api/player/playlists').then(function (d) {
      var lists = (d && d.playlists) || [];
      if (!lists.length) {
        var li0 = document.createElement('li');
        li0.textContent = 'no playlists yet — make one below.';
        li0.className = 'sub';
        ul.appendChild(li0);
      }
      lists.forEach(function (p) {
        var li = document.createElement('li');
        var b = document.createElement('button');
        b.type = 'button';
        b.textContent = p.name + ' (' + p.track_count + ')';
        b.addEventListener('click', function () {
          fetch('/api/player/playlist', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id: p.id, action: 'add', track_id: trackId }),
          }).then(function () { closeChooser(); renderPlaylists(); });
        });
        li.appendChild(b);
        ul.appendChild(li);
      });
    });
    var row = document.createElement('div');
    row.className = 'row';
    var input = document.createElement('input');
    input.type = 'text';
    input.placeholder = 'new playlist name';
    input.maxLength = 100;
    input.setAttribute('aria-label', 'new playlist name');
    var addBtn = document.createElement('button');
    addBtn.type = 'button';
    addBtn.textContent = 'create + add';
    addBtn.addEventListener('click', function () {
      var name = input.value.trim();
      if (!name) return;
      createPlaylist(name, function (pl) {
        fetch('/api/player/playlist', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id: pl.id, action: 'add', track_id: trackId }),
        }).then(function () { closeChooser(); renderPlaylists(); });
      });
    });
    row.appendChild(input);
    row.appendChild(addBtn);
    chooser.appendChild(row);
    var close = document.createElement('button');
    close.type = 'button';
    close.className = 'close';
    close.textContent = 'close';
    close.addEventListener('click', closeChooser);
    chooser.appendChild(close);
    document.body.appendChild(chooser);
    input.focus();
  }

  // ---- wire up the list --------------------------------------------------
  document.querySelectorAll('a.t').forEach(function (a) {
    var id = a.getAttribute('data-id');
    if (!id) return;
    a.addEventListener('click', function (ev) {
      if (ev.defaultPrevented || ev.button !== 0 || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
      ev.preventDefault();
      playFromList(id);
    });
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'add-btn';
    b.textContent = '+';
    b.setAttribute('aria-label', 'add to playlist');
    b.setAttribute('title', 'add to playlist');
    b.addEventListener('click', function (ev) {
      ev.preventDefault();
      ev.stopPropagation();
      openChooser(id);
    });
    a.parentNode.insertBefore(b, a.nextSibling);
  });

  // ---- audio events --------------------------------------------------------
  audio.addEventListener('loadedmetadata', function () {
    if (audio.duration && isFinite(audio.duration)) {
      if (nbSeek) nbSeek.max = audio.duration;
      if (nbTotal) nbTotal.textContent = fmt(audio.duration);
    }
  });
  audio.addEventListener('timeupdate', function () {
    if (!audio.paused) {
      if (lastTime !== null) {
        var d = audio.currentTime - lastTime;
        // timeupdate fires ~4x a second; anything bigger is a seek or a
        // throttled timer, not listened time.
        if (d >= 0 && d <= 1.5) listened += d;
      }
      lastTime = audio.currentTime;
    }
    if (!scrubbing && nbSeek) nbSeek.value = audio.currentTime;
    if (nbElapsed) nbElapsed.textContent = fmt(audio.currentTime);
    maybeLogPlay();
  });
  audio.addEventListener('play', function () {
    lastTime = audio.currentTime;
    setButtons('playing');
  });
  audio.addEventListener('pause', function () {
    lastTime = null;
    setButtons('paused');
    postListen(false);
  });
  audio.addEventListener('ended', function () {
    finishTrack();
    playNext();
  });
  audio.addEventListener('error', function () {
    // unplayable file (404 etc.) — skip ahead instead of stalling.
    if (audio.error && queuePos >= 0 && queuePos + 1 < queue.length) playNext();
  });

  if (nbSeek) {
    nbSeek.addEventListener('input', function () {
      scrubbing = true;
      audio.currentTime = parseFloat(nbSeek.value) || 0;
      lastTime = audio.currentTime;
      if (nbElapsed) nbElapsed.textContent = fmt(audio.currentTime);
    });
    nbSeek.addEventListener('change', function () { scrubbing = false; });
  }
  if (nbPlay) nbPlay.addEventListener('click', toggle);
  if (nbPrev) nbPrev.addEventListener('click', playPrev);
  if (nbNext) nbNext.addEventListener('click', playNext);
  if (plCreateBtn) {
    plCreateBtn.addEventListener('click', function () {
      var name = (plName.value || '').trim();
      if (!name) return;
      plName.value = '';
      createPlaylist(name);
    });
  }
  document.addEventListener('keydown', function (ev) {
    if (ev.key === 'Escape') closeChooser();
  });
  document.addEventListener('visibilitychange', function () {
    if (document.hidden) postListen(true);
  });
  window.addEventListener('pagehide', function () { postListen(true); });

  renderPlaylists();
  renderUpNext();
})();
