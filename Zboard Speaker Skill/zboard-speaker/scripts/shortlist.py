"""Shows the shortlisted drivers side by side, each in its best box on the Zboard, so that the user can pick one.

    python shortlist.py drivers.json --litres 5 --supply usb15 --channels 2 --out shortlist

Writes shortlist.html (cards in Z_UI's look, one file, nothing loaded from elsewhere), shortlist.md (the same as a table)
and shortlist.json (the numbers, and a short text for each driver to use as the preview in a question). What each driver's entry
needs beside its data is in references/drivers.md: kind, price, pros, cons, and `pick` on the one that you recommend.
"""
import argparse
import base64
import html
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from acoustics import SUPPLIES, Driver, Box, Team, check, design, options    # noqa: E402

FONTS = Path(__file__).resolve().parent.parent / 'assets' / 'fonts'
esc = html.escape
DASH = ('', '7 5', '2 5', '12 4 2 4', '1 7', '16 5')            # how the curves are told apart, without colours


def money(amount, p):
    zero = p.get('currency') in ('JPY', 'KRW', 'VND', 'CLP', 'ISK', 'HUF', 'IDR', 'TWD') or amount >= 1000 and amount == int(amount)
    s = f'{amount:,.0f}' if zero else f'{amount:,.2f}'
    sign = p.get('symbol') or p.get('currency', '') + ' '
    return s + ' ' + sign.strip() if p.get('symbol_after') else sign + s


def candidate(x, every, a):
    """One driver, or a woofer with its tweeter, worked out in the best box that is allowed."""
    team = Team(x.get('count', a.count), x.get('series', a.series), a.channels, a.chambers)
    radiator, tweeter = every.get(x.get('radiator')), every.get(x.get('tweeter'))
    kinds = ('sealed', 'ported', 'passive') if a.box == 'auto' else (a.box,)
    d = Driver.read(x)
    found = options(d, a.litres, kinds, a.supply, team, radiator, a.width, a.rail, a.amps, a.longest)
    if not found:
        raise ValueError(f"{x['id']}: no box of {a.litres} litres or less suits it")
    best = min(found, key=lambda r: r['f3'] * r['box']['net'] ** .12)
    if tweeter:
        best = design(d, Box(**best['box']), a.supply, team, a.width, a.rail, a.amps, Driver.read(tweeter))
    items = [(x, team.all)] + [(q, a.channels) for q in (tweeter, radiator) if q]
    prices = [(q.get('price'), n) for q, n in items]
    cost = sum(p['amount'] * n for p, n in prices) if all(p and p.get('amount') is not None for p, _ in prices) else None
    return dict(x=x, r=best, others=[r for r in found if r['box']['kind'] != best['box']['kind']], tweeter=tweeter, radiator=radiator,
                cost=cost, pieces=team.all, doubts=check(d))


def box_words(r):
    b = r['box']
    port = ''
    if b['kind'] == 'ported' and b.get('port_area'):
        port = f", port Ø{20 * math.sqrt(b['port_area'] / math.pi):.0f} × {b['port_length'] * 10:.0f} mm"
    return f"{b['net']:.1f} litres, {dict(sealed='sealed', ported='ported', passive='passive radiator')[b['kind']]}", port


def drawing(dims, mm):
    """The driver from the front and from the side, all cards at one scale."""
    if not dims:
        return '<p class="muted gap">No dimensions in the data</p>'
    k = 118 / mm
    R, C = dims['frame'] / 2 * k, dims['cutout'] / 2 * k
    cy, cx = 74, 40 + 118 / 2 - 34
    n = dims.get('screws', 4)
    circle = dims.get('screw_circle', (dims['frame'] + dims['cutout']) / 2) / 2 * k
    turn, name = math.pi / 4, f'Ø {dims["frame"]:g} mm'
    if dims.get('square'):
        corner = (math.sqrt(2) * dims['frame'] - dims['diagonal']) / (2 * math.sqrt(2) - 2) * k if dims.get('diagonal') else .22 * R
        front, name = f'<rect x="{cx - R:.1f}" y="{cy - R:.1f}" width="{2 * R:.1f}" height="{2 * R:.1f}" rx="{corner:.1f}"/>', f'{dims["frame"]:g} mm square'
    elif dims.get('ears'):                  # arcs around the frame and the ears, joined by straight lines
        e = (dims['ears'] - dims['screw_circle']) / 2 * k
        lean, path = math.acos(min(1, (R - e) / circle)), ''
        for i in range(n):
            a = turn + 2 * math.pi * i / n
            x, y = cx + circle * math.cos(a), cy + circle * math.sin(a)
            for s, r, mx, my in ((-1, R, cx, cy), (1, e, x, y)):
                near, far = a - lean, a + lean
                path += (f"{'A' + f'{R:.1f} {R:.1f} 0 0 1 ' if path else 'M'}{mx + r * math.cos(near):.1f} {my + r * math.sin(near):.1f}" if s < 0 else
                         f'L{mx + r * math.cos(near):.1f} {my + r * math.sin(near):.1f}A{r:.1f} {r:.1f} 0 0 1 {mx + r * math.cos(far):.1f} {my + r * math.sin(far):.1f}'
                         f'L{cx + R * math.cos(far):.1f} {cy + R * math.sin(far):.1f}')
        first = turn - lean
        front = f'<path d="{path}A{R:.1f} {R:.1f} 0 0 1 {cx + R * math.cos(first):.1f} {cy + R * math.sin(first):.1f}z"/>'
    else:
        front = f'<circle cx="{cx}" cy="{cy}" r="{R:.1f}"/>'
    screws = ''.join(f'<circle class="solid" cx="{cx + circle * math.cos(turn + 2 * math.pi * i / n):.1f}" cy="{cy + circle * math.sin(turn + 2 * math.pi * i / n):.1f}" r="1.7"/>' for i in range(n))
    sx = 218
    f, depth, mr, mh = dims.get('flange', 4) * k, dims['depth'] * k, dims.get('magnet_d', dims['cutout'] * .6) / 2 * k, dims.get('magnet_h', dims['depth'] * .35) * k
    side = (f'<path d="M{sx} {cy - R:.1f}h{f:.1f}v{2 * R:.1f}h{-f:.1f}z"/><path d="M{sx + f:.1f} {cy - C * .97:.1f}L{sx + depth - mh:.1f} {cy - mr * .8:.1f}M{sx + f:.1f} {cy + C * .97:.1f}L{sx + depth - mh:.1f} {cy + mr * .8:.1f}"/>'
            f'<rect x="{sx + depth - mh:.1f}" y="{cy - mr:.1f}" width="{mh:.1f}" height="{2 * mr:.1f}" rx="2"/>')
    return (f'<svg viewBox="0 0 320 156" role="img" aria-label="Front and side, to scale">'
            f'{front}<circle cx="{cx}" cy="{cy}" r="{C * .94:.1f}"/><circle cx="{cx}" cy="{cy}" r="{C * .8:.1f}"/><circle class="thin" cx="{cx}" cy="{cy}" r="{C * .3:.1f}"/>{screws}{side}'
            f'<text x="{cx}" y="153" text-anchor="middle">{name}</text><text x="{sx + depth / 2:.0f}" y="153" text-anchor="middle">{dims["depth"]:g} mm deep</text></svg>')


def ticks(low, high):
    span = math.log(20000 / 20)
    a, b = (round(math.log(v / 20) / span * 44) for v in (low, high))
    return '<div class="ticks">' + ''.join(f'<i{" class=on" if a <= i <= b else ""}></i>' for i in range(45)) + '</div>'


def chart(found, w, h, name):
    left = 0
    top = 5 * math.ceil((max(max(q['r']['curves']['most']) for q in found) + 2) / 5)
    low = top - 40
    px = lambda f: left + (w - left) * math.log(f / 30) / math.log(1000 / 30)              # noqa: E731
    py = lambda v: h * (top - min(max(v, low), top)) / (top - low)                         # noqa: E731
    out = [f'<line x1="0" x2="{w}" y1="{py(v):.0f}" y2="{py(v):.0f}"/><text x="4" y="{py(v) - 5 if v < top else 14:.0f}">{v}{" dB" if v == top else ""}</text>' for v in range(low + 10, top + 1, 10)]
    out += [f'<line x1="{px(f):.0f}" x2="{px(f):.0f}" y1="0" y2="{h}"/><text x="{px(f):.0f}" y="{h + 20}" text-anchor="{"end" if f == 1000 else "middle"}">{f if f < 1000 else "1 kHz"}</text>' for f in ((50, 100, 200, 500, 1000) if w > 600 else (50, 100, 300, 1000))]
    drawn = []
    for i, q in enumerate(found):
        c = q['r']['curves']
        f = np.geomspace(30, 1000, 90)
        v = np.interp(f, c['f'], c['most'])
        f, v = f[v > low], v[v > low]
        out.append(f'<path class="curve" stroke-dasharray="{DASH[i % len(DASH)]}" d="M' + 'L'.join(f'{px(a):.1f} {py(b):.1f}' for a, b in zip(f, v)) + '"/>')
        drawn.append(np.array([(px(a), py(b)) for a, b in zip(f, v)]))
    spots = []
    for i, line in enumerate(drawn):        # each letter sits on its own curve, where the others are far away
        inside = line[(line[:, 0] > 16) & (line[:, 0] < w - 16) & (line[:, 1] > 16) & (line[:, 1] < h - 16)]
        free = np.full(len(inside), 40.)
        for other in (p for j, p in enumerate(drawn) if j != i):
            free = np.minimum(free, np.hypot(*(inside[:, None] - other[None]).transpose(2, 0, 1)).min(1))
        for spot in spots:
            free = np.minimum(free, np.hypot(*(inside - spot).T) - 14)
        spots.append(tuple(inside[(free - np.arange(len(inside)) * .05).argmax()]))
    out += [f'<circle class="badge" cx="{x:.0f}" cy="{y:.0f}" r="12"/><text class="letter" x="{x:.0f}" y="{y + 5:.0f}" text-anchor="middle">{chr(65 + i)}</text>' for i, (x, y) in enumerate(spots)]
    return f'<svg class="plot {name}" viewBox="0 0 {w} {h + 28}" role="img" aria-label="The loudest that each one plays cleanly, over frequency">{"".join(out)}</svg>'


CSS = '''
:root{--background:#fff;--page:#FBFAFB;--shell:#F4F3F4;--ink:#0F0D0F;--muted:#5C575D;--dim:#7A757C;--idle:#8E8A90;--active:#161416;--w:600;--s:700;color-scheme:light dark}
@media(prefers-color-scheme:dark){:root{--background:#000;--page:#050304;--shell:#0B0A0B;--ink:#F5F3F5;--muted:#AAA5AA;--dim:#8C878E;--idle:#858187;--active:#EEE;--w:500;--s:600}}
*{box-sizing:border-box;margin:0}body{background:var(--page);color:var(--ink);font:var(--w) 16px/1.35 Oxanium,sans-serif;padding:16px}
main{max-width:1180px;margin:auto;display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(296px,1fr))}
.card{background:var(--shell);border:1px solid color-mix(in srgb,var(--ink) 13%,transparent);border-radius:41px;corner-shape:superellipse(1.4);padding:16px;display:flex;flex-direction:column}
.wide{grid-column:1/-1}.in{padding:0 18px}.head{display:flex;justify-content:space-between;align-items:center;height:50px;padding:0 18px;gap:12px}
.kicker{font:var(--w) 10px Orbitron,sans-serif;letter-spacing:.8px;text-transform:uppercase;color:var(--muted)}.status{font-size:11px;letter-spacing:.8px;text-transform:uppercase;color:var(--muted);text-align:right;white-space:nowrap}
main.four{max-width:1400px;grid-template-columns:repeat(2,minmax(0,1fr))}@media(min-width:1240px){main.four{grid-template-columns:repeat(4,minmax(0,1fr))}}@media(max-width:640px){main.four{grid-template-columns:minmax(0,1fr)}}
.whole{white-space:nowrap}h2{font:var(--s) 21px/1.2 Orbitron,sans-serif;margin-top:12px}.sub{font-size:15px;opacity:.8;margin-top:4px}.muted{color:var(--muted)}.gap{height:148px;display:grid;place-items:center}
svg{width:100%;height:auto;display:block}svg *{fill:none;stroke:var(--ink);stroke-width:1.5}svg text{fill:var(--dim);stroke:none;font:var(--w) 12px Oxanium,sans-serif}svg .thin{stroke-width:1}svg .solid{fill:var(--ink)}
.plot line{stroke:color-mix(in srgb,var(--ink) 12%,transparent);stroke-width:1}.plot .curve{stroke-width:2.5;stroke-linecap:round;stroke-linejoin:round}.plot text{font-size:14px}.plot .badge{fill:var(--ink);stroke:var(--shell);stroke-width:3}.plot .letter{fill:var(--page);font:var(--s) 13px Orbitron,sans-serif}
.narrow{display:none}@media(max-width:640px){.large{display:none}.narrow{display:block}}
.ticks{display:flex;justify-content:space-between;align-items:center;height:10px;margin-top:18px}.ticks i{width:2px;height:8px;border-radius:1px;background:var(--idle);opacity:.6}.ticks .on{height:10px;background:var(--active);opacity:1}
.ends{display:flex;justify-content:space-between;font-size:12px;opacity:.7;margin:6px 0 8px}
.row{display:flex;justify-content:space-between;align-items:center;min-height:50px;padding:6px 18px;border-radius:25px;gap:14px;margin-bottom:2px}.row b{font:var(--w) 12px Orbitron,sans-serif}.row span{font-size:15px;text-align:right}.row small{display:block;font-size:12px;color:var(--muted)}
.pick{background:var(--ink);color:var(--page)}.pick span{font-size:14px;text-align:left}.notes{padding:10px 18px 14px;display:grid;gap:7px;font-size:15px;flex:1;align-content:start}.notes p{display:grid;grid-template-columns:18px 1fr}
.foot{display:flex;gap:8px}.foot a,.foot button{flex:1;height:50px;border-radius:25px;display:grid;place-items:center;font:var(--w) 13px Orbitron,sans-serif;color:var(--ink);text-decoration:none;background:color-mix(in srgb,var(--ink) 7%,transparent);border:1px solid color-mix(in srgb,var(--ink) 13%,transparent)}
.foot button{background:var(--ink);color:var(--page);cursor:pointer}.foot button[hidden]{display:none}:focus-visible{outline:2px solid var(--ink);outline-offset:3px}
.said{position:fixed;left:50%;bottom:16px;transform:translateX(-50%);width:max-content;max-width:calc(100% - 32px);padding:14px 22px;border-radius:25px;background:var(--ink);color:var(--page);font-size:15px;text-align:center}
'''

# In a Claude widget a pick goes into the message box. Anywhere else it is copied, or shown to be typed.
PICK = '''document.querySelectorAll('button[data-say]').forEach(b=>{b.hidden=false;b.onclick=async()=>{
const say=JSON.parse(b.dataset.say),note=document.querySelector('.said');if(window.sendPrompt)return sendPrompt(say);let copied=false;
try{await navigator.clipboard.writeText(say);copied=true}catch{const t=document.createElement('textarea');t.value=say;document.body.append(t);t.select();try{copied=document.execCommand('copy')}catch{}t.remove()}
note.textContent=copied?`Copied: \u201c${say}\u201d. Paste it into the chat.`:`Write this into the chat: \u201c${say}\u201d`;note.hidden=false;document.body.style.paddingBottom='92px'}})'''


def page(found, a):
    fonts = ''.join(f"@font-face{{font-family:{n};font-weight:100 900;src:url(data:font/ttf;base64,{base64.b64encode((FONTS / f'{n}-VF.ttf').read_bytes()).decode()})}}" for n in ('Orbitron', 'Oxanium'))
    widest = max([q['x'].get('dims', {}).get('frame', 0) for q in found] + [60])
    cards = []
    for i, q in enumerate(found):
        x, r, p = q['x'], q['r'], q['x'].get('price') or {}
        words, port = box_words(r)
        sealed = next((o for o in q['others'] if o['box']['kind'] == 'sealed'), None)
        facts = [f"{x['z']:g} Ω", f"{x['pe']:g} W" if x.get('pe') else '', f"±{x['xmax']:g} mm of travel" if x.get('xmax') else '']
        rows = [('Deepest bass', f"{r['f3']:.0f} Hz", ''), ('Loudest at 1 m', f"{r['loudest_db']:.0f} dB", f"{r['loudest_at']['60']:.0f} dB at 60 Hz"),
                ('Box', words, port.strip(', ')), (f"{q['pieces']} of them" if q['pieces'] > 1 else 'Price', money(q['cost'], p) if q['cost'] is not None else 'No price', esc(p.get('shop', '')))]
        if q['tweeter']:
            rows.insert(3, ('Tweeter', esc(q['tweeter']['name']), f"from {r['crossover']['pick'] / 1000:.1f} kHz"))
        if sealed:
            rows.insert(3, ('Or sealed', f"{sealed['f3']:.0f} Hz", f"{sealed['box']['net']:.1f} litres"))
        stock = {True: 'In stock', False: 'Not in stock'}.get(p.get('in_stock'), 'Stock not checked')
        links = ''.join(f'<a href="{esc(u)}" target="_blank" rel="noopener">{t}</a>' for t, u in (('Shop', p.get('url')), ('Datasheet', x.get('source'))) if str(u).startswith('http'))
        say = esc(json.dumps(f"I pick {chr(65 + i)}, the {x['name']}"))
        cards.append(f'''<section class="card"><div class="head"><span class="kicker">{chr(65 + i)} · {esc(x.get('kind', x.get('role', '')))}</span><span class="status">{stock}</span></div>
<div class="in">{drawing(x.get('dims'), widest)}<h2>{' '.join(f'<span class="whole">{esc(word)}</span>' for word in x['name'].split())}</h2><p class="sub">{' · '.join(f for f in facts if f)}</p>{ticks(r['f3'], x.get('f_high', 20000))}<div class="ends"><span>{r['f3']:.0f} Hz</span><span>{x.get('f_high', 20000) / 1000:g} kHz</span></div></div>
{''.join(f'<div class="row"><b>{esc(n)}</b><span>{v}{f"<small>{s}</small>" if s else ""}</span></div>' for n, v, s in rows)}
{f'<div class="row pick"><span>{esc(x["pick"])}</span></div>' if x.get('pick') else ''}
<div class="notes">{''.join(f'<p><span>+</span><span>{esc(t)}</span></p>' for t in x.get('pros', []))}{''.join(f'<p class="muted"><span>−</span><span>{esc(t)}</span></p>' for t in x.get('cons', []))}</div>
<div class="foot">{links}<button hidden data-say="{say}">Pick</button></div></section>''')
    supply = dict(usb15='15 V USB-C', usb20='20 V USB-C').get(a.supply, f"Battery, {a.supply[0]} cells" if a.supply[0].isdigit() else a.supply)
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Pick your driver</title><style>{fonts}{CSS}</style><main{' class="four"' if len(found) == 4 else ''}>
<section class="card wide"><div class="head"><span class="kicker">The most each one plays cleanly</span><span class="status">{supply} · {'stereo' if a.channels == 2 else 'mono'} · up to {a.litres:g} litres</span></div><div class="in">{chart(found, 1000, 300, 'large')}{chart(found, 340, 240, 'narrow')}</div></section>
{''.join(cards)}</main><p class="said" role="status" hidden></p><script>{PICK}</script></html>'''


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('drivers', type=Path)
    p.add_argument('--only', nargs='*', help='ids, in the order to show them. Without it: every driver but tweeters and radiators')
    p.add_argument('--litres', type=float, default=5, help='the most air there may be, for all drivers together')
    p.add_argument('--box', choices=('auto', 'sealed', 'ported', 'passive'), default='auto')
    p.add_argument('--supply', choices=SUPPLIES, default='usb15')
    p.add_argument('--rail', type=float)
    p.add_argument('--amps', type=float)
    p.add_argument('--channels', type=int, default=2, choices=(1, 2), help='amplifier outputs that play bass: 2 for stereo, 1 for mono and 2-way')
    p.add_argument('--chambers', type=int, default=1, choices=(1, 2), help='2 if each side of a stereo speaker has air of its own')
    p.add_argument('--count', type=int, default=1, help='drivers on each output')
    p.add_argument('--series', type=int, default=1)
    p.add_argument('--width', type=float, default=150, help="mm, about how wide the front will be")
    p.add_argument('--longest', type=float, help='cm, the longest port that fits')
    p.add_argument('--out', type=Path, default=Path('shortlist'), help='without the extension')
    a = p.parse_args()
    rows = json.load(open(a.drivers, encoding='utf-8'))['drivers']
    every = {x['id']: x for x in rows}
    lost = [i for i in a.only or () if i not in every]
    if lost:
        sys.exit(f"Not in {a.drivers}: {', '.join(lost)}")
    found = []
    for x in [every[i] for i in a.only] if a.only else [x for x in rows if x.get('role') not in ('tweeter', 'passive')]:
        try:
            found.append(candidate(x, every, a))
        except ValueError as e:
            print('left out:', e, file=sys.stderr)
    if not found:
        sys.exit('Nothing to show')
    a.out.with_suffix('.html').write_text(page(found, a), encoding='utf-8')
    table = ['| | Driver | Deepest bass | Loudest at 1 m | Box | Price | For | Against |', '|---|---|---|---|---|---|---|---|']
    data = []
    for i, q in enumerate(found):
        x, r, price = q['x'], q['r'], q['x'].get('price') or {}
        cost = money(q['cost'], price) if q['cost'] is not None else 'no price'
        for_, against = '; '.join(x.get('pros', [])), '; '.join(x.get('cons', []))
        name = f"[{x['name']}]({price['url']})" if price.get('url') else x['name']
        table.append(f"| {chr(65 + i)} | {name} | {r['f3']:.0f} Hz | {r['loudest_db']:.0f} dB | {box_words(r)[0]} | {cost} for {q['pieces']} | {for_} | {against} |")
        lines = [f"{x['name']} · {x.get('kind', '')}".rstrip(' ·'), '', f"Deepest bass    {r['f3']:.0f} Hz", f"Loudest at 1 m  {r['loudest_db']:.0f} dB",
                 f"Box             {box_words(r)[0]}", f"{str(q['pieces']) + ' of them' if q['pieces'] > 1 else 'Price':15} {cost}, {price.get('shop', '')}", '']
        lines += ['+ ' + t for t in x.get('pros', [])] + ['- ' + t for t in x.get('cons', [])]
        data.append(dict(letter=chr(65 + i), id=x['id'], name=x['name'], cost=q['cost'], preview='\n'.join(lines), doubts=q['doubts'], result={k: v for k, v in r.items() if k != 'curves'}))
        for n in q['doubts']:
            print(f"{x['id']}: {n}", file=sys.stderr)
        if price.get('in_stock') is not True or not price.get('checked'):
            print(f"{x['id']}: say whether it is in stock, and when that was looked up", file=sys.stderr)
    a.out.with_suffix('.md').write_text('\n'.join(table) + '\n', encoding='utf-8')
    json.dump(data, open(a.out.with_suffix('.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    print('\n'.join(table))
    print(f"\n{a.out.with_suffix('.html')} has the cards")


if __name__ == '__main__':
    main()
