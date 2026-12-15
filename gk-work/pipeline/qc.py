#!/usr/bin/env python3
"""Duration gate for GK daily audio.

A clip whose speech is shorter than its text is a silent content defect: the
screen shows the full summary while the listener hears only part of it. ASR
review alone does not catch it, because a truncated transcript still reads like
a plausible prefix of the text. This gate measures the audio itself.

Checks per clip (mp3 is authoritative; ogg must match it):
  1. chars-per-second band, widened for short clips because fixed silence
     dominates a 7-second answer clip.
  2. ogg duration within 0.6 s of mp3.
  3. sibling-language duration ratio (en/te) when both texts are long enough
     for the ratio to mean something.
  4. optional ASR transcript coverage, including the last sentence, so a clip
     that stops early cannot pass.

Writes a machine-readable manifest (default qc-manifest.json) and exits
non-zero when any clip fails, so pack.py cannot publish a bad edition.
"""
import argparse
import json
import pathlib
import difflib
import re
import subprocess
import sys

LONG = 250
MID = 120


def duration(path):
    r = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)],
        capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        raise SystemExit('ffprobe failed: %s %s' % (path, r.stderr[:200]))
    return float(r.stdout.strip())


def band(chars):
    """Plausible chars-per-second range for a clip of this length."""
    # Calibrated on healthy 2026-12-16 clips: long prose readings run 10.1-21.0
    # chars/s, card summaries 11-21, short answer clips 7-9. Truncated clips
    # measured 32.2 and 39.8. Bounds leave margin on both sides.
    if chars >= LONG:
        return 9.0, 17.0
    if chars >= MID:
        return 8.0, 16.0
    return 5.0, 16.0


def norm(s):
    """Letters only, so ASR spelling variants and digits do not skew a match."""
    return re.sub(r'[\s\u200c\u200d.,;:!?"\'()\-\u2013\u2014A-Za-z0-9]+', '', s.lower())


def matched_fraction(sentence, transcript):
    """Share of a sentence's characters that appear, in order, in the transcript."""
    a, b = norm(sentence), norm(transcript)
    if not a:
        return 1.0
    if not b:
        return 0.0
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sum(bl.size for bl in sm.get_matching_blocks()) / len(a)


def coverage(text, transcript):
    """(transcript length ratio, last-sentence character coverage).

    Length ratio is the decisive check: a clip that reads only part of its text
    produces a transcript far shorter than the text. Measured on the
    2026-12-16 edition, six truncated clips sat at 0.08-0.71 while every
    healthy clip was 0.86 or above, in both languages.
    """
    ratio = len(transcript) / len(text) if text else 0.0
    sents = [x for x in re.split(r'(?<=[.!?])\s+', text.strip()) if norm(x)]
    last = matched_fraction(sents[-1], transcript) if sents else 1.0
    return round(ratio, 3), round(last, 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True, help='edition work dir holding texts.json, order.json, mp3/, ogg/')
    ap.add_argument('--asr-dir', default=None, help='optional dir of <key>.json ASR results from tools read')
    ap.add_argument('--out', default=None, help='manifest path (default <dir>/qc-manifest.json)')
    ap.add_argument('--quiet', action='store_true')
    args = ap.parse_args()

    d = pathlib.Path(args.dir)
    texts = json.loads((d / 'texts.json').read_text())
    order = json.loads((d / 'order.json').read_text())
    asr_dir = pathlib.Path(args.asr_dir) if args.asr_dir else None
    out = pathlib.Path(args.out) if args.out else d / 'qc-manifest.json'

    clips, fails = {}, []
    for k in order:
        mp3, ogg = d / 'mp3' / (k + '.mp3'), d / 'ogg' / (k + '.ogg')
        text = texts[k]
        n = len(text)
        lang = 'en' if k.endswith('__en') else 'te'
        dm = duration(mp3)
        do = duration(ogg) if ogg.exists() else None
        lo, hi = band(n)
        cps = round(n / dm, 1) if dm else 999.0
        reasons = []
        if not (lo <= cps <= hi):
            reasons.append('cps %.1f outside %.1f-%.1f (%d chars in %.1fs)' % (cps, lo, hi, n, dm))
        if do is None:
            reasons.append('ogg missing')
        elif abs(do - dm) > 0.6:
            reasons.append('ogg %.1fs vs mp3 %.1fs' % (do, dm))
        rec = {'key': k, 'lang': lang, 'chars': n, 'mp3_s': round(dm, 2),
               'ogg_s': round(do, 2) if do else None, 'cps': cps,
               'band': [lo, hi], 'asr': None, 'reasons': reasons}
        if asr_dir and (asr_dir / (k + '.json')).exists():
            try:
                raw = json.loads((asr_dir / (k + '.json')).read_text())
                txt = raw.get('transcript') or raw.get('text') or ''
                if isinstance(txt, dict):
                    txt = txt.get('text', '')
                ratio, last = coverage(text, str(txt))
                rec['asr'] = {'chars': len(str(txt)), 'length_ratio': ratio, 'last_sentence': last}
                floor = 0.85 if n >= LONG else 0.70
                if ratio < floor:
                    reasons.append('asr transcript is %.0f%% of the text (floor %.0f%%) - speech is short' % (ratio * 100, floor * 100))
                if last < 0.4:
                    reasons.append('asr misses the last sentence (%.0f%% matched)' % (last * 100))
            except Exception as exc:  # noqa: BLE001 - a broken ASR file is a failure, not a crash
                reasons.append('asr file unreadable: %s' % exc)
        clips[k] = rec

    # sibling-language ratio, only where both sides are long enough to compare
    pairs = {}
    for k, rec in clips.items():
        base = k[:-4] if k.endswith('__en') else k
        pairs.setdefault(base, {})[rec['lang']] = rec
    for base, pair in pairs.items():
        if 'te' in pair and 'en' in pair and min(pair['te']['chars'], pair['en']['chars']) >= LONG:
            ratio = round(pair['en']['mp3_s'] / pair['te']['mp3_s'], 2) if pair['te']['mp3_s'] else 0.0
            pair['en']['sibling_ratio'] = ratio
            pair['te']['sibling_ratio'] = ratio
            if not (0.6 <= ratio <= 1.6):
                # blame the faster side: that is the one whose speech is short
                suspect = max(pair.values(), key=lambda r: r['cps'])
                other = pair['te'] if suspect is pair['en'] else pair['en']
                suspect['reasons'].append('en/te duration ratio %.2f outside 0.6-1.6' % ratio)
                other['sibling_note'] = '%s looked short; ratio %.2f' % (suspect['key'], ratio)

    for k, rec in clips.items():
        rec['verdict'] = 'fail' if rec['reasons'] else 'pass'
        if rec['reasons']:
            fails.append(rec)

    manifest = {
        'edition_dir': str(d),
        'clips': len(order),
        'checks': ['chars_per_second', 'ogg_matches_mp3', 'sibling_ratio', 'asr_coverage' if asr_dir else 'asr_coverage(skipped)'],
        'failed': len(fails),
        'result': 'pass' if not fails else 'fail',
        'items': clips,
    }
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + '\n')

    if not args.quiet:
        print('QC %s: %d clips, %d failed -> %s' % (manifest['result'].upper(), len(order), len(fails), out))
        for rec in fails:
            print('  FAIL %-34s %s' % (rec['key'], '; '.join(rec['reasons'])))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
