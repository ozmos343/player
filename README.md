# player

web media player for oz's own music. every play tracked, year-end recaps.

- library seed: 626 soundcloud tracks (on ec2 at audio.casuconsulto.click)
  + 605 published suno tracks (also on ec2, split suno/v45-originals + suno/published)
- no videos, no unpublished suno, no drive files, no gemini descriptions
- a play counts after 30 seconds (or at the end, for tracks under 30s)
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

## known gaps

- the play-log POST endpoint is unauthenticated for now, same standing as
  the music explorer's notes api. a passcode gate can come later.
- live at tunes.casuconsulto.click (oz's call, Dec 7 2026).
