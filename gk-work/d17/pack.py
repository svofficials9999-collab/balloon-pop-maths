# -*- coding: utf-8 -*-
import json, pathlib, hashlib, zipfile, shutil, subprocess, re

SITE = pathlib.Path('/tmp/gk/site')
D = pathlib.Path('/tmp/gk/d17')

# --- audio duration gate: refuse to publish a short clip ---
import pathlib as _pl
_qc_path = D / 'qc-manifest.json'
if not _qc_path.exists():
    raise SystemExit('qc-manifest.json missing: run qc.py with the ASR transcripts first')
_qc = json.loads(_qc_path.read_text())
if _qc.get('result') != 'pass':
    _bad = [k for k, v in _qc['items'].items() if v.get('verdict') == 'fail']
    raise SystemExit('audio duration gate failed: %s' % _bad)
OUT = pathlib.Path('/tmp/gk/out')
if OUT.exists():
    shutil.rmtree(OUT)
(OUT / 'learn/audio').mkdir(parents=True)
(OUT / 'gkdaily/content').mkdir(parents=True)

order = json.loads((D / 'order.json').read_text())
texts = json.loads((D / 'texts.json').read_text())
idx = json.loads((SITE / 'learn/audio/index.json').read_text())
idxm = json.loads((SITE / 'learn/audio/index_m.json').read_text())
n0, n0m = len(idx), len(idxm)
assert n0 == 6285, n0
START = 34662
shards = [order[i:i + 3] for i in range(0, len(order), 3)]
assert len(shards) == 20, len(shards)

manifest = {}
for i, chunk in enumerate(shards):
    name_o, name_m = 'gko%d' % (START + i), 'gkm%d' % (START + i)
    po, pm = [], []
    for k in chunk:
        mp3 = (D / 'mp3' / (k + '.mp3')).read_bytes()
        ogg = (D / 'ogg' / (k + '.ogg')).read_bytes()
        import base64
        po.append('"%s": "data:audio/ogg;base64,%s"' % (k, base64.b64encode(ogg).decode()))
        pm.append('"%s": "data:audio/mpeg;base64,%s"' % (k, base64.b64encode(mp3).decode()))
        manifest[k] = {'text': texts[k], 'sha256': hashlib.sha256(mp3).hexdigest(), 'asr_qc': 'pass'}
        _m = _qc['items'][k]
        manifest[k].update({x: _m.get(x) for x in ('chars', 'mp3_s', 'ogg_s', 'cps', 'sibling_ratio', 'asr', 'verdict')})
        idx[k] = name_o
        idxm[k] = name_m
    (OUT / 'learn/audio' / (name_o + '.js')).write_text(
        'window.__AUD=window.__AUD||{};Object.assign(window.__AUD,{' + ','.join(po) + '});')
    (OUT / 'learn/audio' / (name_m + '.js')).write_text(
        'window.__AUD=window.__AUD||{};Object.assign(window.__AUD,{' + ','.join(pm) + '});')

assert len(idx) == n0 + 58 and len(idxm) == n0m + 58, (len(idx), len(idxm))
(OUT / 'learn/audio/index.json').write_text(json.dumps(idx, sort_keys=True, separators=(',', ':')))
(OUT / 'learn/audio/index_m.json').write_text(json.dumps(idxm, sort_keys=True, separators=(',', ':')))

# app.js: prepend the new edition to the archive list
app = (SITE / 'gkdaily/app.js').read_text()
old_head = "['2026-12-16'"
assert app.count(old_head) == 1
app = app.replace(old_head, "['2026-12-17','2026-12-16'")
(OUT / 'gkdaily/app.js').write_text(app)

for name in ['index.html', 'sw.js']:
    s = (SITE / 'gkdaily' / name).read_text()
    assert s.count('v=191') >= 1, name
    s = s.replace('v=191', 'v=192')
    (OUT / 'gkdaily' / name).write_text(s)

content = (D / 'content.json').read_text()
(OUT / 'gkdaily/content/2026-12-17.json').write_text(content)
(OUT / 'gkdaily/content/latest.json').write_text(content)
shutil.copyfile(D / 'listen.tsv', OUT / 'gkdaily/listen-20261217.tsv')
(OUT / 'gkdaily/approved-20261217-manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + '\n')

zp = OUT / '1-gk-dec17-delta-overlay.zip'
files = sorted(p for p in OUT.rglob('*') if p.is_file() and p.name != zp.name)
with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for p in files:
        z.write(p, str(p.relative_to(OUT)))
sha = hashlib.sha256(zp.read_bytes()).hexdigest()
print('zip files', len(files), 'zip bytes', zp.stat().st_size)
print('SHA256', sha)

# media for the Cloudflare deploy
cf = pathlib.Path('/tmp/gk/cf/learn/audio/media')
new = 0
for k in order:
    for ext, src in (('mp3', D / 'mp3' / (k + '.mp3')), ('ogg', D / 'ogg' / (k + '.ogg'))):
        b = src.read_bytes()
        d = hashlib.sha256(b).hexdigest()
        t = cf / (d + '.' + ext)
        if not t.exists():
            t.write_bytes(b); new += 1
print('media added', new, 'media files now', len(list(cf.glob('*'))))
print('app.js head:', app[:0])
m = re.search(r"\[\'2026-12-17\'[^\]]{0,80}", app)
print('archive head:', m.group(0) if m else 'MISSING')
print('index head keys:', list(idx)[:2], 'shard max', max(int(v[3:]) for v in set(idx.values()) if v.startswith('gko')))
