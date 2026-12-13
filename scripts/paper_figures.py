"""Dependency-free SVG figures and an offline results page."""

from html import escape

BLUE, ORANGE, INK = "#12689a", "#b44b10", "#163144"
COLORS = [BLUE, ORANGE, "#18836f", "#853897"]


class Chart:
    def __init__(self, title, height):
        self.parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 {height}" '
                      f'font-family="Arial,sans-serif"><title>{escape(title)}</title>'
                      '<rect width="100%" height="100%" fill="white"/>']
        self.text(32, 35, title, size=21)

    def text(self, x, y, value, align="start", size=15, color=INK):
        self.parts.append(f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" '
                          f'fill="{color}">{escape(str(value))}</text>')

    def line(self, x, y, u, v, color="#d2dce4", width=1):
        self.parts.append(f'<path d="M{x},{y} L{u},{v}" stroke="{color}" stroke-width="{width}"/>')

    def rect(self, x, y, w, h, color):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}"/>')

    def save(self, out, number):
        (out / f"figure{number}.svg").write_text("\n".join(self.parts + ["</svg>"]), encoding="utf8")


def diagrams(out):
    c = Chart("1   Keyword substitution", 205)
    for x, title, define, ret in [(35, "Python", "def", "return"), (520, "Synthetic", "pil", "wert")]:
        c.rect(x, 61, 440, 120, "#edf4f8")
        c.text(x+20, 90, title, color=BLUE)
        c.text(x+20, 126, f"{define} square(x):", size=19)
        c.text(x+60, 155, ret + " x * x", size=19)
    c.save(out, 1)
    c = Chart("2   Adaptation and evaluation", 449)
    levels = [["Same N translated MBPP examples"],
              ["ICL: keep demonstrations in context", "LoRA: train and keep adapter active"],
              ["Fresh prompt for each HumanEval problem"],
              ["Synthetic: supply map, then decode", "Ordinary Python: omit the map"],
              ["Check the requested function and run identical unit tests"]]
    prev = []
    for i, labels in enumerate(levels):
        y = 60 + i*79
        centers = [500] if len(labels) == 1 else [260, 740]
        for x, label in zip(centers, labels):
            for u in prev:
                c.line(u, y-37, x, y, BLUE, 2)
            c.rect(x-216, y, 432, 42, "#e8f3f8" if len(labels) == 1 else "#f4f0e9")
            c.text(x, y+27, label, "middle")
        prev = centers
    c.save(out, 2)


def draw_figures(out, tables, curves, summary, train):
    diagrams(out)
    c = Chart("3   ICL minus LoRA, percentage points (95% task bootstrap intervals)", 320)
    for left, lang, ticks in [(130, "synthetic", [-1, 0, 2, 4, 6, 8]), (605, "python", [45, 50, 55, 60, 65])]:
        c.text(left+165, 76, lang.capitalize(), "middle")
        def xpos(x):
            return left + (x-ticks[0])*330/(ticks[-1]-ticks[0])
        for t in ticks:
            u = xpos(t)
            c.line(u, 95, u, 258)
            c.text(u, 288, t, "middle")
        for j, r in enumerate(row for row in tables["three_seed_contrasts"][1] if row[0] == lang):
            y = 120 + j*56
            c.text(left-15, y+5, f"N={r[1]}", "end")
            mid, lo, hi = map(xpos, r[6:9])
            c.line(lo, y, hi, y, BLUE, 2)
            for u in (lo, hi):
                c.line(u, y-6, u, y+6, BLUE, 2)
            c.rect(mid-4, y-4, 8, 8, BLUE)
    c.save(out, 3)
    c = Chart("5   Validation loss at rank 8, alpha 16, N=256 (seed 0)", 360)
    for t in (.70, .75, .80, .85, .90):
        y = 280 - (t-.7)*900
        c.text(70, y+4, t, "end")
        c.line(80, y, 950, y)
    for step in range(64, 769, 64):
        c.text(80+(step-64)*870/704, 311, step/256, "middle", 13)
    c.text(500, 343, "Epoch", "middle")
    for j, name in enumerate(["baseline", "r8-a16-lr5e-5"]):
        c.text(220+380*j, 70, ["LR 1e-4", "LR 5e-5"][j], color=COLORS[j])
        xy = [(80+(k-64)*870/704, 280-(v-.7)*900) for k,v in sorted(curves[name].items()) if k]
        for a,b in zip(xy, xy[1:]):
            c.line(*a, *b, COLORS[j], 2)
        for u,v in xy:
            c.rect(u-2, v-2, 4, 4, COLORS[j])
    c.save(out, 5)

    for num, title, panels, ticks in [
        (6, "Validation loss by epoch, N=256, seed 0", [8, 16], [.7, .9, 1.1, 1.3, 1.5]),
        (7, "Training loss by update, N=256, original LoRA", [0, 1, 2], [0, .5, 1, 1.5, 2])
    ]:
        c = Chart(f"{num}   {title}", 475 if num == 6 else 375)
        for i, panel in enumerate(panels):
            left, width = 65 + i*960/len(panels), 960/len(panels)-85
            c.text(left, 78, ("Rank " if num == 6 else "Seed ") + str(panel))
            low, high = (.65, 1.55) if num == 6 else (0, 2)

            def point(step, loss):
                return left + step*width/768, 315 - (loss-low)*210/(high-low)

            for t in ticks:
                _, y = point(0, t)
                c.text(left-10, y+5, t, "end", 13)
                c.line(left, y, left+width, y)
            for step in range(0, 769, 256):
                c.text(point(step, 0)[0], 342, step//256 if num == 6 else step, "middle")
            if num == 6:
                series = [(f"alpha {r['alpha']}, LR {r['learning_rate']}", curves[r["trial"]])
                          for r in summary if int(r["rank"]) == panel]
            else:
                series = [("", {int(r["update"]): float(r["loss"]) for r in train
                                if int(r["seed"]) == panel})]
            for j, (label, values) in enumerate(series):
                xy = [point(k, v) for k, v in sorted(values.items()) if k]
                for a, b in zip(xy, xy[1:]):
                    c.line(*a, *b, COLORS[j], 2)
                if label:
                    for u, v in xy:
                        c.rect(u-2, v-2, 4, 4, COLORS[j])
                    c.text(left, 378+j*24, label, color=COLORS[j])
        c.save(out, num)

    c = Chart("4   Synthetic passes per 164 tasks, original three-epoch experiment", 420)
    c.text(35, 68, "I = ICL     L = LoRA     Dark = strict passes     Light = additional passes from extraction")
    rows = tables["per_seed"][1]
    top = max(r[4] for r in rows) + 1
    for i, n in enumerate((16, 64, 256)):
        left = 50 + i*320
        c.text(left+132, 110, f"N = {n}", "middle")
        for t in range(0, top+1, 5):
            y = 335 - 195*t/top
            c.line(left, y, left+267, y)
            c.text(left-6, y+4, t, "end", 12)
        for _, seed, model, strict, extracted in [r for r in rows if r[0] == n]:
            lora = "LoRA" in model
            u = left + seed*90 + (52 if lora else 14)
            for count, color in [(extracted, "#efb78f"), (strict, ORANGE if lora else BLUE)]:
                h = 195*count/top
                c.rect(u, 335-h, 24, h, color)
            c.text(u+12, 355, "L" if lora else "I", "middle", 13)
            if not lora:
                c.text(u+31, 384, f"Seed {seed}", "middle", 13)
    c.save(out, 4)


def report(out, tables):
    html = ['<!doctype html><meta charset="utf-8"><title>ICL and LoRA results</title>',
            '<style>body{max-width:1040px;margin:3em auto;padding:0 1em;color:#163144;'
            'font:16px/1.5 system-ui}img,table{width:100%}td,th{padding:6px;text-align:left;'
            'border-bottom:1px solid #ccd9df}th{background:#edf4f8}a{color:#12689a}'
            'section{overflow:auto;break-inside:avoid}h2{margin-top:2em}</style>',
            '<h1>ICL and LoRA on keyword-substituted Python</h1>',
            '<p>E1 = one epoch, seed 0. E3 = three epochs. LoRA uses 1e-4 unless marked 5e-5. '
            'Tables 1 and 8–11 pool the original three seeds. Other evaluation tables use seed 0.</p>',
            '<p>Tables 4 (small sizes), 5 and 10 (two subcategories) include published inputs. '
            'See the reproduction guide for provenance. Figures 1 and 2 are schematics.</p>']
    for name, (cols, rows) in tables.items():
        html.append(f'<section><h2>{name.replace("_", " ")} · <a href="{name}.csv">CSV</a></h2>')
        html.append('<table><tr>' + ''.join(f'<th>{c}</th>' for c in cols) + '</tr>')
        for row in rows:
            html.append('<tr>' + ''.join('<td>' + escape(f'{x:.5g}' if isinstance(x, float) else str(x))
                                         + '</td>' for x in row) + '</tr>')
        html.append('</table></section>')
    for n in range(1, 8):
        html.append(f'<img src="figure{n}.svg" alt="Figure {n}">')
    (out / "index.html").write_text("\n".join(html), encoding="utf8")
