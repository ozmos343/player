#!/usr/bin/env python3
"""tunes-add: download/tag service for the tunes player.

Single-process stdlib service (ThreadingHTTPServer + worker thread).
Endpoints on 0.0.0.0:8471. See task spec for the contract.
"""
import hashlib
import hmac
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1.0.0"
BASE = os.path.dirname(os.path.abspath(__file__))
QUEUE_FILE = os.path.join(BASE, "queue.json")
LIBRARY_FILE = os.path.join(BASE, "library.json")
TMP_DIR = os.path.join(BASE, "tmp")
AUDIO_ROOT = "/home/ubuntu/music-audio"
YT_DIR = os.path.join(AUDIO_ROOT, "youtube")
SC_DIR = os.path.join(AUDIO_ROOT, "soundcloud")
AUDIO_HOST = "https://audio.casuconsulto.click"
# absolute: systemd's PATH does not include the venv
YTDLP = os.path.join(BASE, "venv", "bin", "yt-dlp")

# ---------------------------------------------------------------- env
ENV = {}
_env_path = os.path.join(BASE, ".env")
if os.path.exists(_env_path):
    with open(_env_path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            ENV[k.strip()] = v.strip()

PASSCODE_SHA256 = ENV.get("PASSCODE_SHA256", "")
SESSION_SECRET = ENV.get("SESSION_SECRET", "unset")
ACOUSTID_KEY = ENV.get("ACOUSTID_KEY", "")

COOKIE_NAME = "tunes-add-session"
MB_UA = "tunes-add/1.0 (oz)"

# ---------------------------------------------------------------- state
state_lock = threading.Lock()
queue = []          # list of job dicts
library = []        # list of completed entries
_mb_lock = threading.Lock()
_mb_last = 0.0
_du_cache = {"ts": 0, "bytes": 0}


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def load_state():
    global queue, library
    with state_lock:
        queue = load_json(QUEUE_FILE, [])
        library = load_json(LIBRARY_FILE, [])


def save_queue():
    with state_lock:
        save_json(QUEUE_FILE, queue)


def save_library():
    with state_lock:
        save_json(LIBRARY_FILE, library)


def now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


# ---------------------------------------------------------------- helpers
def sanitize(name):
    name = re.sub(r'[/\\:*?"<>|]', "", name)
    name = re.sub(r"[\x00-\x1f\x7f]", "", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name[:150]


SUFFIXES = [
    "official video", "official music video", "official audio",
    "official lyric video", "lyric video", "lyrics", "official lyrics",
    "audio", "music video", "4k remaster", "4k remastered", "remaster",
    "remastered", "remastered hd", "hd", "hq", "official hd video",
    "visualizer", "official visualizer",
]


def clean_title(t):
    """Strip trailing known parenthetical/bracket suffixes, repeatedly."""
    t = (t or "").strip()
    changed = True
    while changed:
        changed = False
        m = re.match(r"^(.*?)\s*[\(\[]\s*([^\)\]]+?)\s*[\)\]]\s*$", t)
        if m and m.group(2).strip().lower() in SUFFIXES:
            t = m.group(1).strip()
            changed = True
    return t


def split_artist_title(title, uploader):
    """Best-effort 'Artist - Title' split; fall back to uploader as artist."""
    t = clean_title(title)
    if " - " in t:
        artist, rest = t.split(" - ", 1)
        return artist.strip(), clean_title(rest)
    return (uploader or "").strip(), t


def run(cmd, timeout=60, **kw):
    return subprocess.run(cmd, capture_output=True, text=True,
                          timeout=timeout, **kw)


def yt_dlp_json(args, timeout=120):
    """Run yt-dlp --dump-json; return list of parsed JSON objects."""
    # NOTE: no --no-playlist here: ytsearch/scsearch results ARE playlists
    # and --no-playlist makes yt-dlp hit YouTube's bot-check path.
    cmd = [YTDLP, "--dump-json", "--no-download", "--no-warnings"] + args
    p = run(cmd, timeout=timeout)
    out = []
    for line in (p.stdout or "").splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out, p


def music_audio_bytes():
    global _du_cache
    now = time.time()
    if now - _du_cache["ts"] < 60:
        return _du_cache["bytes"]
    try:
        p = run(["du", "-sb", AUDIO_ROOT], timeout=120)
        n = int(p.stdout.split()[0])
    except Exception:
        n = 0
    _du_cache = {"ts": now, "bytes": n}
    return n


# ---------------------------------------------------------------- auth
def session_token():
    return hmac.new(SESSION_SECRET.encode(), b"tunes-add-session",
                    hashlib.sha256).hexdigest()


def authed(handler):
    cookie = handler.headers.get("Cookie", "")
    for part in cookie.split(";"):
        part = part.strip()
        if part.startswith(COOKIE_NAME + "="):
            val = part[len(COOKIE_NAME) + 1:]
            return hmac.compare_digest(val, session_token())
    return False


# ---------------------------------------------------------------- tagging
def _norm_artist(s):
    s = (s or "").lower().strip()
    s = re.sub(r"^the\s+", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def artist_matches(native, candidate):
    """Guard against MusicBrainz/AcoustID returning a cover by another artist."""
    n, c = _norm_artist(native), _norm_artist(candidate)
    if not n or not c:
        return False
    return n == c or n in c or c in n


def mb_search(artist, title):
    """MusicBrainz recording search; top result only if score >= 90."""
    if not artist or not title:
        return None
    global _mb_last
    with _mb_lock:
        wait = 1.0 - (time.time() - _mb_last)
        if wait > 0:
            time.sleep(wait)
        _mb_last = time.time()
    q = "artist:%s AND recording:%s" % (artist, title)
    url = ("https://musicbrainz.org/ws/2/recording/?query="
           + urllib.parse.quote(q) + "&fmt=json&limit=1")
    req = urllib.request.Request(url, headers={"User-Agent": MB_UA})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.load(r)
    except Exception:
        return None
    recs = data.get("recordings") or []
    if not recs or recs[0].get("score", 0) < 90:
        return None
    rec = recs[0]
    artist_name = None
    ac = rec.get("artist-credit") or []
    if ac:
        artist_name = ac[0].get("artist", {}).get("name")
    # reject covers / wrong-artist matches even at high score
    if not artist_matches(artist, artist_name):
        return None
    album, date = None, None
    rels = rec.get("releases") or []
    if rels:
        album = rels[0].get("title")
        date = rels[0].get("date")
    return {"artist": artist_name, "title": rec.get("title"),
            "album": album, "date": date}


def acoustid_lookup(mp3_path, expected_artist=None):
    """fpcalc + AcoustID; top recording score >= 0.7 -> MusicBrainz tags."""
    if not ACOUSTID_KEY:
        return None
    try:
        p = run(["fpcalc", "-json", mp3_path], timeout=60)
        fp = json.loads(p.stdout)
        duration, fingerprint = fp.get("duration"), fp.get("fingerprint")
        if not duration or not fingerprint:
            return None
    except Exception:
        return None
    body = urllib.parse.urlencode({
        "client": ACOUSTID_KEY, "meta": "recordings+releases",
        "duration": duration, "fingerprint": fingerprint,
    }).encode()
    req = urllib.request.Request(
        "https://api.acoustid.org/v2/lookup", data=body,
        headers={"User-Agent": MB_UA,
                 "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.load(r)
    except Exception:
        return None
    results = data.get("results") or []
    best = None
    for res in results:
        if res.get("score", 0) >= 0.7:
            recs = res.get("recordings") or []
            if recs:
                best = recs[0]
                break
    if not best:
        return None
    artists = best.get("artists") or []
    artist = artists[0].get("name") if artists else None
    # reject a fingerprint match on a cover by another artist
    if expected_artist and not artist_matches(expected_artist, artist):
        return None
    album, date = None, None
    rels = best.get("releases") or []
    if rels:
        album = rels[0].get("title")
        date = rels[0].get("date")
    return {"artist": artist, "title": best.get("title"),
            "album": album, "date": date}


# ---------------------------------------------------------------- worker
def set_job(job_id, **fields):
    with state_lock:
        for j in queue:
            if j["job_id"] == job_id:
                j.update(fields)
                break
    save_queue()


def find_job(job_id):
    with state_lock:
        for j in queue:
            if j["job_id"] == job_id:
                return dict(j)
    return None


def process_job(job):
    job_id = job["job_id"]
    source = job["source"]
    origin_id = job["origin_id"]
    tmpdir = os.path.join(TMP_DIR, job_id)
    try:
        set_job(job_id, status="downloading")
        os.makedirs(tmpdir, exist_ok=True)
        if source == "youtube":
            url = "https://www.youtube.com/watch?v=" + origin_id
        else:
            url = job.get("origin_url") or ("https://soundcloud.com/" + origin_id)
        # 1. download best audio + metadata
        out_tmpl = os.path.join(tmpdir, "audio.%(ext)s")
        cmd = [YTDLP, "--no-playlist", "--no-warnings",
               "-f", "bestaudio/best", "--write-info-json",
               "-o", out_tmpl, url]
        try:
            p = run(cmd, timeout=600)
        except subprocess.TimeoutExpired:
            raise RuntimeError("download timed out")
        if p.returncode != 0:
            err = (p.stderr or p.stdout or "yt-dlp failed").strip().splitlines()
            raise RuntimeError("download failed: " + (err[-1][:200] if err else "unknown"))
        info_path = os.path.join(tmpdir, "audio.info.json")
        info = {}
        if os.path.exists(info_path):
            with open(info_path) as f:
                info = json.load(f)
        audio_file = None
        for fn in os.listdir(tmpdir):
            if fn.startswith("audio.") and not fn.endswith(".info.json"):
                audio_file = os.path.join(tmpdir, fn)
                break
        if not audio_file:
            raise RuntimeError("no audio file downloaded")

        # 2. native metadata
        if source == "youtube":
            artist, title = split_artist_title(info.get("title", ""),
                                               info.get("uploader", ""))
            album = ""
            date = (info.get("upload_date") or "")[:4]
            genre = ""
            thumb = info.get("thumbnail")
            origin_url = url
        else:
            artist = info.get("artist") or info.get("uploader") or ""
            title = info.get("title") or ""
            album = info.get("album") or ""
            date = (info.get("upload_date") or "")[:4]
            genre = info.get("genre") or ""
            thumb = info.get("thumbnail")
            origin_url = info.get("webpage_url") or url

        # 3. ffmpeg -> mp3 192k, final filename
        stem = sanitize("%s - %s [%s]" % (artist or "Unknown Artist",
                                          title or origin_id, origin_id))
        subdir = YT_DIR if source == "youtube" else SC_DIR
        os.makedirs(subdir, exist_ok=True)
        mp3_path = os.path.join(subdir, stem + ".mp3")
        if os.path.exists(mp3_path):
            # same origin id in the name: reuse, do not overwrite
            pass
        else:
            p = run(["ffmpeg", "-y", "-v", "error", "-i", audio_file,
                     "-vn", "-codec:a", "libmp3lame", "-b:a", "192k",
                     mp3_path], timeout=300)
            if p.returncode != 0 or not os.path.exists(mp3_path):
                raise RuntimeError("ffmpeg failed: " + (p.stderr or "")[:200])
        os.chmod(mp3_path, 0o644)

        # 4. cover art
        cover_url = None
        jpg_path = None
        if thumb:
            try:
                req = urllib.request.Request(
                    thumb, headers={"User-Agent": MB_UA})
                with urllib.request.urlopen(req, timeout=30) as r:
                    raw = r.read()
                raw_path = os.path.join(tmpdir, "cover_raw")
                with open(raw_path, "wb") as f:
                    f.write(raw)
                jpg_path = os.path.join(subdir, stem + ".jpg")
                p = run(["ffmpeg", "-y", "-v", "error", "-i", raw_path,
                         jpg_path], timeout=60)
                if p.returncode == 0 and os.path.exists(jpg_path):
                    os.chmod(jpg_path, 0o644)
                    cover_url = AUDIO_HOST + ("/youtube/" if source == "youtube"
                                              else "/soundcloud/") + \
                        urllib.parse.quote(os.path.basename(jpg_path))
                else:
                    jpg_path = None
            except Exception:
                jpg_path = None
                cover_url = None

        # 5. tagging: native -> fingerprint (if key) -> MB search
        set_job(job_id, status="tagging")
        tag_source = "native"
        tags = {"artist": artist, "title": title, "album": album,
                "date": date, "genre": genre}
        fp = acoustid_lookup(mp3_path, artist) if ACOUSTID_KEY else None
        if fp and (fp.get("artist") or fp.get("title")):
            tag_source = "fingerprint"
            for k in ("artist", "title", "album", "date"):
                if fp.get(k):
                    tags[k] = fp[k]
        else:
            mb = mb_search(artist, title)
            if mb and (mb.get("artist") or mb.get("title")):
                tag_source = "musicbrainz-search"
                for k in ("artist", "title", "album", "date"):
                    if mb.get(k):
                        tags[k] = mb[k]
        set_job(job_id, tag_source=tag_source)

        from mutagen.easyid3 import EasyID3
        from mutagen.id3 import ID3, COMM
        try:
            audio = EasyID3(mp3_path)
        except Exception:
            audio = EasyID3()
            audio.save(mp3_path)
            audio = EasyID3(mp3_path)
        if tags["title"]:
            audio["title"] = tags["title"]
        if tags["artist"]:
            audio["artist"] = tags["artist"]
        audio["album"] = tags["album"] or ""
        if tags["date"]:
            audio["date"] = tags["date"]
        if tags["genre"]:
            audio["genre"] = tags["genre"]
        audio.save()
        id3 = ID3(mp3_path)
        id3.add(COMM(encoding=3, lang="eng", desc="", text=origin_url))
        id3.save()

        # duration
        duration = None
        try:
            from mutagen.mp3 import MP3
            duration = int(MP3(mp3_path).info.length)
        except Exception:
            duration = info.get("duration")

        entry = {
            "id": ("yt:" if source == "youtube" else "sc:") + origin_id,
            "title": tags["title"] or title or origin_id,
            "artist": tags["artist"] or artist or "",
            "album": tags["album"] or "",
            "duration": duration,
            "audio_url": AUDIO_HOST + ("/youtube/" if source == "youtube"
                                       else "/soundcloud/") +
                         urllib.parse.quote(os.path.basename(mp3_path)),
            "cover_url": cover_url,
            "added_at": now_iso(),
            "origin_url": origin_url,
            "source": source,
        }
        with state_lock:
            if not any(e["id"] == entry["id"] for e in library):
                library.append(entry)
        save_library()
        set_job(job_id, status="done", finished_at=now_iso(),
                tag_source=tag_source)
    except Exception as e:
        set_job(job_id, status="failed", error=str(e)[:300],
                finished_at=now_iso())
        # clean partial output: remove mp3/jpg for this origin id
        try:
            subdir = YT_DIR if source == "youtube" else SC_DIR
            for fn in os.listdir(subdir):
                if fn.endswith("[" + origin_id + "].mp3") or \
                   fn.endswith("[" + origin_id + "].jpg"):
                    os.unlink(os.path.join(subdir, fn))
        except Exception:
            pass
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def worker_loop():
    while True:
        job = None
        with state_lock:
            for j in queue:
                if j["status"] == "queued":
                    job = dict(j)
                    break
        if job:
            process_job(job)
        else:
            time.sleep(10)


# ---------------------------------------------------------------- HTTP
ALLOWED_ORIGIN_RE = re.compile(
    r"^https://(tunes\.casuconsulto.click|audio\.casuconsulto.click"
    r"|player-phi-ochre\.vercel\.app|player-[a-z0-9-]+\.vercel\.app)$")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        print("%s %s" % (self.address_string(), fmt % args), flush=True)

    # -- response helpers
    def _cors(self):
        origin = self.headers.get("Origin", "")
        if origin and ALLOWED_ORIGIN_RE.match(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Credentials", "true")
            self.send_header("Vary", "Origin")

    def _json(self, code, obj, extra_headers=None):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        try:
            return json.loads(raw.decode() or "{}")
        except Exception:
            return {}

    def _require_auth(self):
        if not authed(self):
            self._json(401, {"error": "unauthorized"})
            return False
        return True

    # -- routes
    def do_OPTIONS(self):
        origin = self.headers.get("Origin", "")
        self.send_response(204)
        if origin and ALLOWED_ORIGIN_RE.match(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Credentials", "true")
            self.send_header("Access-Control-Allow-Methods",
                             "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers",
                             "Content-Type, Authorization")
            self.send_header("Vary", "Origin")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        try:
            self._do_GET()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            print("GET error: %r" % e, flush=True)
            try:
                self._json(500, {"error": "internal error"})
            except Exception:
                pass

    def _do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        if path == "/api/status":
            return self._status()
        if path == "/api/library.json":
            with state_lock:
                lib = sorted(library, key=lambda e: e.get("added_at", ""))
            return self._json(200, lib)
        if path == "/api/login":
            return self._json(200, {"ok": True, "message": "POST passcode to log in"})
        if path == "/api/search":
            if not self._require_auth():
                return
            return self._search(qs)
        if path == "/api/queue":
            if not self._require_auth():
                return
            with state_lock:
                jobs = sorted(queue, key=lambda j: j.get("added_at", ""),
                              reverse=True)
            return self._json(200, jobs)
        self._json(404, {"error": "not found"})

    def do_POST(self):
        try:
            self._do_POST()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            print("POST error: %r" % e, flush=True)
            try:
                self._json(500, {"error": "internal error"})
            except Exception:
                pass

    def _do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path == "/api/login":
            return self._login()
        if path == "/api/enqueue":
            if not self._require_auth():
                return
            return self._enqueue()
        if path == "/api/retry":
            if not self._require_auth():
                return
            return self._retry()
        self._json(404, {"error": "not found"})

    def _status(self):
        usage = shutil.disk_usage(AUDIO_ROOT)
        with state_lock:
            counts = {"queued": 0, "downloading": 0, "done": 0, "failed": 0}
            for j in queue:
                s = j.get("status")
                if s in ("queued",):
                    counts["queued"] += 1
                elif s in ("downloading", "tagging"):
                    counts["downloading"] += 1
                elif s == "done":
                    counts["done"] += 1
                elif s == "failed":
                    counts["failed"] += 1
        self._json(200, {
            "version": VERSION,
            "disk": {"total_bytes": usage.total, "free_bytes": usage.free,
                     "used_bytes": usage.used,
                     "music_audio_bytes": music_audio_bytes()},
            "queue": counts,
        })

    def _login(self):
        data = self._body()
        pw = data.get("passcode", "")
        digest = hashlib.sha256(pw.encode()).hexdigest()
        if not PASSCODE_SHA256 or not hmac.compare_digest(digest, PASSCODE_SHA256):
            return self._json(401, {"error": "bad passcode"})
        headers = {
            "Set-Cookie": "%s=%s; HttpOnly; Secure; SameSite=Lax; Path=/; "
                          "Max-Age=%d" % (COOKIE_NAME, session_token(), 30 * 86400)
        }
        self._json(200, {"ok": True}, extra_headers=headers)

    def _search(self, qs):
        q = (qs.get("q") or [""])[0].strip()
        source = (qs.get("source") or ["youtube"])[0]
        if not q:
            return self._json(400, {"error": "missing q"})
        if source == "soundcloud":
            term = "scsearch10:" + q
        else:
            term = "ytsearch10:" + q
        try:
            results, p = yt_dlp_json(["--flat-playlist", term], timeout=40)
        except subprocess.TimeoutExpired:
            return self._json(504, {"error": "search timed out"})
        if p.returncode != 0 and not results:
            err = (p.stderr or "").lower()
            if "429" in err or "too many requests" in err:
                return self._json(429, {"error": "youtube rate-limited, retry in a bit"})
            return self._json(502, {"error": "search failed"})
        out = []
        for r in results[:10]:
            thumb = r.get("thumbnail")
            if not thumb:
                thumbs = r.get("thumbnails") or []
                if thumbs:
                    thumb = thumbs[-1].get("url")
            out.append({
                "id": r.get("id"),
                "title": r.get("title"),
                "uploader": r.get("uploader") or r.get("channel"),
                "duration": r.get("duration"),
                "thumbnail": thumb,
                "url": r.get("webpage_url"),
            })
        self._json(200, out)

    def _enqueue(self):
        data = self._body()
        source = data.get("source", "youtube")
        origin_id = data.get("id")
        title = data.get("title", "")
        origin_url = data.get("url") or data.get("origin_url") or ""
        playlist_url = data.get("playlist_url")
        entries = []
        if playlist_url:
            try:
                results, p = yt_dlp_json(["--flat-playlist", playlist_url],
                                         timeout=120)
            except subprocess.TimeoutExpired:
                return self._json(504, {"error": "playlist lookup timed out"})
            if p.returncode != 0 and not results:
                err = (p.stderr or "").lower()
                if "429" in err:
                    return self._json(429, {"error": "youtube rate-limited, retry in a bit"})
                return self._json(502, {"error": "playlist lookup failed"})
            for r in results[:200]:
                entries.append({"id": r.get("id"),
                                "title": r.get("title", ""),
                                "url": r.get("webpage_url", "")})
        elif origin_id:
            entries.append({"id": origin_id, "title": title, "url": origin_url})
        else:
            return self._json(400, {"error": "missing id or playlist_url"})
        queued, skipped = 0, 0
        with state_lock:
            done_ids = {"%s:%s" % (e.get("source"), e["id"].split(":", 1)[-1])
                        for e in library}
            active = {(j["source"], j["origin_id"]) for j in queue
                      if j.get("status") in ("queued", "downloading", "tagging")}
        for e in entries:
            if not e["id"]:
                skipped += 1
                continue
            key = (source, e["id"])
            done_key = "%s:%s" % (source, e["id"])
            if done_key in done_ids or key in active:
                skipped += 1
                continue
            job = {
                "job_id": "%s-%s" % (int(time.time() * 1000),
                                     hashlib.sha256(
                                         (source + e["id"]).encode()).hexdigest()[:8]),
                "source": source, "origin_id": e["id"],
                "title": e.get("title", ""), "origin_url": e.get("url", ""),
                "status": "queued", "error": None,
                "added_at": now_iso(), "finished_at": None,
                "tag_source": None,
            }
            with state_lock:
                queue.append(job)
                active.add(key)
            queued += 1
        save_queue()
        if playlist_url:
            return self._json(200, {"queued": queued, "skipped": skipped})
        if queued == 0:
            return self._json(200, {"status": "already", "skipped": skipped})
        return self._json(200, {"status": "queued", "queued": queued,
                                "skipped": skipped})

    def _retry(self):
        data = self._body()
        job_id = data.get("job_id")
        with state_lock:
            found = None
            for j in queue:
                if j["job_id"] == job_id:
                    found = j
                    break
        if not found:
            return self._json(404, {"error": "job not found"})
        if found.get("status") != "failed":
            return self._json(400, {"error": "only failed jobs can be retried"})
        set_job(job_id, status="queued", error=None, finished_at=None)
        self._json(200, {"ok": True})


def main():
    os.makedirs(YT_DIR, exist_ok=True)
    os.makedirs(SC_DIR, exist_ok=True)
    os.makedirs(TMP_DIR, exist_ok=True)
    load_state()
    threading.Thread(target=worker_loop, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", 8471), Handler)
    print("tunes-add %s listening on 0.0.0.0:8471" % VERSION, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
