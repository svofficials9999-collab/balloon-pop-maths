# GK daily audio duration gate

Why this exists: on the 2026-12-16 edition, six of the 58 clips had speech far
shorter than their text. The screen showed the full card while the listener
heard only part of it. The audio ended in silence, so nothing sounded cut off,
the files were well over the old 2 000-byte check, and the ASR review passed
them because a truncated transcript still reads like a plausible opening of the
text. Nothing in the pipeline measured the audio against the text.

## What the gate measures

`qc.py` reads an edition work dir (`texts.json`, `order.json`, `mp3/`, `ogg/`)
and fails hard. Per clip:

| check | rule |
| --- | --- |
| chars per second | 9.0-17.0 for texts >= 250 chars, 8.0-16.0 for 120-249, 5.0-16.0 below 120 |
| ogg vs mp3 | both codecs must exist and agree within 0.6 s |
| sibling language ratio | en/te mp3 duration 0.6-1.6, checked only when both texts are >= 250 chars |
| ASR transcript length | transcript must be >= 85% of the text (>= 70% below 250 chars) |
| ASR last sentence | at least 40% of the final sentence's characters must be present |

Thresholds are calibrated on the 2026-12-16 edition. Healthy long clips ran
10.1-14.4 chars/s in both languages; the six truncated clips were 19.8, 20.4,
21.0, 32.2 and 39.8 chars/s, and their transcripts were 8-71% of the text while
every healthy clip was 86% or more. The bands leave margin on both sides.

`tts_guard.py` repairs what the gate flags. It re-synthesises the clip sentence
by sentence (<= 160 characters per request), concatenates the parts with
ffmpeg, re-encodes the ogg, and re-measures. Two rounds, then it exits non-zero
so the edition cannot be packed. On 2026-12-16 all six repaired clips landed at
12.6-13.8 chars/s and their transcripts came back at 100%+ of the text.

## Wiring into a night

After `tts.py` finishes synthesis and ogg encoding:

```python
import tts_guard
if tts_guard.enforce('/tmp/gk/dNN') != 0:
    raise SystemExit('audio duration gate failed')
```

Then, after the agent transcribes the clips with `tools read` (one
`<key>.json` per clip holding `{"transcript": "..."}`):

```bash
python3 qc.py --dir /tmp/gk/dNN --asr-dir /tmp/gk/dNN/asr   # exits 1 on any failure
```

`pack.py` must refuse to build the overlay unless `qc-manifest.json` says
`"result": "pass"`, and must copy each clip's metrics into
`approved-<date>-manifest.json` so QA reads numbers instead of a status string:

```python
qc = json.loads((D / 'qc-manifest.json').read_text())
assert qc['result'] == 'pass', [k for k, v in qc['items'].items() if v['verdict'] == 'fail']
manifest[k].update({m: qc['items'][k][m] for m in ('chars', 'mp3_s', 'ogg_s', 'cps', 'sibling_ratio', 'asr', 'verdict')})
```

## Manifest shape

`qc-manifest.json`: `edition_dir`, `clips`, `checks`, `failed`, `result`, and
`items[key] = {key, lang, chars, mp3_s, ogg_s, cps, band, sibling_ratio, asr:
{chars, length_ratio, last_sentence}, reasons, verdict}`.
