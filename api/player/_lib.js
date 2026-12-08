// api/player/_lib.js — shared helpers for the player api.
// mirrors api/music/_lib.js in structure: zero dependencies, kv goes
// through the upstash rest api with global fetch. no auth on the play
// endpoint by design (oz, Dec 7, 2026) — same standing as the music
// explorer's notes api; a passcode gate can come later.
//
// env:
//   KV_REST_API_URL / UPSTASH_REDIS_REST_URL
//   KV_REST_API_TOKEN / UPSTASH_REDIS_REST_TOKEN
// kv keys (shared hardchats-kv store, player: prefix):
//   player:plays — list of json play + listen events, newest first (LPUSH).
//   play events: { track_id, title, artist, source, ts, listened_seconds }
//   (type missing or 'play'). listen events add type: 'listen' and carry a
//   delta of seconds played since the last send; they add minutes, not plays.
//   player:playlist_ids — list of playlist ids, newest first.
//   player:playlist:<id> — json { id, name, created_at, updated_at, tracks: [track_id] }.

const MAX_BODY_BYTES = 256 * 1024;
const PLAYS_KEY = 'player:plays';
const PLAYS_READ_CAP = 20000;

function kvConfig() {
  const url = (process.env.KV_REST_API_URL || process.env.UPSTASH_REDIS_REST_URL || '').replace(/\/$/, '');
  const token = process.env.KV_REST_API_TOKEN || process.env.UPSTASH_REDIS_REST_TOKEN || '';
  return { url, token };
}

function kvConfigured() {
  const { url, token } = kvConfig();
  return Boolean(url && token);
}

async function kvPipeline(commands) {
  const { url, token } = kvConfig();
  if (!url || !token) throw Object.assign(new Error('kv not configured'), { status: 503 });
  const res = await fetch(`${url}/pipeline`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify(commands),
  });
  if (!res.ok) throw Object.assign(new Error(`kv pipeline failed: ${res.status}`), { status: 502 });
  const data = await res.json();
  if (data.error) throw Object.assign(new Error(`kv error: ${data.error}`), { status: 502 });
  return (Array.isArray(data) ? data : [data]).map((r) => (r && 'result' in r ? r.result : r));
}

async function kv(...command) {
  const [result] = await kvPipeline([command]);
  return result;
}

function sendJson(res, status, obj) {
  res.setHeader('Content-Type', 'application/json');
  res.setHeader('Cache-Control', 'no-store');
  res.status(status).json(obj);
}

function sendError(res, status, message) {
  sendJson(res, status, { ok: false, error: message });
}

async function readJson(req, maxBytes = MAX_BODY_BYTES) {
  if (req.body !== undefined && req.body !== null) {
    if (typeof req.body === 'string') return req.body ? JSON.parse(req.body) : {};
    if (typeof req.body === 'object') return req.body;
  }
  const chunks = [];
  let size = 0;
  for await (const chunk of req) {
    size += chunk.length;
    if (size > maxBytes) throw Object.assign(new Error('body too large'), { status: 413 });
    chunks.push(chunk);
  }
  const raw = Buffer.concat(chunks).toString('utf8');
  if (!raw) return {};
  return JSON.parse(raw);
}

module.exports = {
  MAX_BODY_BYTES, PLAYS_KEY, PLAYS_READ_CAP,
  kv, kvPipeline, kvConfigured,
  sendJson, sendError, readJson,
};
