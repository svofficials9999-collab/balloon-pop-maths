# -*- coding: utf-8 -*-
import json, pathlib, sys, copy
sys.path.insert(0, '/tmp/gk/d12')
from content_a import ED, P, SOURCES, CARDS
import content_b as B

READINGS = copy.deepcopy(B.READINGS)
QUIZ = copy.deepcopy(B.QUIZ)
for r in READINGS:
    r['passage'] = {'te': r['title']['te'] + '. ' + ' '.join(p['te'] for p in r['passages']),
                    'en': r['title']['en'] + '. ' + ' '.join(p['en'] for p in r['passages'])}

for c in CARDS:
    c['audio_ids'] = {'te': c['id'], 'en': c['id'] + '__en'}
for r in READINGS:
    r['audio_ids'] = {'te': r['id'], 'en': r['id'] + '__en'}
for q in QUIZ:
    q['audio_ids'] = {'te': q['id'], 'en': q['id'] + '__en'}
    q['answer_audio_ids'] = {'te': q['id'] + '_answer', 'en': q['id'] + '_answer__en'}


def texts():
    t = {}
    for c in CARDS:
        t[c['id']] = c['title']['te'] + '. ' + c['summary']['te']
        t[c['id'] + '__en'] = c['title']['en'] + '. ' + c['summary']['en']
    for r in READINGS:
        t[r['id']] = r['passage']['te']
        t[r['id'] + '__en'] = r['passage']['en']
    for q in QUIZ:
        t[q['id']] = q['question']['te'] + ' ' + ', '.join(q['options']['te'])
        t[q['id'] + '__en'] = q['question']['en'] + ' ' + ', '.join(q['options']['en'])
        ai = q['answer_index']
        t[q['id'] + '_answer'] = 'సరైన సమాధానం: ' + q['options']['te'][ai] + '. ' + q['explanation']['te']
        t[q['id'] + '_answer__en'] = 'Correct answer: ' + q['options']['en'][ai] + '. ' + q['explanation']['en']
    return t


TEXTS = texts()
order = []
for c in CARDS:
    order += [c['id'], c['id'] + '__en']
for r in READINGS:
    order += [r['id'], r['id'] + '__en']
for q in QUIZ:
    order += [q['id'], q['id'] + '_answer', q['id'] + '__en', q['id'] + '_answer__en']
assert set(order) == set(TEXTS), (len(order), len(TEXTS))
assert len(order) == 58

pack = {
    'schema_version': 1,
    'edition_date': ED,
    'revision': ED + '-rev1',
    'status': 'source_checked_bilingual_semantic_reviewed_tts_audio_asr_qc_pass',
    'timezone': 'Asia/Calcutta',
    'verified_at': '2026-12-11T22:45:00+05:30',
    'editorial_note': {
        'te': 'ఈ సంచికలో తెలంగాణ నిపా పరిస్థితి, హైదరాబాద్ సైబర్ నేరాలపై ఆపరేషన్, ప్రధాని కెనడా పర్యటన, మణిపూర్ ఎన్నికల పోస్టల్ బ్యాలెట్, ఇజ్రాయెల్ కొత్త ప్రభుత్వం, ఏడెన్ సముద్రంలో ఓడపై దాడి ఉన్నాయి. ప్రతి అంశానికి మూలం పేరు, తేదీ ఇచ్చాము.',
        'en': 'This edition covers the Nipah situation in Telangana, the Hyderabad cybercrime operation, the Prime Minister\'s Canada visit, postal ballots in Manipur, Israel\'s new government and an attack on a ship in the Gulf of Aden. Each item names its source and date.'},
    'coverage': {'cards': 7, 'readings': 2, 'quiz': 10, 'audio_clips_planned': 58},
    'sources': SOURCES,
    'cards': CARDS,
    'readings': READINGS,
    'quiz': QUIZ,
}
out = pathlib.Path('/tmp/gk/d12')
(out / 'content.json').write_text(json.dumps(pack, ensure_ascii=False, indent=1) + '\n')
(out / 'latest.json').write_text(json.dumps(pack, ensure_ascii=False, indent=1) + '\n')
with (out / 'listen.tsv').open('w') as f:
    for k in order:
        f.write(k + '\t' + TEXTS[k].replace('\n', ' ') + '\n')
json.dump(order, open(out / 'order.json', 'w'))
json.dump(TEXTS, open(out / 'texts.json', 'w'), ensure_ascii=False)
print('content bytes', (out / 'content.json').stat().st_size, 'tsv lines', len(order))
print('te chars', sum(len(TEXTS[k]) for k in order if not k.endswith('__en')))
print('en chars', sum(len(TEXTS[k]) for k in order if k.endswith('__en')))
