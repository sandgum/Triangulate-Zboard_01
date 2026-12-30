"""Prices a bill of materials: picks the cheapest offers in stock, shipping and pack sizes included.

    python bom.py bom.json --out bom_priced.json

Reads what the web search found and does only the arithmetic and the checking. It never fills in a price. A line without an
offer that is surely in stock needs "open": why that is. It is then marked, in the table and in the guide.
If there is a cad/assembly.json beside the list, everything that the model has must be on it, in the numbers that the model has.
The format is in references/sourcing.md.
"""
import argparse
import itertools
import json
import math
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import stamp

KINDS = {'part': 'Parts', 'hardware': 'Hardware', 'consumable': 'Consumables', 'tool': 'Tools'}
STALE_DAYS = 7          # prices and stock move faster than that, so older ones are looked up again
MOST_SHOPS = 12         # every combination of shops is tried, 2 to this power


def problems(bom, today):
    """What has to be fixed before the totals mean anything."""
    bad, warn = [], []
    region = bom.get('region', {})
    for k in ('country', 'currency'):
        if not region.get(k):
            bad.append(f'region.{k} is missing: ask the user where the parts ship to')
    seen = set()
    for line in bom.get('lines', []):
        who = line.get('id') or line.get('name') or '?'
        if who in seen:
            bad.append(f'{who}: there are two lines with this id')
        seen.add(who)
        if line.get('kind') not in KINDS:
            bad.append(f"{who}: kind has to be one of {', '.join(KINDS)}")
        if not isinstance(line.get('need'), (int, float)) or line['need'] <= 0:
            bad.append(f'{who}: need has to be a number above 0')
        if line.get('have'):
            continue
        offers = line.get('offers', [])
        usable = 0
        for o in offers:
            where = f"{who} at {o.get('shop', '?')}"
            if o.get('shop') not in bom.get('shops', {}):
                bad.append(f'{where}: this shop is not under shops')
            for k in ('url', 'price', 'checked'):
                if o.get(k) in (None, ''):
                    bad.append(f'{where}: {k} is missing')
            if o.get('price') is not None and not isinstance(o['price'], (int, float)):
                bad.append(f'{where}: price has to be a plain number')
            cur = o.get('currency', region.get('currency'))
            if cur != region.get('currency') and cur not in bom.get('rates', {}):
                bad.append(f'{where}: no exchange rate for {cur} under rates')
            try:
                age = (today - date.fromisoformat(o.get('checked', ''))).days
                if age > STALE_DAYS:
                    warn.append(f'{where}: looked up {age} days ago, so check it again')
            except ValueError:
                if o.get('checked'):
                    bad.append(f'{where}: checked has to be a date like 2026-01-31')
            if o.get('in_stock') is None and not line.get('open'):
                warn.append(f'{where}: nobody checked whether it is in stock, so it is left out')
            usable += o.get('in_stock') is True
        if not usable and line.get('open'):
            warn.append(f"{who}: {'no price' if not candidates(line) else 'stock not confirmed'}. {line['open']}")
        elif not usable:
            bad.append(f'{who}: no offer in stock. Look for another one. If there is none that you can confirm, say why in "open"')
        elif len({o['shop'] for o in offers if o.get('in_stock')}) < 2 and line['kind'] == 'part':
            warn.append(f'{who}: only one shop was compared')
    return bad, warn


def against_model(bom, folder):
    """What the enclosure has and the list lacks: a missing screw is found out with the speaker half built."""
    if not (folder / 'cad' / 'assembly.json').exists():
        return [], ['there is no cad/assembly.json beside the list, so nobody compared it with the model']
    model = json.load(open(folder / 'cad' / 'assembly.json', encoding='utf-8'))
    lines, bad, warn, there = {x.get('id'): x for x in bom.get('lines', [])}, [], [], {}
    for p in model['parts']:
        if p.get('bom'):
            there.setdefault(p['bom'], {}).setdefault(p['group'], []).append(p)
    for i, groups in there.items():
        # A driver is several solids with one name. Anything else is one solid for each piece.
        n = sum(1 if all(p.get('label') == g for p in ps) else sum(p.get('count', 1) for p in ps) for g, ps in groups.items())
        x = lines.get(i)
        if not x:
            bad.append(f"{i}: the model has it ({', '.join(groups)}), and the list doesn't. If it's at hand, \"have\": true")
        elif x.get('unit', 'pcs') == 'pcs' and isinstance(x.get('need'), (int, float)) and x['need'] < n:
            bad.append(f"{i}: the model has {n} of them, and the list only {x['need']:g}")
    if model.get('board') and not any('zboard' in f"{x.get('id')} {x.get('name')}".lower() for x in lines.values()):
        warn.append('the list has no line for the Zboard_01 itself')
    prints = folder / 'cad' / 'prints.json'
    if prints.exists():
        grams = json.load(open(prints, encoding='utf-8'))['total'].get('grams') or 0
        listed = sum(x['need'] for x in lines.values() if x.get('unit') == 'g' and isinstance(x.get('need'), (int, float)))
        if listed < grams:
            bad.append(f'the prints weigh {grams:.0f} g, and the list has {listed:g} g of filament')
    return bad, warn


def candidates(line):
    """The offers to choose from: those in stock. Only where there are none, those whose stock nobody could see."""
    offers = line.get('offers', [])
    return [o for o in offers if o.get('in_stock') is True] or [o for o in offers if o.get('in_stock') is None and line.get('open')]


def price(o, bom):
    cur = o.get('currency', bom['region']['currency'])
    return o['price'] * (1 if cur == bom['region']['currency'] else bom['rates'][cur]['rate'])


def cost(line, o, bom):
    packs = math.ceil(line['need'] / o.get('pack', 1) - 1e-9)
    return packs, packs * price(o, bom)


def shipping(shop, goods):
    if shop.get('free_over') is not None and goods >= shop['free_over']:
        return 0
    return shop.get('shipping', 0)


def cheapest(bom):
    """The set of shops with the lowest total, goods and shipping together."""
    offers = {x['id']: candidates(x) for x in bom['lines'] if not x.get('have')}
    lines = [x for x in bom['lines'] if offers.get(x['id'])]
    shops = sorted({o['shop'] for v in offers.values() for o in v})
    if len(shops) > MOST_SHOPS:         # keep the ones that are cheapest at something
        best = {min(v, key=lambda o: cost(x, o, bom)[1])['shop'] for x in lines for v in [offers[x['id']]]}
        shops = sorted(best)[:MOST_SHOPS]
    found = None
    for n in range(1, len(shops) + 1):
        for group in itertools.combinations(shops, n):
            pick, goods = {}, dict.fromkeys(group, 0.)
            for x in lines:
                here = [o for o in offers[x['id']] if o['shop'] in goods]
                if not here:
                    break
                o = min(here, key=lambda o: cost(x, o, bom)[1])
                pick[x['id']] = o
                goods[o['shop']] += cost(x, o, bom)[1]
            else:
                total = sum(goods.values()) + sum(shipping(bom['shops'][s], g) for s, g in goods.items() if g)
                if found is None or total < found[0] - 1e-6:
                    found = total, pick, goods
    return found


def priced(bom):
    total, pick, goods = cheapest(bom)
    out = {'region': bom['region'], 'checked': min((o['checked'] for o in pick.values()), default=None), 'lines': [], 'shops': []}
    used = 0.
    for x in bom['lines']:
        row = {k: v for k, v in x.items() if k != 'offers'}
        if x.get('have') or x['id'] not in pick:
            row |= {'buy': 0, 'cost': 0, 'used_cost': 0}
            row |= {} if x.get('have') else {'state': 'no price'}
        else:
            o = pick[x['id']]
            packs, c = cost(x, o, bom)
            share = min(1, x['need'] / (packs * o.get('pack', 1)))
            others = sorted((cost(x, p, bom)[1], p['shop']) for p in candidates(x) if p is not o)
            row |= {} if o.get('in_stock') else {'state': 'stock unknown'}
            row |= {'buy': packs, 'pack': o.get('pack', 1), 'each': round(price(o, bom), 2), 'cost': round(c, 2),
                    'used_cost': round(c * share, 2), 'left': round(packs * o.get('pack', 1) - x['need'], 2),
                    'shop': o['shop'], 'shop_name': bom['shops'][o['shop']].get('name', o['shop']), 'url': o['url'],
                    'title': o.get('title', x['name']), 'checked': o['checked'],
                    'next_best': {'shop': others[0][1], 'cost': round(others[0][0], 2)} if others else None}
            used += c * share
        out['lines'].append(row)
    for s, g in goods.items():
        if g:
            shop = bom['shops'][s]
            out['shops'].append({'id': s, 'name': shop.get('name', s), 'goods': round(g, 2), 'shipping': round(shipping(shop, g), 2),
                                 'shipping_known': 'shipping' in shop})
    out |= {'goods': round(sum(goods.values()), 2), 'shipping': round(sum(x['shipping'] for x in out['shops']), 2),
            'total': round(total, 2), 'used': round(used, 2)}
    return out


def money(x, region):
    s = region.get('symbol') or region['currency'] + ' '
    whole = region['currency'] in ('JPY', 'KRW', 'VND', 'IDR', 'HUF', 'CLP') or (region['currency'] == 'INR' and x == round(x))
    return f'{s}{x:,.0f}' if whole else f'{s}{x:,.2f}'


def table(out):
    r = out['region']
    rows = ['| Part | For it | Buy | Shop | Cost |', '|---|---|---|---|---|']
    for kind, title in KINDS.items():
        for x in (x for x in out['lines'] if x['kind'] == kind):
            need = f"{x['need']:g} {x.get('unit', '')}".strip()
            if x.get('have'):
                rows.append(f"| {x['name']} | {need} | – | You have it | – |")
            elif x.get('state') == 'no price':
                rows.append(f"| {x['name']} | {need} | ? | {x['open']} | not in the total |")
            else:
                pack = f" × {x['pack']:g} {x.get('unit', '')}".rstrip() if x['pack'] != 1 else ''
                rows.append(f"| {x['name']} | {need} | {x['buy']}{pack} | [{x['shop_name']}]({x['url']}){', stock not confirmed' if x.get('state') else ''} | {money(x['cost'], r)} |")
    rows += [f"| Shipping | | | {', '.join(s['name'] for s in out['shops'] if s['shipping']) or 'free'} | {money(out['shipping'], r)} |",
             f"| **Total** | | | | **{money(out['total'], r)}** |"]
    return '\n'.join(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('bom')
    p.add_argument('--out')
    p.add_argument('--today', help='for testing, a date like 2026-01-31')
    a = p.parse_args()
    bom = json.load(open(a.bom, encoding='utf-8'))
    bad, warn = (x + y for x, y in zip(problems(bom, date.fromisoformat(a.today) if a.today else date.today()), against_model(bom, Path(a.bom).resolve().parent)))
    for w in warn:
        print('check:', w, file=sys.stderr)
    if bad:
        sys.exit('This BoM can\'t be priced yet:\n' + '\n'.join('  - ' + b for b in bad))
    out = priced(bom)
    print(table(out))
    r = out['region']
    print(f"\nWhat goes into this speaker is worth {money(out['used'], r)}. The rest is left over in packs.")
    for s in out['shops']:
        if not s['shipping_known']:
            print(f"Shipping from {s['name']} isn't known, so it isn't in the total.")
    if a.out:
        out |= {'model': stamp.model(Path(a.bom).resolve().parent / 'cad'), 'list': stamp.short(Path(a.bom).read_bytes())}
        json.dump(out, open(a.out, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)


if __name__ == '__main__':
    main()
