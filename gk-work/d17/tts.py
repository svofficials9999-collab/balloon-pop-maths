# -*- coding: utf-8 -*-
import asyncio, json, pathlib, sys, subprocess, concurrent.futures
import edge_tts

D = pathlib.Path('/tmp/gk/d17')
TEXTS = json.loads((D / 'texts.json').read_text())
ORDER = json.loads((D / 'order.json').read_text())
MP3 = D / 'mp3'; OGG = D / 'ogg'
MP3.mkdir(exist_ok=True); OGG.mkdir(exist_ok=True)
VOICE = {'te': 'te-IN-ShrutiNeural', 'en': 'en-IN-NeerjaNeural'}


async def one(k, sem):
    lang = 'en' if k.endswith('__en') else 'te'
    out = MP3 / (k + '.mp3')
    if out.exists() and out.stat().st_size > 2000:
        return ('cached', k)
    async with sem:
        for attempt in range(3):
            try:
                c = edge_tts.Communicate(TEXTS[k], VOICE[lang], rate='+0%')
                await c.save(str(out))
                if out.stat().st_size > 2000:
                    return ('ok', k)
            except Exception as e:
                err = str(e)[:80]
                await asyncio.sleep(2 + attempt * 3)
        return ('fail:' + err, k)


async def main():
    sem = asyncio.Semaphore(6)
    res = await asyncio.gather(*[one(k, sem) for k in ORDER])
    bad = [r for r in res if not r[0].startswith('ok') and r[0] != 'cached']
    print('done', len(res), 'failed', len(bad))
    for b in bad[:10]:
        print(' ', b)
    return bad

bad = asyncio.run(main())
# encode ogg
fails = []
for k in ORDER:
    src = MP3 / (k + '.mp3'); dst = OGG / (k + '.ogg')
    if dst.exists() and dst.stat().st_size > 1000:
        continue
    r = subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(src), '-c:a', 'libopus', '-b:a', '48k', '-ac', '1', str(dst)], capture_output=True)
    if r.returncode != 0:
        fails.append((k, r.stderr.decode()[:200]))
print('ogg fails', len(fails))

# --- audio duration gate (see gk-work/pipeline/README.md) ---
import sys as _sys
_sys.path.insert(0, '/tmp/gk')
import tts_guard as _guard
if _guard.enforce(str(D)) != 0:
    raise SystemExit('audio duration gate failed: a clip still reads short')

for f in fails[:5]:
    print(f)
tot_mp3 = sum((MP3 / (k + '.mp3')).stat().st_size for k in ORDER if (MP3 / (k + '.mp3')).exists())
tot_ogg = sum((OGG / (k + '.ogg')).stat().st_size for k in ORDER if (OGG / (k + '.ogg')).exists())
print('mp3 bytes', tot_mp3, 'ogg bytes', tot_ogg)
