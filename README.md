# player

web media player for oz's own music. every play tracked, year-end recaps.

- library seed: 626 soundcloud tracks (on ec2 at audio.casuconsulto.click)
  + 605 published suno tracks (also on ec2, split suno/v45-originals + suno/published)
- no videos, no unpublished suno, no drive files, no gemini descriptions
- a play counts once you've listened for 30 seconds (or heard the whole
  track, for tracks under 30s) — seeking past 30 seconds does not count.
  the play event sends only the seconds not already reported as listen
  deltas, so listen time is never double-counted.
- inline player on the index: tap a track to play it right there, no new
  page. the queue is that track plus everything after it in the current
  visible list order (filtered order, when a filter is on); auto-advance
  on track end; up-next panel shows the queue with remove / move up / move
  down; prev restarts the track when more than ~3s in, otherwise goes back.
  track pages stay as permalinks and the no-js fallback.
- playlists: named, stored server-side in the same kv store. create one
  from the index, tap + on any track to add it, play loads the playlist
  as the queue in order.
- custom js player on track pages: the audio element streams, js owns
  the controls (play/pause, seek bar, elapsed/total) and the tracking.
  listened time is raw seconds actually played — pause-aware, replays
  count again — sent as deltas to /api/player/listen on pause, ended and
  pagehide (sendbeacon). recaps show total minutes listened next to the
  play counts. the direct mp3 link stays on the page as the fallback.
- play log lives in the shared hardchats-kv store under the `player:` prefix
- the library is static and works with js off; the player chrome, play
  logging and recaps are progressive enhancement

## build

```
python3 build.py
```

regenerates `data.json`, `index.html`, `recaps/index.html` and all
`track/<slug>/` pages from the two source indexes. api/player/_meta.js and
api/player/_ids.js are generated too — do not hand-edit them.

## deploy

real vercel cli from a clean temp dir (index.html + data.json + assets/ +
api/ + track/ + recaps/ + manifest.json + apple-touch-icon.png + .vercel/),
always with --archive=tgz (the plain multi-file upload hit vercel's
free-tier api-upload-free rate limit in Dec 2026):

```
~/workspace/vercel-cli/node_modules/.bin/vercel deploy --prod --yes --scope ozmos --archive=tgz
```

## api

- POST /api/player/play { track_id, listened_seconds } — log a play
- POST /api/player/listen { track_id, listened_seconds } — log a listen-time delta
- GET /api/player/stats?year=2026|all — totals, top tracks/artists, by day
- GET /api/player/playlists — list playlists (id, name, track count)
- POST /api/player/playlists { name } — create a playlist
- GET /api/player/playlist?id= — full playlist (track ids in order)
- POST /api/player/playlist { id, action: 'add'|'remove', track_id }
- DELETE /api/player/playlist?id= — delete a playlist

kv keys (shared hardchats-kv store, `player:` prefix): `player:plays`
(play + listen events, newest first), `player:playlist_ids` (playlist
ids, newest first), `player:playlist:<id>` (json playlist).

## known gaps

- the play-log and playlist POST endpoints are unauthenticated for now,
  same standing as the music explorer's notes api. a passcode gate can
  come later.
- live at tunes.casuconsulto.click (oz's call, Dec 7 2026).
