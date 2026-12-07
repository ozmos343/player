// assets/player.js — progressive enhancement for track pages.
// a play counts once playback passes 30 seconds (or reaches the end for
// tracks under 30 seconds). logged once per page load, then the bar keeps
// playing: on ended, move to the next track in library order.
(function () {
  var audio = document.getElementById('player');
  var pp = document.getElementById('pp');
  if (!audio) return;
  var trackId = document.body.getAttribute('data-track-id');
  var durationMs = parseInt(document.body.getAttribute('data-duration-ms') || '0', 10);
  var logged = false;

  function logPlay(seconds) {
    if (logged || !trackId) return;
    logged = true;
    fetch('/api/player/play', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ track_id: trackId, listened_seconds: Math.round(seconds) }),
    }).catch(function () {});
  }

  audio.addEventListener('timeupdate', function () {
    if (!logged && durationMs >= 30000 && audio.currentTime >= 30) {
      logPlay(audio.currentTime);
    }
  });

  audio.addEventListener('ended', function () {
    if (!logged) logPlay(audio.duration || durationMs / 1000);
    var links = document.querySelectorAll('#nowbar a[href^="/track/"]');
    var nextUrl = null;
    links.forEach(function (a) {
      if (a.textContent.indexOf('next') > -1) nextUrl = a.getAttribute('href');
    });
    if (nextUrl) window.location.href = nextUrl + '?autoplay=1';
  });

  if (pp) {
    pp.addEventListener('click', function () {
      if (audio.paused) audio.play().catch(function () {});
      else audio.pause();
    });
    audio.addEventListener('play', function () { pp.textContent = 'pause'; });
    audio.addEventListener('pause', function () { pp.textContent = 'play'; });
  }

  // ?autoplay=1 — best effort continuous play; browsers may block it
  // without a gesture, in which case the native controls are right there.
  if (window.location.search.indexOf('autoplay=1') > -1) {
    audio.play().catch(function () {});
  }
})();
