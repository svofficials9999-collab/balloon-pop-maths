#!/usr/bin/env python3
"""Wire the audio duration gate into one night's build scripts.

Usage: python3 wire_patch.py /tmp/gk/dNN [--pipeline-dir /tmp/gk]

Edits that night's tts.py and pack.py in place, idempotently:
  tts.py   - after synthesis and ogg encoding, call tts_guard.enforce() and
             stop the run if a clip is still out of band.
  pack.py  - refuse to build the overlay unless qc-manifest.json says pass, and
             copy each clip's measurements into approved-<date>-manifest.json.

Every edit is asserted, so a template change fails loudly instead of silently
shipping an unguarded night.
"""
import argparse
import pathlib
import sys

GUARD_CALL = '''
# --- audio duration gate (see gk-work/pipeline/README.md) ---
import sys as _sys
_sys.path.insert(0, %(pipeline)r)
import tts_guard as _guard
if _guard.enforce(str(D)) != 0:
    raise SystemExit('audio duration gate failed: a clip still reads short')
'''

PACK_HEAD = '''
# --- audio duration gate: refuse to publish a short clip ---
import pathlib as _pl
_qc_path = D / 'qc-manifest.json'
if not _qc_path.exists():
    raise SystemExit('qc-manifest.json missing: run qc.py with the ASR transcripts first')
_qc = json.loads(_qc_path.read_text())
if _qc.get('result') != 'pass':
    _bad = [k for k, v in _qc['items'].items() if v.get('verdict') == 'fail']
    raise SystemExit('audio duration gate failed: %%s' %% _bad)
'''

PACK_MERGE = '''        manifest[k] = {'text': texts[k], 'sha256': hashlib.sha256(mp3).hexdigest(), 'asr_qc': 'pass'}'''

PACK_MERGE_NEW = '''        manifest[k] = {'text': texts[k], 'sha256': hashlib.sha256(mp3).hexdigest(), 'asr_qc': 'pass'}
        _m = _qc['items'][k]
        manifest[k].update({x: _m.get(x) for x in ('chars', 'mp3_s', 'ogg_s', 'cps', 'sibling_ratio', 'asr', 'verdict')})'''


def patch_tts(path, pipeline_dir):
    s = path.read_text()
    if 'audio duration gate' in s:
        print('tts.py already wired')
        return
    anchor = "print('ogg fails', len(fails))"
    if anchor not in s:
        raise SystemExit('tts.py template changed: anchor for the guard call not found')
    s = s.replace(anchor, anchor + '\n' + GUARD_CALL % {'pipeline': pipeline_dir}, 1)
    path.write_text(s)
    print('tts.py wired: guard runs after ogg encoding')


def patch_pack(path):
    s = path.read_text()
    if 'audio duration gate' in s:
        print('pack.py already wired')
        return
    # insert the gate right after D / SITE constants are known
    anchor = "D = pathlib.Path("
    line_end = s.index('\n', s.index(anchor))
    head, tail = s[:line_end + 1], s[line_end + 1:]
    if PACK_MERGE not in tail:
        raise SystemExit('pack.py template changed: manifest line not found')
    tail = tail.replace(PACK_MERGE, PACK_MERGE_NEW, 1)
    path.write_text(head + PACK_HEAD + tail)
    print('pack.py wired: gate blocks the overlay and the manifest carries the measurements')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('day_dir')
    ap.add_argument('--pipeline-dir', default='/tmp/gk')
    a = ap.parse_args()
    d = pathlib.Path(a.day_dir)
    tts, pack = d / 'tts.py', d / 'pack.py'
    for p in (tts, pack):
        if not p.exists():
            raise SystemExit('missing %s' % p)
    patch_tts(tts, a.pipeline_dir)
    patch_pack(pack)
    # syntax check both files without running them
    import py_compile
    for p in (tts, pack):
        py_compile.compile(str(p), doraise=True)
    print('wired and syntax-checked %s' % d)
    return 0


if __name__ == '__main__':
    sys.exit(main())
