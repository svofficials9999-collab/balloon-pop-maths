#!/usr/bin/env python3
"""Repair and gate GK daily TTS clips whose speech is shorter than their text.

Why this exists: edge-tts occasionally returns a short file for a long text.
The audio ends in silence, so nothing looks cut mid-word, and the ASR
transcript reads like a plausible prefix - which is why an ASR-only review
passed two bad clips in the 2026-12-16 edition. The file size check in tts.py
(> 2000 bytes) cannot see it either.

enforce() re-synthesises a suspect clip sentence by sentence and concatenates
the parts, which the service handles reliably, then re-measures. It exits
non-zero if a clip is still out of band, so pack.py must not publish.
"""
import argparse
import asyncio
import json
import pathlib
import re
import subprocess
import sys

import edge_tts

VOICE = {'te': 'te-IN-ShrutiNeural', 'en': 'en-IN-NeerjaNeural'}
LONG, MID = 250, 120
CHUNK = 160


def duration(path):
    r = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)],
        capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        raise SystemExit('ffprobe failed: %s %s' % (path, r.stderr[:200]))
    return float(r.stdout.strip())


def band(chars):
    if chars >= LONG:
        return 9.0, 17.0
    if chars >= MID:
        return 8.0, 16.0
    return 5.0, 16.0


def split_text(text, limit=CHUNK):
    """Sentence-sized pieces, hard-wrapped where a sentence is still too long."""
    parts = [p.strip() for p in re.split(r'(?<=[.!?])\s+', text.strip()) if p.strip()]
    out = []
    for part in parts:
        while len(part) > limit:
            cut = part.rfind(',', 0, limit)
            if cut < limit // 2:
                cut = part.rfind(' ', 0, limit)
            if cut < limit // 2:
                cut = limit
            out.append(part[:cut + 1].strip())
            part = part[cut + 1:].strip()
        if part:
            out.append(part)
    return out


async def _synth(text, lang, path):
    for attempt in range(3):
        try:
            await edge_tts.Communicate(text, VOICE[lang], rate='+0%').save(str(path))
            if path.exists() and path.stat().st_size > 500:
                return
        except Exception as exc:  # noqa: BLE001 - retry the service
            print('  synth retry %d: %s' % (attempt + 1, str(exc)[:90]))
            await asyncio.sleep(2 + attempt * 3)
    raise SystemExit('synthesis failed for %s' % path)


async def resynth(text, lang, mp3_path, ogg_path):
    chunks = split_text(text)
    tmp = mp3_path.parent / ('_chunks_' + mp3_path.stem)
    tmp.mkdir(exist_ok=True)
    files = []
    for i, chunk in enumerate(chunks):
        f = tmp / ('%02d.mp3' % i)
        await _synth(chunk, lang, f)
        files.append(f)
    listing = tmp / 'list.txt'
    listing.write_text(''.join("file '%s'\n" % f for f in files))
    joined = tmp / 'joined.mp3'
    r = subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0',
                        '-i', str(listing), '-c', 'copy', str(joined)], capture_output=True)
    if r.returncode != 0:
        raise SystemExit('concat failed: %s' % r.stderr.decode()[:300])
    joined.replace(mp3_path)
    enc = subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(mp3_path), '-c:a', 'libopus',
                          '-b:a', '48k', '-ac', '1', str(ogg_path)], capture_output=True)
    if enc.returncode != 0:
        raise SystemExit('ogg encode failed: %s' % enc.stderr.decode()[:300])
    for f in files + [listing, joined]:
        f.unlink(missing_ok=True)
    tmp.rmdir()
    return len(chunks)


def measure(d, texts, order):
    rows = {}
    for k in order:
        n = len(texts[k])
        dm = duration(d / 'mp3' / (k + '.mp3'))
        do = duration(d / 'ogg' / (k + '.ogg')) if (d / 'ogg' / (k + '.ogg')).exists() else None
        lo, hi = band(n)
        cps = round(n / dm, 1) if dm else 999.0
        bad = []
        if not (lo <= cps <= hi):
            bad.append('cps %.1f outside %.1f-%.1f' % (cps, lo, hi))
        if do is None:
            bad.append('ogg missing')
        elif abs(do - dm) > 0.6:
            bad.append('ogg %.1fs vs mp3 %.1fs' % (do, dm))
        rows[k] = {'chars': n, 'mp3_s': round(dm, 2), 'cps': cps, 'bad': bad}
    return rows


def enforce(d, keys=None, rounds=2):
    d = pathlib.Path(d)
    texts = json.loads((d / 'texts.json').read_text())
    order = json.loads((d / 'order.json').read_text())
    todo = list(keys) if keys else list(order)
    for round_no in range(1, rounds + 1):
        rows = measure(d, texts, order)
        bad = [k for k in todo if rows[k]['bad']]
        if not bad:
            print('guard: all %d checked clips in band after round %d' % (len(todo), round_no - 1))
            return 0
        print('guard round %d: %d clip(s) to repair' % (round_no, len(bad)))
        for k in bad:
            lang = 'en' if k.endswith('__en') else 'te'
            before = rows[k]['cps']
            parts = asyncio.run(resynth(texts[k], lang, d / 'mp3' / (k + '.mp3'), d / 'ogg' / (k + '.ogg')))
            after = measure(d, texts, order)[k]
            print('  %-34s %.1f -> %.1f cps (%.1fs), %d parts' % (k, before, after['cps'], after['mp3_s'], parts))
    rows = measure(d, texts, order)
    still = [k for k in todo if rows[k]['bad']]
    if still:
        for k in still:
            print('  STILL BAD %s: %s' % (k, '; '.join(rows[k]['bad'])))
        return 1
    print('guard: repaired %d clip(s), all in band' % len(todo))
    return 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True)
    ap.add_argument('--keys', default=None, help='comma-separated keys; default every clip')
    a = ap.parse_args()
    sys.exit(enforce(a.dir, a.keys.split(',') if a.keys else None))
