#!/usr/bin/env python3
"""Build an audio-only repair overlay for the 2026-12-16 edition.

Takes the repaired clips from a work dir, writes new shards for just those keys,
remaps only those keys in the index maps, refreshes their entries in the
approved manifest, and zips the delta. Cards, text, layout and app shell are
not touched: the zip carries only learn/audio/* shards, the two index maps and
the approved manifest.
"""
import base64
import hashlib
import json
import pathlib
import shutil
import subprocess
import zipfile

DAY = pathlib.Path('/tmp/gk/qctest')       # repaired clips
LIVE = pathlib.Path('/tmp/gk/live16')        # current live site tree (6285 keys)
CF = pathlib.Path('/tmp/gk/cf/learn/audio/media')
OUT = pathlib.Path('/tmp/gk/out16fix')
KEYS = [
    'gk_20261216_telangana_1',
    'gk_20261216_telangana_1__en',
    'gk_20261216_telangana_2',
    'gk_20261216_telangana_2__en',
    'gk_20261216_india_1',
    'gk_20261216_india_1__en',
]
START = 34660  # current max shard is 34659


def duration(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(p)],
                       capture_output=True, text=True)
    return round(float(r.stdout.strip()), 2)


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / 'learn/audio').mkdir(parents=True)
    (OUT / 'gkdaily').mkdir(parents=True)

    texts = json.loads((DAY / 'texts.json').read_text())
    idx = json.loads((LIVE / 'learn/audio/index.json').read_text())
    idxm = json.loads((LIVE / 'learn/audio/index_m.json').read_text())
    n0, n0m = len(idx), len(idxm)
    assert n0 == 6285 and n0m == 6285, (n0, n0m)
    old = {k: (idx[k], idxm[k]) for k in KEYS}

    manifest = json.loads((LIVE / 'gkdaily/approved-20261216-manifest.json').read_text())
    rows = []
    shards = [KEYS[i:i + 3] for i in range(0, len(KEYS), 3)]
    for i, chunk in enumerate(shards):
        name_o, name_m = 'gko%d' % (START + i), 'gkm%d' % (START + i)
        po, pm = [], []
        for k in chunk:
            mp3 = (DAY / 'mp3' / (k + '.mp3')).read_bytes()
            ogg = (DAY / 'ogg' / (k + '.ogg')).read_bytes()
            po.append('"%s": "data:audio/ogg;base64,%s"' % (k, base64.b64encode(ogg).decode()))
            pm.append('"%s": "data:audio/mpeg;base64,%s"' % (k, base64.b64encode(mp3).decode()))
            dm, do = duration(DAY / 'mp3' / (k + '.mp3')), duration(DAY / 'ogg' / (k + '.ogg'))
            sha = hashlib.sha256(mp3).hexdigest()
            manifest[k].update({'sha256': sha, 'chars': len(texts[k]), 'mp3_s': dm, 'ogg_s': do,
                                'cps': round(len(texts[k]) / dm, 1), 'verdict': 'pass',
                                'repair': '2026-12-16 audio-only repair: edge-tts short read, resynthesised per sentence'})
            idx[k], idxm[k] = name_o, name_m
            for ext, b in (('mp3', mp3), ('ogg', ogg)):
                t = CF / (hashlib.sha256(b).hexdigest() + '.' + ext)
                if not t.exists():
                    t.write_bytes(b)
            rows.append((k, len(texts[k]), dm, do, round(len(texts[k]) / dm, 1), old[k], (name_o, name_m)))
        (OUT / 'learn/audio' / (name_o + '.js')).write_text(
            'window.__AUD=window.__AUD||{};Object.assign(window.__AUD,{' + ','.join(po) + '});')
        (OUT / 'learn/audio' / (name_m + '.js')).write_text(
            'window.__AUD=window.__AUD||{};Object.assign(window.__AUD,{' + ','.join(pm) + '});')

    assert len(idx) == n0 and len(idxm) == n0m, 'repair must not change key counts'
    (OUT / 'learn/audio/index.json').write_text(json.dumps(idx, sort_keys=True, separators=(',', ':')))
    (OUT / 'learn/audio/index_m.json').write_text(json.dumps(idxm, sort_keys=True, separators=(',', ':')))
    (OUT / 'gkdaily/approved-20261216-manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + '\n')

    zp = OUT / '1-gk-dec16-audio-repair-overlay.zip'
    files = sorted(p for p in OUT.rglob('*') if p.is_file() and p.name != zp.name)
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            z.write(p, str(p.relative_to(OUT)))
    sha = hashlib.sha256(zp.read_bytes()).hexdigest()
    print('zip files', len(files), 'bytes', zp.stat().st_size)
    print('SHA256', sha)
    for k, chars, dm, do, cps, oldnames, newnames in rows:
        print('%-34s %4d chars  mp3 %5.1fs  ogg %5.1fs  %.1f cps  %s -> %s' % (k, chars, dm, do, cps, oldnames, newnames))
    print('media files now', len(list(CF.glob('*'))))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
