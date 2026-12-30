"""Lays the panels out on sheets and writes the files to cut them.

    python cut.py cad/assembly.json --sheet 1200 600             # sheet size in mm
    python cut.py cad/assembly.json --sheet 1200 600 --kerf 0.2  # laser. A table saw or a DIY store's saw takes 3 to 4

Writes cad/cuts.json, which the PDF draws, and a DXF for each sheet: layer CUT for the outlines and holes, DRILL for pilot
holes that don't go through, TEXT for names. Panels may be turned, unless the material has a grain (--grain): then they keep
the direction that they were drawn in, with the grain along the sheet's first side.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import caches                                           # before ezdxf
import ezdxf
import stamp


def place(sizes, sheet, gap, turn):
    """Best-fit packing on free rectangles. Returns sheets of (index, x, y, turned)."""
    W, H = sheet
    sheets, free = [], []
    for i in sorted(range(len(sizes)), key=lambda i: (-max(sizes[i]), -min(sizes[i]))):
        best = None
        while best is None:
            for s, rects in enumerate(free):
                for x, y, w, h in rects:
                    for t in ((False, True) if turn else (False,)):
                        a, b = sizes[i][::-1] if t else sizes[i]
                        if a <= w + 1e-6 and b <= h + 1e-6:
                            score = (s, min(w - a, h - b), max(w - a, h - b))
                            if best is None or score < best[0]:
                                best = (score, s, x, y, a, b, t)
            if best is None:
                a, b = sizes[i]
                if not (a <= W and b <= H or turn and b <= W and a <= H):
                    raise SystemExit(f'A panel of {a:.0f} x {b:.0f} mm is bigger than the sheet of {W:.0f} x {H:.0f}')
                sheets.append([])
                free.append([(0., 0., W + gap, H + gap)])
        _, s, x, y, a, b, t = best
        sheets[s].append((i, x, y, t))
        used, left = (x, y, a + gap, b + gap), []
        for fx, fy, fw, fh in free[s]:
            ux, uy, uw, uh = used
            if ux >= fx + fw or ux + uw <= fx or uy >= fy + fh or uy + uh <= fy:
                left.append((fx, fy, fw, fh))
                continue
            left += [r for r in ((fx, fy, ux - fx, fh), (ux + uw, fy, fx + fw - ux - uw, fh), (fx, fy, fw, uy - fy), (fx, uy + uh, fw, fy + fh - uy - uh))
                     if r[2] > 1 and r[3] > 1]
        free[s] = [r for r in left if not any(q != r and q[0] <= r[0] and q[1] <= r[1] and q[0] + q[2] >= r[0] + r[2] and q[1] + q[3] >= r[1] + r[3] for q in left)]
        free[s] = list(dict.fromkeys(free[s]))
    return sheets


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('assembly', type=Path)
    p.add_argument('--sheet', type=float, nargs=2, default=(1200, 600))
    p.add_argument('--kerf', type=float, default=3.2, help="the blade's width")
    p.add_argument('--margin', type=float, default=5, help='kept free around the sheet')
    p.add_argument('--grain', action='store_true')
    a = p.parse_args()
    data = json.load(open(a.assembly, encoding='utf-8'))
    groups = {}
    for q in data['parts']:
        if q['what'] == 'sheet':
            for _ in range(q.get('count', 1)):
                groups.setdefault((q.get('material') or 'sheet', q['thickness']), []).append(q)
    if not groups:
        sys.exit('There are no sheet parts in this assembly')
    out = a.assembly.parent / 'cut'
    out.mkdir(exist_ok=True)
    sheets = []
    inner = [x - 2 * a.margin for x in a.sheet]
    for (material, thick), parts in groups.items():
        for n, laid in enumerate(place([q['size'][:2] for q in parts], inner, a.kerf, not a.grain)):
            doc = ezdxf.new('R2010', setup=False)
            doc.units = ezdxf.units.MM
            for layer, color in (('CUT', 7), ('DRILL', 3), ('TEXT', 8), ('SHEET', 9)):
                doc.layers.add(layer, color=color)
            m = doc.modelspace()
            m.add_lwpolyline([(0, 0), (a.sheet[0], 0), tuple(a.sheet), (0, a.sheet[1])], close=True, dxfattribs={'layer': 'SHEET'})
            rows = []
            for i, x, y, turned in laid:
                q = parts[i]
                w, h = q['size'][:2]

                def at(px, py):
                    return (round(a.margin + x + (h - py if turned else px), 2), round(a.margin + y + (px if turned else py), 2))
                row = dict(name=q['name'], x=a.margin + x, y=a.margin + y, w=h if turned else w, h=w if turned else h,
                           outline=[at(*c) for c in q['outline']], openings=[[at(*c) for c in o] for o in q['openings']],
                           holes=[dict(x=at(c['x'], c['y'])[0], y=at(c['x'], c['y'])[1], d=c['d'], blind=c.get('blind', False)) for c in q['holes']])
                for poly in [row['outline'], *row['openings']]:
                    m.add_lwpolyline(poly, close=True, dxfattribs={'layer': 'CUT'})
                for c in row['holes']:
                    m.add_circle((c['x'], c['y']), c['d'] / 2, dxfattribs={'layer': 'DRILL' if c['blind'] else 'CUT'})
                m.add_text(q['name'], height=8, dxfattribs={'layer': 'TEXT', 'insert': (row['x'] + 6, row['y'] + 6)})
                rows.append(row)
            name = f"{material.replace(' ', '-').replace('/', '-')}-{thick:g}mm-{n + 1}.dxf".lower()
            doc.saveas(out / name)
            used = sum(r['w'] * r['h'] for r in rows) / (a.sheet[0] * a.sheet[1])
            sheets.append(dict(material=material, thickness=thick, file=f'cut/{name}', size=list(a.sheet), used=round(used, 3), panels=rows))
            print(f"{material}, {thick:g} mm, sheet {n + 1}: {len(rows)} panels, {used:.0%} used  -> {name}")
    json.dump(dict(model=stamp.model(a.assembly.parent), kerf=a.kerf, margin=a.margin, sheets=sheets), open(a.assembly.with_name('cuts.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)


if __name__ == '__main__':
    main()
