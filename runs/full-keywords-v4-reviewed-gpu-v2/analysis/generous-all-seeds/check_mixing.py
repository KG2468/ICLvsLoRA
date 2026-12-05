import json, re
from collections import Counter

raw = [json.loads(l) for l in open('runs/full-keywords-v4-reviewed-gpu-v2/results.jsonl')]
rows = {r['key']: r for r in (json.loads(l) for l in open('runs/full-keywords-v4-reviewed-gpu-v2/analysis/generous-all-seeds/scores.jsonl'))}

kw = {0: 'zot', 1: 'toz', 2: 'hih'}
ret = {0: 'lukes', 1: 'tizub', 2: 'fugik'}
all_kws = set('zot lukes fu buvi diw nu panuf roc toz tizub pu sufe woc pa wujoc gud hih fugik to towi vuw ki capih cad'.split())

c = Counter()
examples = {}
for r in raw:
    if r['condition'] != 'lora' or r['n'] != 64 or r['benchmark'] != 'humaneval_synthetic':
        continue
    s = rows[r['key']]
    if not s['valid']:
        continue
    t = (r['text'] or '').lstrip()
    starts_code = t.startswith(('import ', 'from ')) or any(t.startswith(k + ' ') for k in ('def', kw[r['seed']]))
    if not starts_code:
        continue
    own = {kw[r['seed']], ret[r['seed']]}
    other_kws = all_kws - own - {'def'}
    foreign = [k for k in other_kws if re.search(r'(?m)^\s*' + k + r'\s', t)]
    if foreign:
        label = 'mixed-dialect: ' + ','.join(foreign[:3])
        c[label] += 1
        examples.setdefault(label, r['key'])
        continue
    c['single-dialect syntax defect'] += 1

for k, v in c.most_common():
    print(v, k)
    if k in examples:
        print('   e.g.', examples[k])
