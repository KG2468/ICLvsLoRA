"""Generate the all-seeds report from scores.jsonl in this directory.

Main tables use pooled counts across the three seeds with Wilson 95% intervals.
Per-seed tables list each seed's count separately. Paired comparisons use
McNemar's test on pooled discordant pairs.
"""
import json
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from stats import wilson, wilson_str, mcnemar, fmt_p

root=Path(__file__).resolve().parent
rows=[json.loads(l) for l in (root/'scores.jsonl').open()]
groups=['Base','ICL 16','ICL 64','ICL 256','LoRA 16','LoRA 64','LoRA 256']
benchmarks=['humaneval_synthetic','humaneval_python','aime2024','aime2025','gpqa']
labels=['Synthetic HumanEval','Python HumanEval','AIME 2024','AIME 2025','GPQA']
SEEDS=(0,1,2)
def group(r):
    return 'Base' if r['condition']=='base' else ('ICL' if r['condition']=='icl' else 'LoRA')+' '+str(r['n'])
def sub(g,b=None,seed=None):
    return [r for r in rows if group(r)==g and (b is None or r['benchmark']==b) and (seed is None or r['seed']==seed)]
def ids(g,b,field,seed=None):
    return {(r['seed'],r['benchmark'],r['task_id']) for r in sub(g,b,seed) if r[field]}
expected={(r['benchmark'],r['task_id']) for r in sub('Base',None,0)}
assert len(rows)==12306 and len({r['key'] for r in rows})==12306
assert all(len(sub(g,None,s))==586 for g in groups for s in SEEDS)
assert all({(r['benchmark'],r['task_id']) for r in sub(g,None,s)}==expected for g in groups for s in SEEDS)
assert all((not r['strict_valid'] or r['valid']) and (not r['strict_passed'] or r['passed']) and (not r['passed'] or r['valid']) for r in rows)
def tab(cols,body):
    return '\n'.join(['| '+' | '.join(cols)+' |','|'+'---|'*len(cols),*['| '+' | '.join(map(str,line))+' |' for line in body]])

# ---- pooled count tables with Wilson CIs -------------------------------------
def cell(g,b,field):
    rs=sub(g,b);v=sum(r[field] for r in rs);n=len(rs)
    return f'{v}/{n} · {100*v/n:.1f}% {wilson_str(v,n)}'
def counttable(field):
    return tab(['Condition',*labels,'Pooled'],
               [[g,*[cell(g,b,field) for b in benchmarks+[None]]] for g in groups])

# ---- per-seed count tables ----------------------------------------------------
def seedtable(field):
    cols=['Condition','Seed',*labels,'Pooled']
    body=[]
    for g in groups:
        for s in SEEDS:
            row=[g,s]
            for b in benchmarks+[None]:
                rs=sub(g,b,s);v=sum(r[field] for r in rs);n=len(rs)
                row.append(f'{v}/{n} · {100*v/n:.1f}%')
            body.append(row)
    return tab(cols,body)

# ---- paired comparisons with McNemar ------------------------------------------
pairs=[('Base',g) for g in groups[1:]]+[(f'ICL {n}',f'LoRA {n}') for n in (16,64,256)]+[(f'{m} {a}',f'{m} {b}') for m in ('ICL','LoRA') for a,b in ((16,64),(64,256),(16,256))]
def pair_cell(a,g,b):
    gains=len(ids(g,b,'passed')-ids(a,b,'passed'));losses=len(ids(a,b,'passed')-ids(g,b,'passed'))
    p,method=mcnemar(gains,losses)
    star='' if p>=.05 else ('*' if p>=.01 else ('**' if p>=.001 else '***'))
    return f'{gains} / {losses} (p={fmt_p(p)}{star}, {method})'
def pairtable():
    return tab(['Comparison',*labels],[[f'{a} → {g}',*[pair_cell(a,g,b) for b in benchmarks]] for a,g in pairs])

recovered=[r for r in rows if r['valid'] and not r['strict_valid']]
recovery_rows=[]
for k in sorted({r['method'] for r in recovered}):
    v=[r for r in recovered if r['method']==k]
    per_seed=Counter(r['seed'] for r in v)
    recovery_rows.append([k,len(v),sum(r['passed'] for r in v),
                          ', '.join(f's{ s}:{per_seed[s]}' for s in SEEDS if per_seed[s])])

retry_rows=[]
for g in groups:
    counts=[]
    for predicate in (lambda r:not r['has_retry'],lambda r:r['source']=='retry',lambda r:r['has_retry'] and r['source']=='initial'):
        counts.append(sum(r['passed'] for r in recovered if group(r)==g and predicate(r)))
    retry_rows.append([g,*counts])

# ---- figures -------------------------------------------------------------------
def make_figure(bench_subset,labels_subset,fname,width):
    fig,axs=plt.subplots(1,len(bench_subset),figsize=(width,4.6),sharey=True)
    for ax,b,label in zip(axs,bench_subset,labels_subset):
        vals=[]
        for i,g in enumerate(groups):
            rs=sub(g,b);n=len(rs)
            a=sum(r['strict_passed'] for r in rs)*100/n
            z=sum(r['passed'] for r in rs);zp=z*100/n
            lo,hi=wilson(z,n)
            vals+=[a,zp]
            ax.plot([a,zp],[i,i],color='#777')
            ax.scatter(a,i,marker='|',color='black',s=65,zorder=3)
            ax.scatter(zp,i,color='#207297',s=24,zorder=3)
            ax.plot([lo,hi],[i,i],color='#207297',lw=1.6,alpha=.8,zorder=2)
        lo_,hi_=min(vals),max(vals);pad=max(2,(hi_-lo_)*.08)
        ax.set_xlim(max(0,lo_-pad),min(100,hi_+pad));ax.grid(axis='x',alpha=.2)
        ax.set_title(label,fontsize=10)
    axs[0].set_yticks(range(7),groups);axs[0].invert_yaxis()
    fig.supxlabel('Correct (%)    |  official     |  generous with 95% Wilson CI')
    fig.tight_layout();fig.savefig(root/fname,dpi=160);plt.close(fig)
make_figure(benchmarks,labels,'accuracy.png',14)
make_figure(benchmarks[:2]+benchmarks[4:],labels[:2]+labels[4:],'accuracy-no-aime.png',9)

def trend_figure(bench_subset,labels_subset,fname,width):
    fig,axs=plt.subplots(1,len(bench_subset),figsize=(width,4.6),sharey=False)
    for ax,b,label in zip(axs,bench_subset,labels_subset):
        rs=sub('Base',b);nb=len(rs)
        base=sum(r['passed'] for r in rs)*100/nb
        ax.axhline(base,color='#555',ls='--',lw=1.5,zorder=1,label='Base' if b==bench_subset[0] else None)
        for cond,marker,color in (('ICL','o','#207297'),('LoRA','s','#c1502a')):
            ns=[16,64,256]
            ys=[];los=[];his=[]
            for n in ns:
                rr=sub(f'{cond} {n}',b);m=len(rr);v=sum(r['passed'] for r in rr)
                ys.append(v*100/m);lo,hi=wilson(v,m);los.append(lo);his.append(hi)
            ax.plot(ns,ys,marker=marker,color=color,ms=6,label=cond if b==bench_subset[0] else None)
            ax.fill_between(ns,los,his,color=color,alpha=.15,lw=0)
        ax.set_xscale('log',base=2);ax.set_xticks([16,64,256],[16,64,256]);ax.minorticks_off()
        vals=[base]+[sum(r['passed'] for r in sub(f'{c} {n}',b))*100/len(sub(f'{c} {n}',b)) for c in ('ICL','LoRA') for n in (16,64,256)]
        lo_,hi_=min(vals),max(vals);pad=max(2,(hi_-lo_)*.08)
        ax.set_ylim(max(0,lo_-pad),min(100,hi_+pad))
        ax.set_title(label,fontsize=10);ax.grid(axis='y',alpha=.2)
    axs[0].set_ylabel('Correct (%)');fig.supxlabel('Training or in-context examples (N)')
    fig.legend(loc='upper center',ncol=3,frameon=False,bbox_to_anchor=(.5,1.02))
    fig.tight_layout(rect=(0,0,1,.94));fig.savefig(root/fname,dpi=160);plt.close(fig)
trend_figure(benchmarks,labels,'accuracy-trends.png',14)
trend_figure(benchmarks[:2]+benchmarks[4:],labels[:2]+labels[4:],'accuracy-trends-no-aime.png',9)

# ---- findings -------------------------------------------------------------------
def pooled(g,b=None):
    rs=sub(g,b);return sum(r['passed'] for r in rs),len(rs)
synth={g:pooled(g,'humaneval_synthetic') for g in groups}
pyth={g:pooled(g,'humaneval_python') for g in groups}
gpqa={g:pooled(g,'gpqa') for g in groups}
p_icl256_synth=synth['ICL 256'];p_lora256_synth=synth['LoRA 256']
b_synth=len(ids('LoRA 256','humaneval_synthetic','passed')-ids('ICL 256','humaneval_synthetic','passed'))
c_synth=len(ids('ICL 256','humaneval_synthetic','passed')-ids('LoRA 256','humaneval_synthetic','passed'))
p_synth,_=mcnemar(b_synth,c_synth)
b_py=len(ids('ICL 256','humaneval_python','passed')-ids('LoRA 256','humaneval_python','passed'))
c_py=len(ids('LoRA 256','humaneval_python','passed')-ids('ICL 256','humaneval_python','passed'))
p_py,_=mcnemar(b_py,c_py)
findings=f"""## Findings

**LoRA leads ICL on synthetic HumanEval at every size under permissive scoring, but the gap is only significant at N=64.** Pooled over three seeds, LoRA solves {synth['LoRA 16'][0]}, {synth['LoRA 64'][0]} and {synth['LoRA 256'][0]} synthetic tasks at N=16/64/256 versus {synth['ICL 16'][0]}, {synth['ICL 64'][0]} and {synth['ICL 256'][0]} for ICL. The N=64 comparison is significant (McNemar p={fmt_p(mcnemar(len(ids('LoRA 64','humaneval_synthetic','passed')-ids('ICL 64','humaneval_synthetic','passed')),len(ids('ICL 64','humaneval_synthetic','passed')-ids('LoRA 64','humaneval_synthetic','passed')))[0])}); at N=16 and N=256 the discordant counts are too small for a clear separation. Base solves {synth['Base'][0]}.

**Ordinary Python retention remains decisively stronger for ICL.** Pooled Python HumanEval: base {pyth['Base'][0]}, ICL {pyth['ICL 16'][0]}/{pyth['ICL 64'][0]}/{pyth['ICL 256'][0]} at N=16/64/256, LoRA {pyth['LoRA 16'][0]}/{pyth['LoRA 64'][0]}/{pyth['LoRA 256'][0]}. Every ICL-vs-LoRA comparison at matched N is significant (all p<0.001, exact McNemar); the ICL 256 vs LoRA 256 discordant split is {b_py} / {c_py} (p={fmt_p(mcnemar(b_py,c_py)[0])}).

**GPQA format compliance recovers much of the apparent LoRA loss.** Pooled GPQA: base {gpqa['Base'][0]}, ICL {gpqa['ICL 16'][0]}/{gpqa['ICL 64'][0]}/{gpqa['ICL 256'][0]}, LoRA {gpqa['LoRA 16'][0]}/{gpqa['LoRA 64'][0]}/{gpqa['LoRA 256'][0]}. LoRA N=256 closes to within a few solves of ICL N=256, but base remains ahead on every benchmark.

**Across all 21 condition-seed groups**, {len(recovered)} formerly invalid submissions became readable and {sum(r['passed'] for r in recovered)} became correct. Of {sum(1 for r in recovered if r['benchmark'].startswith('humaneval'))} recovered code submissions, {sum(r['passed'] for r in recovered if r['benchmark'].startswith('humaneval'))} passed. The pooled ranking still favors base ({pooled('Base',None)[0]} solves), followed by the ICL configurations ({pooled('ICL 16',None)[0]}–{pooled('ICL 256',None)[0]}) and the LoRA configurations ({pooled('LoRA 64',None)[0]}–{pooled('LoRA 16',None)[0]})."""

doc=['# All seeds with a more permissive answer parser',
     'All seven conditions cover the same 586 benchmark prompts in each of three seeds (12,306 evaluations). This is a sensitivity analysis on saved generations, including saved retries. Raw outputs and official scores are preserved. Main tables pool the three seeds and report Wilson 95% score intervals; per-seed tables follow. Paired comparisons use McNemar\'s test on pooled discordant task pairs (exact binomial when fewer than 25 discordant pairs, otherwise chi-squared with continuity correction). Significance stars: * p<0.05, ** p<0.01, *** p<0.001.',
     findings,
     '## Correct answers (pooled, 3 seeds)',counttable('passed'),
     '## Valid outputs (pooled, 3 seeds)',counttable('valid'),
     'For HumanEval, validity means a parsable top-level definition with the requested name; correctness requires passing the original tests. On synthetic HumanEval the program still has to decode under the seeded dialect. For GPQA and AIME, validity means a recoverable single choice or integer; correctness is exact match. The pooled rates count both HumanEval variants and weight benchmarks by their numbers of prompts.',
     '## Correct answers by seed',seedtable('passed'),
     '## Valid outputs by seed',seedtable('valid'),
     '![Official and generous accuracy for each benchmark](accuracy.png)',
     '![Official and generous accuracy for the non-AIME benchmarks](accuracy-no-aime.png)',
     '![Generous accuracy trends across training or in-context example counts](accuracy-trends.png)',
     '![Generous accuracy trends for the non-AIME benchmarks](accuracy-trends-no-aime.png)',
     '## Paired task comparisons (McNemar)',
     'Each cell is gains / losses going from the first condition to the second under the generous parser, pooled over the three seeds on identical seed, benchmark and task IDs, with the McNemar p-value and the test used.',
     pairtable(),
     '## What the parser recovered',
     tab(['Extraction rule','Additional valid','Additional correct','Per seed'],recovery_rows),
     '## Retry and draft sensitivity',
     'When a retry was present, it received priority. The rightmost column isolates gains from revisiting the initial draft after the retry supplied no identifiable submission. All columns count additional correct answers, pooled over the three seeds.',
     tab(['Condition','Single attempt','From retry','From earlier draft'],retry_rows),
     '## Scoring rules and limits',
'''- This is an additive rescoring. Originally valid responses keep their score, including valid but incorrect answers. Extraction rules only operate on previously invalid responses. The same rules apply to base, ICL and LoRA.
- The parser can use text with missing thinking boundaries, ignores common boundary tokens and searches final segments first. Extra reasoning can surround a submission. If a retry has no identifiable submission, it can use the initial draft. A recognized but malformed code candidate blocks fallback; a failed test never triggers a second candidate.
- GPQA accepts explicit choice phrases, boxed choices, a final standalone letter, a leading choice with commentary, or exactly one matching option text. Guards on the leading-choice rule exclude competing option labels and reconsideration language. AIME also accepts a leading standalone integer. A bare intermediate equation cannot supply an answer. Earlier text segments and superseded drafts can supply a short answer only with a final marked answer line.
- For code, the parser favors the last identified submission with the requested signature, tolerates prose or Markdown around it, and can restore an omitted definition keyword on a signature matching the required name. It does not fix an algorithm, synthesize imports, close arbitrary brackets, or convert plain Python into synthetic code. Extraction uses neither the answer key nor the unit tests to choose a candidate.
- Recovered code is executed locally using the project's isolated HumanEval scorer and 10-second timeout. Original executions retain their original platform. Base ran locally, ICL on the server, and LoRA N=16 combines Colab and local rows. Server and local FP16 model files have different checksums. Wilson intervals treat tasks as independent within a benchmark; they do not model seed-level correlation. McNemar tests pool discordant pairs across seeds, pairing on seed, benchmark and task ID, which assumes no seed-by-task interaction.''',
     '## Reproduction',
     'From the repository root, run the project Python on [rescore_all.py](rescore_all.py) and then [report_all.py](report_all.py). [scores.jsonl](scores.jsonl) records the strict and generous outcomes per original key, the extraction rule and attempt, and the recovered code or answer where applicable. [Official analysis](../seed-0.md). [Seed-0-only generous analysis](../generous-seed-0/analysis.md).']

(root/'analysis.md').write_text('\n\n'.join(doc)+'\n')
print(counttable('passed'))
print()
print(counttable('valid'))
