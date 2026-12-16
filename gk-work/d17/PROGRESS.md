# Dec 17 edition - progress

State at 22:29 IST Dec 16 (run cut by the 35-minute limit, not by a blocker):

DONE
- Content: 7 cards (SSC-Inter merger draft, Metro Phase-I takeover, Chinakuri mine toll 18, IJR 56,002 pending, Modi in Brussels/EU deal, Russia-Ukraine prisoner swap, static FTA), 2 readings, 10 quiz. All from The Hindu 16 Dec (evening wrap, morning digest, two Telangana articles) and Reuters 16 Dec.
- 58 clips synthesised, dual codec, guard clean, ASR QC pass (qc-manifest.json here). Telugu readings rewritten to spell the arithmetic in words after the ASR showed the symbols (÷ × ≈) reading badly.
- content.json / latest.json / listen.tsv / texts.json / order.json built for ED 2026-12-17.

REMAINING
1. /tmp/gk/site holds the base tree: live index.json + index_m.json (6285 keys, max shard 34661 - the dec16 repair shards), live gkdaily/app.js (head 2026-12-16), and index.html + sw.js from the dec16 overlay (v=191, CACHE='akn-gkdaily-41').
2. pack.py in /tmp/gk/d17 is patched: assert n0 == 6285, START = 34662, old_head "['2026-12-16'", v=191 -> 192, zip 1-gk-dec17-delta-overlay.zip, qc gate wired.
3. Run `python3 /tmp/gk/d17/pack.py` in /tmp/gk/d17 -> /tmp/gk/out.
4. Media snapshot: /tmp/gk/cf/learn/audio/media must hold every file before deploying (download existing by listing digests in the retained shards, add the new 116). Then `wrangler pages deploy cf --project-name aksharana-lesson-audio-01 --branch main` (wrangler at /tmp/wr/node_modules/.bin/wrangler; reinstall with `npm i wrangler` if /tmp was wiped).
5. Push the zip to balloon-pop-maths main with the PAT askpass (/tmp/ap.sh -> ~/.vault/github-personal-access-token-71e398/password, restore with `tools vault write-file --name 'GitHub Personal Access Token' --key password --return-channel none`).
6. Edit .github/workflows/recording-pages.yml in the GitHub web UI (config-h browser; PAT has no workflow scope): add the dec17 sha to the expected dict and the dec17 apply block after the repair16 block, then verify the blob sha against the local file. Cancel the duplicate run from the zip push.
7. Poll CI, verify live latest.json is 2026-12-17, app.js head 2026-12-17, index maps 6343, shards gko34662.., media 200s and CORS, then report to parent.

22:29 update: pack.py ran and BUILT THE ZIP before failing at the media copy (the media dir did not exist in the fresh sandbox).
- /tmp/gk/out/1-gk-dec17-delta-overlay.zip, 18,199,297 bytes, sha256 b0d1f20020f23470f3a40983675196f49140d5a5d30b830e2fd85b88f0391671
- out/learn/audio/index.json and index_m.json: 6343 keys each (6285 + 58), max shard 34681
- out/learn/audio has 40 shard files (20 gko + 20 gkm)
Do NOT rebuild the zip; only the media snapshot remains before the deploy.
