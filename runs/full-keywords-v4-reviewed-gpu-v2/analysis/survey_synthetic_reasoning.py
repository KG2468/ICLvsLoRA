"""Survey seed-0 synthetic HumanEval reasoning styles across base, ICL, LoRA."""
import json, re
from pathlib import Path

root = Path('runs/full-keywords-v4-reviewed-gpu-v2/splits')
files = {
    'Base': 'base-n0-humaneval_synthetic.jsonl',
    'ICL 16': 'icl-n16-humaneval_synthetic.jsonl',
    'ICL 64': 'icl-n64-humaneval_synthetic.jsonl',
    'ICL 256': 'icl-n256-humaneval_synthetic.jsonl',
    'LoRA 16': 'lora-n16-humaneval_synthetic.jsonl',
    'LoRA 64': 'lora-n64-humaneval_synthetic.jsonl',
    'LoRA 256': 'lora-n256-humaneval_synthetic.jsonl',
}
# mapped keywords vary per seed; grab the map from the system prompt
for g, f in files.items():
    rows = [json.loads(l) for l in (root / f).open() if json.loads(l)['seed'] == 0]
    # classify each trace: does reasoning quote python keywords, mapped words, both?
    stats = {'n': len(rows), 'py_kw': 0, 'mapped': 0, 'both': 0, 'thinking': 0}
    example = None
    for r in rows:
        t = r['text']
        has_py = bool(re.search(r'\b(def|return|if|else|for|while)\b', t))
        # mapped words: pull from system prompt map
        m = re.search(r"'def' -> (\w+).*?'return' -> (\w+)", r['messages'][0]['content'])
        mapped_words = m.groups() if m else ()
        has_mapped = any(re.search(rf'\b{w}\b', t) for w in mapped_words)
        r['_py'], r['_mapped'] = has_py, has_mapped
        stats['py_kw'] += has_py
        stats['mapped'] += has_mapped
        stats['both'] += has_py and has_mapped
        stats['thinking'] += bool(r['thinking'])
    print(g, stats)
    # show one interesting example: reasoning that mixes both
    for r in rows:
        if r['_py'] and r['_mapped'] and len(r['text']) > 2000:
            print('  example task:', r['task_id'], 'len', len(r['text']))
            break
