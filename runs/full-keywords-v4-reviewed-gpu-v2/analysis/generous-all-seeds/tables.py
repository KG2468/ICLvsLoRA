"""Generate LaTeX tables for the all-seeds generous analysis.

Writes generous-all-seeds-tables.tex (pooled main tables with Wilson CIs and a
per-seed appendix table) and generous-parser-recovery.tex (pooled recovery by
extraction rule). Requires no LaTeX packages beyond standard.
"""
import json
from collections import Counter
from pathlib import Path

from stats import wilson, mcnemar, fmt_p

root=Path(__file__).resolve().parent
rows=[json.loads(l) for l in (root/'scores.jsonl').open()]
groups=['Base','ICL 16','ICL 64','ICL 256','LoRA 16','LoRA 64','LoRA 256']
benchmarks=['humaneval_synthetic','humaneval_python','aime2024','aime2025','gpqa']
heads=[r'\shortstack{Synthetic\\[3pt]HumanEval}',r'\shortstack{Python\\[3pt]HumanEval}','AIME 2024','AIME 2025','GPQA','Pooled']
SEEDS=(0,1,2)
def group(r):
    return 'Base' if r['condition']=='base' else ('ICL' if r['condition']=='icl' else 'LoRA')+' '+str(r['n'])
def sub(g,b=None,seed=None):
    return [r for r in rows if group(r)==g and (b is None or r['benchmark']==b) and (seed is None or r['seed']==seed)]
def ids(g,b,field,seed=None):
    return {(r['seed'],r['benchmark'],r['task_id']) for r in sub(g,b,seed) if r[field]}

def pooled_cell(g,b,field):
    rs=sub(g,b);v=sum(r[field] for r in rs);n=len(rs)
    lo,hi=wilson(v,n)
    return rf'\shortstack{{{v}/{n}\\[3pt]{100*v/n:.1f}\%\\[3pt][{lo:.1f}--{hi:.1f}]}}'

def pooled_table(field,label,caption):
    lines=[rf'\begin{{table}}[htbp]',r'\centering',r'\footnotesize',
           r'\setlength{\tabcolsep}{6pt}',r'\renewcommand{\arraystretch}{1.5}',
           rf'\caption{{{caption}}}',rf'\label{{{label}}}',
           r'\begin{tabular}{@{}lcccccc@{}}',r'\hline',
           'Condition & '+' & '.join(heads)+r' \\',r'\hline']
    for g in groups:
        cells=[pooled_cell(g,b,field) for b in benchmarks+[None]]
        lines.append(g+' & '+' & '.join(cells)+r' \\[8pt]')
    lines+= [r'\hline',r'\end{tabular}',r'\end{table}','']
    return '\n'.join(lines)

def seed_table(field,label,caption):
    lines=[rf'\begin{{table}}[htbp]',r'\centering',r'\scriptsize',
           r'\setlength{\tabcolsep}{4pt}',r'\renewcommand{\arraystretch}{1.35}',
           rf'\caption{{{caption}}}',rf'\label{{{label}}}',
           r'\begin{tabular}{@{}llcccccc@{}}',r'\hline',
           'Condition & Seed & '+' & '.join(heads)+r' \\',r'\hline']
    for g in groups:
        for s in SEEDS:
            cells=[]
            for b in benchmarks+[None]:
                rs=sub(g,b,s);v=sum(r[field] for r in rs);n=len(rs)
                cells.append(rf'\shortstack{{{v}/{n}\\[2pt]{100*v/n:.1f}\%}}')
            lines.append(f'{g} & {s} & '+' & '.join(cells)+r' \\[5pt]')
        lines.append(r'\hline')
    lines+=[r'\end{tabular}',r'\end{table}','']
    return '\n'.join(lines)

# paired comparisons table with McNemar
pairs=[('Base',g) for g in groups[1:]]+[(f'ICL {n}',f'LoRA {n}') for n in (16,64,256)]+[(f'{m} {a}',f'{m} {b}') for m in ('ICL','LoRA') for a,b in ((16,64),(64,256),(16,256))]
def pair_cell(a,g,b):
    gains=len(ids(g,b,'passed')-ids(a,b,'passed'));losses=len(ids(a,b,'passed')-ids(g,b,'passed'))
    p,method=mcnemar(gains,losses)
    star='' if p>=.05 else (r'$^{*}$' if p>=.01 else (r'$^{**}$' if p>=.001 else r'$^{***}$'))
    return rf'\shortstack{{{gains} / {losses}\\[2pt]p={fmt_p(p)}{star}}}'
def pair_table(label,caption):
    lines=[rf'\begin{{table}}[htbp]',r'\centering',r'\footnotesize',
           r'\setlength{\tabcolsep}{5pt}',r'\renewcommand{\arraystretch}{1.5}',
           rf'\caption{{{caption}}}',rf'\label{{{label}}}',
           r'\begin{tabular}{@{}lccccc@{}}',r'\hline',
           'Comparison & '+' & '.join(heads[:5])+r' \\',r'\hline']
    for a,g in pairs:
        cells=[pair_cell(a,g,b) for b in benchmarks]
        lines.append(f'{a} $\\to$ {g} & '+' & '.join(cells)+r' \\[8pt]')
    lines+=[r'\hline',r'\end{tabular}',r'\end{table}','']
    return '\n'.join(lines)

recovered=[r for r in rows if r['valid'] and not r['strict_valid']]
descriptions={
 'extract code': r'The last fenced or plain code block containing the required signature, even when prose, Markdown, or reasoning surrounds it.',
 'insert definition keyword': r'A function body whose header omitted the definition keyword (e.g.\ a bare \texttt{name(args):} line) but otherwise matched the required entry point; the keyword is restored before parsing.',
 'leading option': r'A GPQA response that opens with a single choice letter, optionally parenthesized, when no competing option label or reconsideration language follows.',
 'marked answer': r'Answer statements in looser forms than the strict \texttt{ANSWER:} pattern, such as ``the answer is (B)\'\' or ``correct choice: C\'\', including when they appear before the final line.',
 'leading integer': r'An AIME response whose first line is a standalone integer, when the text shows no reconsideration.',
 'final standalone': r'A response whose entire final line is a bare answer token, without any marker.',
 'exact option text': r'A GPQA response whose final line exactly matches one option\'s text.',
}
order=['extract code','insert definition keyword','leading option','marked answer','leading integer','final standalone','exact option text']
def recovery_table(label,caption):
    lines=[rf'\begin{{table}}[htbp]',r'\centering',r'\footnotesize',
           r'\setlength{\tabcolsep}{6pt}',r'\renewcommand{\arraystretch}{1.3}',
           rf'\caption{{{caption}}}',rf'\label{{{label}}}',
           r'\begin{tabular}{@{}p{0.24\textwidth}rrp{0.30\textwidth}p{0.16\textwidth}@{}}',r'\hline',
           r'Extraction rule & \multicolumn{1}{r}{Valid} & \multicolumn{1}{r}{Correct} & What the rule accepts & Per seed \\',r'\hline']
    total_v=total_c=0
    for k in order:
        v=[r for r in recovered if r['method']==k]
        if not v:continue
        per=Counter(r['seed'] for r in v)
        seedstr=', '.join(f's{s}:{per[s]}' for s in SEEDS if per[s])
        lines.append(rf'{descriptions.get(k,k).split(".")[0] if k not in descriptions else k.replace(" "," ").capitalize()} & {len(v)} & {sum(r["passed"] for r in v)} & {descriptions[k]} & {seedstr} \\[4pt]')
        total_v+=len(v);total_c+=sum(r['passed'] for r in v)
    lines+=[rf'\textbf{{Total}} & \textbf{{{total_v}}} & \textbf{{{total_c}}} & & \\',r'\hline',r'\end{tabular}',r'\end{table}','']
    return '\n'.join(lines)

doc=[pooled_table('passed','tab:generous-all-correct','Correct answers under permissive scoring, pooled over three seeds. Each cell reports the count over the total, the percentage, and the Wilson 95\\% score interval.'),
     pooled_table('valid','tab:generous-all-valid','Valid outputs under permissive scoring, pooled over three seeds. Each cell reports the count over the total, the percentage, and the Wilson 95\\% score interval.'),
     seed_table('passed','tab:generous-all-correct-seed','Correct answers under permissive scoring by seed. Percentages only; pooled intervals are in Table~\\ref{tab:generous-all-correct}.'),
     seed_table('valid','tab:generous-all-valid-seed','Valid outputs under permissive scoring by seed. Percentages only; pooled intervals are in Table~\\ref{tab:generous-all-valid}.'),
     pair_table('tab:generous-all-mcnemar','Paired task comparisons under the generous parser, pooled over three seeds. Pairs are matched on seed, benchmark and task ID. Each cell reports gains / losses and the McNemar p-value (exact binomial when fewer than 25 discordant pairs, otherwise chi-squared with continuity correction). Stars: $^{*}$p<0.05, $^{**}$p<0.01, $^{***}$p<0.001.'),
     recovery_table('tab:generous-parser-recovery-all','Additional submissions recovered by each permissive extraction rule, pooled over three seeds. Valid means a readable submission was identified; correct means it passed the benchmark scoring. Rules operate only on previously invalid responses.')]
(root/'generous-all-seeds-tables.tex').write_text('\n'.join(doc))
(root/'generous-parser-recovery.tex').write_text(recovery_table('tab:generous-parser-recovery-all','Additional submissions recovered by each permissive extraction rule, pooled over three seeds. Valid means a readable submission was identified; correct means it passed the benchmark scoring. Rules operate only on previously invalid responses.').replace('tab:generous-parser-recovery-all','tab:generous-parser-recovery'))
print('wrote generous-all-seeds-tables.tex and generous-parser-recovery.tex')
