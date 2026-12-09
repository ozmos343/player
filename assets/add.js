// assets/add.js — the /add page: search youtube / soundcloud / suno,
// queue downloads on the tunes-add service (EC2), watch the download
// queue, live disk space. the service url comes from the page's
// data-service attribute (baked by build.py from ADD_SERVICE_URL). auth is a
// passcode session cookie from the service (/api/login) — the page
// prompts once and stays logged in on this device. nothing here touches
// the play log or the library index; downloads land in the library via
// the service's library.json, picked up by build.py on the next build.
(function () {
  var root = document.getElementById('add');
  if (!root) return;
  var SERVICE = (root.getAttribute('data-service') || '').replace(/\/+$/, '');
  if (!SERVICE) return;

  var diskEl = document.getElementById('add-disk');
  var passEl = document.getElementById('add-pass');
  var passInput = document.getElementById('add-passcode');
  var passErr = document.getElementById('add-pass-err');
  var loginBtn = document.getElementById('add-login');
  var mainEl = document.getElementById('add-main');
  var qInput = document.getElementById('add-q');
  var srcSel = document.getElementById('add-source');
  var goBtn = document.getElementById('add-go');
  var plUrl = document.getElementById('add-pl-url');
  var plGo = document.getElementById('add-pl-go');
  var statusEl = document.getElementById('add-status');
  var resultsEl = document.getElementById('add-results');
  var queueEl = document.getElementById('add-queue-list');

  var authed = false;
  var queueTimer = null;
  var diskTimer = null;

  function gb(n) {
    return (n / 1e9).toFixed(1) + ' gb';
  }
  function fmtDur(s) {
    s = Math.max(0, Math.floor(s || 0));
    return Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2);
  }
  function setStatus(msg) {
    if (statusEl) statusEl.textContent = msg || '';
  }
  function svc(path, opts) {
    opts = opts || {};
    opts.credentials = 'include';
    return fetch(SERVICE + path, opts);
  }

  // ---- disk (public endpoint, no auth needed) ---------------------------
  function refreshDisk() {
    svc('/api/status').then(function (r) { return r.json(); }).then(function (d) {
      if (!diskEl || !d || !d.disk) return;
      var total = d.disk.total_bytes || 0;
      var free = d.disk.free_bytes || 0;
      var used = total - free;
      var pct = total ? Math.round((used / total) * 100) : 0;
      var p = diskEl.querySelector('p');
      var bar = diskEl.querySelector('.bar i');
      if (p) p.textContent = 'disk: ' + gb(free) + ' free of ' + gb(total) + ' (' + pct + '% used)';
      if (bar) bar.style.width = pct + '%';
    }).catch(function () {
      var p = diskEl && diskEl.querySelector('p');
      if (p) p.textContent = 'disk: service unreachable — check the box.';
    });
  }

  // ---- auth -------------------------------------------------------------
  function showPass() {
    authed = false;
    if (passEl) passEl.hidden = false;
    if (mainEl) mainEl.hidden = true;
    if (queueTimer) { clearInterval(queueTimer); queueTimer = null; }
    if (passInput) passInput.focus();
  }
  function showMain() {
    authed = true;
    if (passEl) passEl.hidden = true;
    if (passErr) passErr.hidden = true;
    if (mainEl) mainEl.hidden = false;
    refreshQueue();
    if (!queueTimer) queueTimer = setInterval(refreshQueue, 2000);
  }
  function checkAuth() {
    svc('/api/queue').then(function (r) {
      if (r.status === 401) { showPass(); return; }
      if (!r.ok) throw new Error('queue check failed');
      showMain();
    }).catch(function () { showPass(); });
  }
  if (loginBtn) loginBtn.addEventListener('click', function () {
    var code = (passInput.value || '').trim();
    if (!code) return;
    loginBtn.disabled = true;
    svc('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ passcode: code }),
    }).then(function (r) {
      loginBtn.disabled = false;
      if (r.status === 401) {
        if (passErr) passErr.hidden = false;
        if (passInput) { passInput.value = ''; passInput.focus(); }
        return;
      }
      if (!r.ok) throw new Error('login failed');
      passInput.value = '';
      showMain();
    }).catch(function () {
      loginBtn.disabled = false;
      if (passErr) passErr.hidden = false;
    });
  });
  if (passInput) passInput.addEventListener('keydown', function (ev) {
    if (ev.key === 'Enter') loginBtn.click();
  });

  // ---- search -----------------------------------------------------------
  function doSearch() {
    if (!authed) return;
    var q = (qInput.value || '').trim();
    if (!q) return;
    var source = srcSel ? srcSel.value : 'youtube';
    goBtn.disabled = true;
    setStatus('searching ' + source + '…');
    resultsEl.innerHTML = '';
    svc('/api/search?q=' + encodeURIComponent(q) + '&source=' + encodeURIComponent(source))
      .then(function (r) {
        if (r.status === 401) { showPass(); throw new Error('auth'); }
        return r.json().then(function (d) { return { status: r.status, body: d }; });
      }).then(function (res) {
        goBtn.disabled = false;
        if (res.status === 429) {
          setStatus(source + ' is rate-limiting right now — wait a bit and try again.');
          return;
        }
        var items = Array.isArray(res.body) ? res.body : ((res.body && res.body.results) || []);
        if (!items.length) {
          setStatus('no results for "' + q + '".');
          return;
        }
        setStatus(items.length + ' result' + (items.length === 1 ? '' : 's') + ' — tap one to queue it.');
        items.forEach(function (it) {
          var li = document.createElement('li');
          if (it.thumbnail) {
            var img = document.createElement('img');
            img.src = it.thumbnail;
            img.alt = '';
            img.loading = 'lazy';
            li.appendChild(img);
          }
          var meta = document.createElement('div');
          meta.className = 'r-meta';
          var t = document.createElement('div');
          t.className = 'r-title';
          t.textContent = it.title || it.id;
          var sub = document.createElement('div');
          sub.className = 'r-sub';
          sub.textContent = (it.uploader || '') + (it.duration ? ' · ' + fmtDur(it.duration) : '');
          meta.appendChild(t);
          meta.appendChild(sub);
          li.appendChild(meta);
          var b = document.createElement('button');
          b.type = 'button';
          b.textContent = 'queue';
          b.addEventListener('click', function () { enqueue(it, source, b); });
          li.appendChild(b);
          resultsEl.appendChild(li);
        });
      }).catch(function (e) {
        goBtn.disabled = false;
        if (e && e.message === 'auth') return;
        setStatus('search failed — the service may be down. try again in a bit.');
      });
  }
  if (goBtn) goBtn.addEventListener('click', doSearch);
  if (qInput) qInput.addEventListener('keydown', function (ev) {
    if (ev.key === 'Enter') doSearch();
  });

  function enqueue(it, source, btn) {
    if (!authed) return;
    btn.disabled = true;
    btn.textContent = 'queuing…';
    svc('/api/enqueue', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        source: source,
        id: it.id,
        title: it.title,
        url: it.url || it.webpage_url || null,
      }),
    }).then(function (r) {
      if (r.status === 401) { showPass(); throw new Error('auth'); }
      return r.json();
    }).then(function (d) {
      if (d && d.status === 'already') {
        btn.textContent = 'in library';
        setStatus('already in the library — not queued again.');
      } else {
        btn.textContent = 'queued';
        setStatus('queued: ' + (it.title || it.id) + ' — watch it below.');
      }
      refreshQueue();
    }).catch(function (e) {
      if (e && e.message === 'auth') return;
      btn.disabled = false;
      btn.textContent = 'queue';
      setStatus('could not queue it — try again.');
    });
  }

  // ---- playlist ---------------------------------------------------------
  if (plGo) plGo.addEventListener('click', function () {
    if (!authed) return;
    var url = (plUrl.value || '').trim();
    if (!url) return;
    var source = srcSel ? srcSel.value : 'youtube';
    plGo.disabled = true;
    setStatus('reading the playlist…');
    svc('/api/enqueue', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source: source, playlist_url: url }),
    }).then(function (r) {
      if (r.status === 401) { showPass(); throw new Error('auth'); }
      return r.json();
    }).then(function (d) {
      plGo.disabled = false;
      var n = (d && d.queued) || 0;
      var skipped = (d && d.skipped) || 0;
      setStatus('queued ' + n + ' track' + (n === 1 ? '' : 's') + ' from the playlist'
        + (skipped ? ' (' + skipped + ' already in the library)' : '') + '.');
      plUrl.value = '';
      refreshQueue();
    }).catch(function (e) {
      plGo.disabled = false;
      if (e && e.message === 'auth') return;
      setStatus('could not read that playlist — check the url.');
    });
  });

  // ---- download queue ---------------------------------------------------
  function refreshQueue() {
    if (!authed) return;
    svc('/api/queue').then(function (r) {
      if (r.status === 401) { showPass(); throw new Error('auth'); }
      return r.json();
    }).then(function (d) {
      var jobs = Array.isArray(d) ? d : ((d && d.jobs) || []);
      queueEl.innerHTML = '';
      if (!jobs.length) {
        var li0 = document.createElement('li');
        li0.innerHTML = '<span class="sub">queue is empty — search above and queue something.</span>';
        queueEl.appendChild(li0);
        return;
      }
      jobs.forEach(function (job) {
        var li = document.createElement('li');
        var name = document.createElement('span');
        name.style.flex = '1';
        name.style.minWidth = '0';
        name.textContent = (job.title || job.origin_id || job.job_id) + ' · ' + (job.source || '');
        var st = document.createElement('span');
        st.className = 'st ' + (job.status || '');
        st.textContent = job.status || '';
        li.appendChild(name);
        li.appendChild(st);
        if (job.error) {
          var err = document.createElement('span');
          err.className = 'sub';
          err.textContent = job.error;
          li.appendChild(err);
        }
        if (job.status === 'failed') {
          var rb = document.createElement('button');
          rb.type = 'button';
          rb.textContent = 'retry';
          rb.addEventListener('click', function () {
            svc('/api/retry', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ job_id: job.job_id }),
            }).then(function () { refreshQueue(); }).catch(function () {});
          });
          li.appendChild(rb);
        }
        queueEl.appendChild(li);
      });
    }).catch(function (e) {
      if (e && e.message === 'auth') return;
      /* queue poll is best-effort; the disk poll reports outages */
    });
  }

  refreshDisk();
  diskTimer = setInterval(refreshDisk, 30000);
  checkAuth();
})();
