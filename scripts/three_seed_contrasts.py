"""Task bootstrap with the three paired seeds held together."""
import random


def contrasts(rows):
    values = []
    for n in [16, 64, 256]:
        def records(model, lang):
            return {(int(r['seed']), int(r['task_id'].split('/')[1])): r for r in rows
                    if r['model']==model and int(r['n'])==n and r['benchmark']=='humaneval_'+lang}
        def passed(model,lang):
            return {k for k,r in records(model,lang).items() if r['passed']=='1'}
        methods = ['icl','lora']
        joint = [len(passed(m,'synthetic') & passed(m,'python')) for m in methods]
        for lang in ['synthetic','python']:
            a,b = [passed(m,lang) for m in methods]
            valid = [sum(int(x['valid']) for x in records(m,lang).values()) for m in methods]
            # One draw selects a whole task (both methods and all three seeds).
            diffs = [sum(((s,t) in a)-((s,t) in b) for s in range(3)) for t in range(164)]
            rng = random.Random(182)
            samples = sorted(sum(rng.choices(diffs,k=164)) for _ in range(10000))
            values.append([lang,n,*valid,len(a),len(b),
                        *[round(100*x/492,2) for x in [sum(diffs),samples[249],samples[9749]]],
                        *[sum(t>=32 for s,t in x) for x in [a,b]],*joint])

    return values
