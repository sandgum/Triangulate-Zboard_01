"""Z_UI's design language for PDFs: its colours, type, shapes and components, drawn with ReportLab.

The numbers are the app's own, in its points. A page uses them at SCALE, so that a row is 40 PDF points tall. The rules
behind them are in references/pdf-style.md. Coordinates here run from the top left, with y down, as in the app.
"""
import functools
import math
import re
import tempfile
import unicodedata
from pathlib import Path

import numpy as np
from fontTools.ttLib import TTFont as Font
from fontTools.varLib import instancer
from PIL import Image
from reportlab.lib.colors import Color
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from scipy import ndimage

FONTS = Path(__file__).resolve().parent.parent / 'assets' / 'fonts'
SCALE = .8           # how big the app is drawn on paper: a row of 50 points becomes 40
PAPER = dict(A4=(595.28, 841.89), Letter=(612., 792.))

# From the app's Theme.swift: (dark, light)
TOKENS = dict(background=('000000', 'FFFFFF'), page=('050304', 'FBFAFB'), shell=('0B0A0B', 'F4F3F4'), wheel=('131113', 'E9E7E9'),
              rim=('E0DCE0', '2E2B2E'), ink=('F5F3F5', '0F0D0F'), muted=('AAA5AA', '5C575D'), secondary=('969198', '6A656C'),
              dim=('8C878E', '7A757C'), ring=('777777', '8C8C8C'), tick_idle=('858187', '8E8A90'), tick_active=('EEEEEE', '161416'))
ROW, INSET, TEXT_INSET, ROW_GAP = 50, 16, 18, 2         # a row's height, the card's padding, a row's text, between rows
CARD = INSET + ROW / 2                                  # a card's corner is concentric with the round end of a row
TICKS = 45
ARC = 50.                                               # half the wheel's volume line, in degrees


def halves():
    """Half a corner of radius 1, from its long straight side to the 45 degree point, as two curves: iOS's continuous one
    and a circle's. The other half is the same with x and y swapped. The two lie within a hundredth of each other, but
    the continuous one starts half a radius earlier.
    """
    a, b, c, d = (np.array(p) for p in ((.63149399, .07491100), (.37282392, .16905899), (.16906013, .37282401), (.07491176, .63149399)))
    ab, bc, cd = (a + b) / 2, (b + c) / 2, (c + d) / 2
    smooth = [(1.52866471, 0), (1.08849323, 0), (.86840689, 0), a, ab, (ab + bc) / 2, ((ab + bc) / 2 + (bc + cd) / 2) / 2]
    turn = math.asin(1 - a[0])                              # where a circle has the same x

    def at(q):
        return np.array([1 - math.sin(q), 1 - math.cos(q)]), np.array([-math.cos(q), math.sin(q)])
    (p0, t0), (p1, t1), (p2, t2) = at(0), at(turn), at(math.pi / 4)
    h, g = 4 / 3 * math.tan(turn / 4), 4 / 3 * math.tan((math.pi / 4 - turn) / 4)
    return np.array(smooth, float), np.array([p0, p0 + h * t0, p1 - h * t1, p1, p1 + g * t1, p2 - g * t2, p2])


SMOOTH, ROUND = halves()

# Letters that neither font has, as strokes in cap heights: width, then lines and curves.
DRAWN = {
    'Ω': (.94, [[('M', .03, 0), ('L', .33, 0), ('L', .33, .15), ('C', .13, .26, .06, .42, .06, .58), ('C', .06, .85, .23, 1, .46, 1),
                 ('C', .69, 1, .86, .85, .86, .58), ('C', .86, .42, .79, .26, .59, .15), ('L', .59, 0), ('L', .89, 0)]]),
    '₹': (.8, [[('M', .06, 1), ('L', .72, 1)], [('M', .06, .73), ('L', .72, .73)],
               [('M', .06, 1), ('L', .22, 1), ('C', .62, 1, .62, .45, .22, .45), ('L', .06, .45), ('L', .56, 0)]]),
    '↗': (.86, [[('M', .1, .1), ('L', .7, .7)], [('M', .24, .7), ('L', .7, .7), ('L', .7, .24)]]),
    '→': (1., [[('M', .08, .4), ('L', .86, .4)], [('M', .58, .7), ('L', .88, .4), ('L', .58, .1)]]),
}
SWAPS = {'‑': '-', '▸': '→', 'Ω': 'Ω', '₩': 'KRW ', '✓': '', '\u202f': ' ', '\u00a0': ' ', '\u2009': ' '}


def rgb(h):
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


WEIGHTS = {400: 'Regular', 500: 'Medium', 600: 'SemiBold', 700: 'Bold', 800: 'ExtraBold', 900: 'Black'}


@functools.lru_cache(None)
def static(family, weight):
    """One weight of a variable font, made for this run. Returns the name that ReportLab knows it by."""
    name = f'{family}-{weight}'
    path = Path(tempfile.gettempdir()) / f'zboard-{name}.ttf'
    f = instancer.instantiateVariableFont(Font(FONTS / f'{family}-VF.ttf'), {'wght': weight})
    # ReportLab takes two fonts of one name for the same font, and would set every weight like the first.
    for i in (3, 4, 6):
        f['name'].setName(f'{family}-{WEIGHTS[weight]}', i, 3, 1, 0x409)
        f['name'].removeNames(i, 1, 0)
    f.save(path)
    pdfmetrics.registerFont(TTFont(name, str(path)))
    return name, Font(path)


@functools.lru_cache(None)
def extra(path):
    """A font for scripts that the two don't cover, like Noto Sans JP. It needs TrueType outlines."""
    f = Font(path)
    if 'fvar' in f:
        f = instancer.instantiateVariableFont(f, {a.axisTag: min(max(500, a.minValue), a.maxValue) if a.axisTag == 'wght' else a.defaultValue for a in f['fvar'].axes})
        path = Path(tempfile.gettempdir()) / 'zboard-extra.ttf'
        f.save(path)
    pdfmetrics.registerFont(TTFont('Extra-500', str(path)))
    return 'Extra-500', Font(path)


class Face:
    """One font at one weight: widths, and the pairs that sit closer together."""

    def __init__(self, name, font):
        self.name, self.font = name, font
        self.cmap = font.getBestCmap()
        self.em = font['head'].unitsPerEm
        self.cap = getattr(font['OS/2'], 'sCapHeight', 0) / self.em or .7
        self.width = {c: font['hmtx'][g][0] / self.em for c, g in self.cmap.items()}
        self.pairs = []
        if 'GPOS' in font:
            t = font['GPOS'].table
            ids = {i for f in t.FeatureList.FeatureRecord if f.FeatureTag == 'kern' for i in f.Feature.LookupListIndex}
            for i in sorted(ids):
                for s in t.LookupList.Lookup[i].SubTable:
                    s = s.ExtSubTable if s.LookupType == 9 else s
                    if s.LookupType == 2:
                        self.pairs.append((s, {g: n for n, g in enumerate(s.Coverage.glyphs)}))
        self.kern = functools.lru_cache(None)(self._kern)

    def _kern(self, a, b):
        a, b = self.cmap.get(ord(a)), self.cmap.get(ord(b))
        for s, cover in self.pairs:
            if a not in cover:
                continue
            if s.Format == 1:
                for r in s.PairSet[cover[a]].PairValueRecord:
                    if r.SecondGlyph == b:
                        return (getattr(r.Value1, 'XAdvance', 0) or 0) / self.em
            else:
                r = s.Class1Record[s.ClassDef1.classDefs.get(a, 0)].Class2Record[s.ClassDef2.classDefs.get(b, 0)]
                return (getattr(r.Value1, 'XAdvance', 0) or 0) / self.em
        return 0


@functools.lru_cache(None)
def face(family, weight):
    return Face(*static(family, weight))


class Page:
    """A ReportLab canvas that speaks Z_UI."""

    def __init__(self, path, theme='dark', paper='A4', title='', author='', extra_font=None):
        self.w, self.h = PAPER[paper]
        self.look(theme)
        self.k = SCALE
        self.extra = extra_font
        self.c = canvas.Canvas(str(path), pagesize=(self.w, self.h), pageCompression=1)
        self.c.setTitle(title)
        self.c.setAuthor(author)
        self.c.setCreator('Zboard speaker skill')
        self.missing, self.pages = set(), 1
        self.paint()

    # ---- Pages ----
    def look(self, theme):
        self.theme = theme
        self.dark = theme == 'dark'
        for k, v in TOKENS.items():
            setattr(self, k, rgb(v[not self.dark]))

    def paint(self):
        self.fill((0, 0, self.w, self.h), self.page)

    def next(self):
        self.c.showPage()
        self.pages += 1
        self.paint()

    def save(self):
        self.c.save()

    def y(self, v):
        return self.h - v

    def mix(self, a, b, t):
        a, b = (getattr(self, x) if isinstance(x, str) else x for x in (a, b))
        return tuple(p + (q - p) * t for p, q in zip(a, b))

    def shade(self, dark, light):
        return dark if self.dark else light

    # ---- Shapes ----
    def corner(self, r, w, h):
        """The app's continuous corner. Where a side is too short for it, as at a capsule's end, that half stays round."""
        if r <= 0:
            return np.zeros((13, 2))
        a, b = (r * (ROUND + (SMOOTH - ROUND) * min(1., max(0., (side / 2 / r - 1) / (SMOOTH[0, 0] - 1)))) for side in (w, h))
        return np.concatenate([a[:-1], [(a[-1] + b[-1, ::-1]) / 2], b[-2::-1, ::-1]])

    def rounded(self, x, y, w, h, r, r2=None):
        """A path with continuous corners: all four, or `r` at the top and `r2` at the foot."""
        p = self.c.beginPath()
        a, b = (self.corner(min(q, w / 2, h / 2), w, h) for q in (r, r if r2 is None else r2))
        X, Y = x + w, y + h

        def run(points, first=False):
            q = [(px, self.y(py)) for px, py in points]
            (p.moveTo if first else p.lineTo)(*q[0])
            for i in (1, 4, 7, 10):
                p.curveTo(*q[i], *q[i + 1], *q[i + 2])
        run([(X - c[0], y + c[1]) for c in a], True)
        run([(X - c[0], Y - c[1]) for c in b[::-1]])
        run([(x + c[0], Y - c[1]) for c in b])
        run([(x + c[0], y + c[1]) for c in a[::-1]])
        p.close()
        return p

    def color(self, c, alpha=1, stroke=False):
        c = getattr(self, c) if isinstance(c, str) else c
        (self.c.setStrokeColor if stroke else self.c.setFillColor)(Color(*c[:3], alpha=alpha))

    def fill(self, box, color, alpha=1, r=0, edge=None, edge_alpha=1, line=1, r2=None):
        """A filled shape. `edge` is drawn inside it, as the app does."""
        x, y, w, h = box
        self.color(color, alpha)
        if r or r2:
            self.c.drawPath(self.rounded(x, y, w, h, r, r2), stroke=0, fill=1)
        else:
            self.c.rect(x, self.y(y + h), w, h, stroke=0, fill=1)
        if edge is not None:
            self.outline(box, edge, edge_alpha, r, line, r2)

    def outline(self, box, color, alpha=1, r=0, line=1, r2=None):
        x, y, w, h = box
        i = line / 2
        self.color(color, alpha, stroke=True)
        self.c.setLineWidth(line)
        self.c.drawPath(self.rounded(x + i, y + i, w - line, h - line, max(0, r - i), None if r2 is None else max(0, r2 - i)), stroke=1, fill=0)

    def dot(self, x, y, d, color, alpha=1, line=None):
        self.color(color, alpha, stroke=line is not None)
        if line:
            self.c.setLineWidth(line)
            self.c.circle(x, self.y(y), (d - line) / 2, stroke=1, fill=0)
        else:
            self.c.circle(x, self.y(y), d / 2, stroke=0, fill=1)

    def line(self, points, color, width=1, alpha=1, round_=True, dash=None, close=False):
        self.color(color, alpha, stroke=True)
        self.c.setLineWidth(width)
        self.c.setLineCap(1 if round_ else 0)
        self.c.setLineJoin(1 if round_ else 0)
        self.c.setDash(*dash) if dash else self.c.setDash()
        p = self.c.beginPath()
        p.moveTo(points[0][0], self.y(points[0][1]))
        for a, b in points[1:]:
            p.lineTo(a, self.y(b))
        if close:
            p.close()
        self.c.drawPath(p, stroke=1, fill=0)
        self.c.setDash()

    # ---- Type ----
    def weight(self, strong):
        """Dark type on light needs more weight to look the same, so light mode takes one step more."""
        return (500 if self.dark else 600) + (100 if strong else 0)

    def runs(self, text, family, weight):
        """The text in pieces, each with a face that has its letters."""
        text = ''.join(SWAPS.get(c, c) for c in unicodedata.normalize('NFC', str(text)))
        chain = [face(family, weight)] + ([face('Oxanium', weight)] if family != 'Oxanium' else [])
        if self.extra:
            chain.append(Face(*extra(self.extra))) if not hasattr(self, '_extra') else chain.append(self._extra)
            self._extra = chain[-1]
        out = []

        def put(f, c):
            if out and out[-1][0] is f:
                out[-1][1] += c
            else:
                out.append([f, c])
        for c in text:
            f = next((f for f in chain if ord(c) in f.cmap), None)
            if f:
                put(f, c)
            elif c in DRAWN:
                put('drawn', c)
            else:
                plain = ''.join(x for x in unicodedata.normalize('NFKD', c) if ord(x) in chain[0].cmap)
                self.missing.add(c)
                for x in plain or '?':
                    put(chain[0], x)
        return out, chain[0]

    def measure(self, text, size, family='Oxanium', strong=False, track=0, weight=None):
        runs, first = self.runs(text, family, weight or self.weight(strong))
        w = 0
        for f, s in runs:
            if f == 'drawn':
                w += sum(DRAWN[c][0] * first.cap * size + track for c in s)
            else:
                w += sum(f.width[ord(c)] * size + track for c in s) + sum(f.kern(a, b) * size for a, b in zip(s, s[1:]))
        return w - track if text else 0

    def text(self, x, y, text, size, color='ink', family='Oxanium', strong=False, track=0, align=0, alpha=1, weight=None, link=None):
        """One line, `y` its baseline. align: 0 from the left, .5 centred, 1 to the right. Returns its width."""
        weight = weight or self.weight(strong)
        w = self.measure(text, size, family, strong, track, weight)
        x -= w * align
        runs, first = self.runs(text, family, weight)
        self.color(color, alpha)
        at = x
        for f, s in runs:
            if f == 'drawn':
                cap = first.cap * size
                self.color(color, alpha, stroke=True)
                self.c.setLineWidth(size * (.055 + .00008 * (weight - 300)))
                self.c.setLineCap(0)
                self.c.setLineJoin(0)
                for ch in s:
                    wide, strokes = DRAWN[ch]
                    p = self.c.beginPath()
                    for stroke in strokes:
                        for op, *q in stroke:
                            q = [at + v * cap if i % 2 == 0 else self.y(y) + v * cap for i, v in enumerate(q)]
                            dict(M=p.moveTo, L=p.lineTo, C=p.curveTo)[op](*q)
                    self.c.drawPath(p, stroke=1, fill=0)
                    at += wide * cap + track
                continue
            t = self.c.beginText()
            t.setFont(f.name, size)
            t.setCharSpace(track)
            i = 0
            while i < len(s):                                   # set in pieces, broken where two letters move closer
                j = i + 1
                wide = f.width[ord(s[i])] * size + track
                while j < len(s) and not f.kern(s[j - 1], s[j]):
                    wide += f.width[ord(s[j])] * size + track
                    j += 1
                t.setTextOrigin(at, self.y(y))
                t.textOut(s[i:j])
                at += wide + (f.kern(s[j - 1], s[j]) * size if j < len(s) else 0)
                i = j
            self.c.drawText(t)
        if link:
            self.c.linkURL(link, (x, self.y(y + size * .3), x + w, self.y(y - size)), relative=0)
        return w

    def wrap(self, text, width, size, family='Oxanium', strong=False):
        lines, now = [], ''
        for part in str(text).split('\n'):
            now = ''
            for word in part.split(' '):
                trial = f'{now} {word}' if now else word
                if now and self.measure(trial, size, family, strong) > width:
                    lines.append(now)
                    now = word
                else:
                    now = trial
            lines.append(now)
        return lines

    def lines(self, x, y, text, width, size, color='ink', family='Oxanium', strong=False, lead=1.32, alpha=1, most=None):
        """A paragraph, `y` its top. Returns the y under it."""
        rows = self.wrap(text, width, size, family, strong)
        if most and len(rows) > most:
            rows = rows[:most]
            while rows[-1] and self.measure(rows[-1] + '…', size, family, strong) > width:
                rows[-1] = rows[-1][:-1]
            rows[-1] = rows[-1].rstrip(' ,.;') + '…'
        step = size * lead
        for i, r in enumerate(rows):
            self.text(x, y + step * i + step / 2 + self.middle(size, family), r, size, color, family, strong, alpha=alpha)
        return y + step * len(rows)

    def middle(self, size, family='Oxanium'):
        """How far under the middle of a line its baseline is, so that capitals sit centred."""
        return face(family, 500).cap * size / 2

    def fit(self, text, width, size, family='Oxanium', strong=False, least=.7, track=0):
        """The size at which it fits, down to `least` of what was asked."""
        w = self.measure(text, size, family, strong, track)
        return size if w <= width else max(size * least, size * width / w)

    def cut(self, text, width, size, family='Oxanium', strong=False):
        text = str(text)
        if self.measure(text, size, family, strong) <= width:
            return text
        while text and self.measure(text + '…', size, family, strong) > width:
            text = text[:-1]
        return text.rstrip(' ,.;') + '…'

    # The app's type, in its own points: what each role is set in.
    def kicker(self, x, y, text, k=None, color='muted', align=0, alpha=1):
        k = k or self.k
        return self.text(x, y + self.middle(8.6 * k, 'Orbitron'), str(text).upper(), 8.6 * k, color, 'Orbitron', track=.8 * k, align=align, alpha=alpha)

    def small(self, x, y, text, size=11, k=None, color='muted', align=0, strong=False, link=None, alpha=1, track=0):
        k = k or self.k
        return self.text(x, y + self.middle(1.1 * size * k), text, 1.1 * size * k, color, strong=strong, align=align, link=link, alpha=alpha, track=track * k)

    def title(self, x, y, text, size=21, k=None, color='ink', align=0, width=None):
        k = k or self.k
        s = size * k
        s = self.fit(text, width, s, 'Orbitron', True) if width else s
        return self.text(x, y + self.middle(s, 'Orbitron'), text, s, color, 'Orbitron', strong=True, align=align)

    # ---- Components ----
    def section(self, x, y, w, text):
        """A kicker with a hairline after it, centred on y."""
        k = self.k
        used = self.kicker(x + TEXT_INSET * k, y, text)
        self.line([(x + (TEXT_INSET + 10) * k + used, y), (x + w - TEXT_INSET * k, y)], 'ink', .75, .14)

    def ticks(self, x, y, w, lit, total=TICKS, first=0, mark=None, k=None):
        """The app's row of ticks, centred on y. Lit from `first` up to `lit`."""
        k = k or self.k
        for i in range(total):
            on = first <= i < lit or i == mark
            tall = (10 if on else 8) * k
            left = x + (w - 2 * k) * i / (total - 1)
            self.color(self.tick_active if on else self.tick_idle, 1 if on else .75)
            self.c.roundRect(left, self.y(y + tall / 2), 2 * k, tall, min(1 * k, 1), stroke=0, fill=1)

    def row(self, x, y, w, title, trailing='', chosen=False, detail='', h=ROW, link=None, dot=None, strong=False):
        """A menu row. The chosen one is a pill of ink with the page's colour on it."""
        k = self.k
        tall = h * k
        if chosen:
            self.fill((x, y, w, tall), 'ink', r=tall / 2)
        ink, soft = ('page', self.mix('page', 'ink', .35)) if chosen else ('ink', 'muted')
        left, mid = x + TEXT_INSET * k, y + tall / 2
        if dot is not None:
            self.dot(left + 3 * k, mid, 6 * k, ink if dot else 'dim', line=None if dot else 1)
            left += 16 * k
        used = self.small(x + w - TEXT_INSET * k, mid, trailing, 11, color=soft, align=1, strong=strong, link=link) if trailing else 0
        room = w - (left - x) - TEXT_INSET * k - used - 10 * k
        s = 12 * k
        if detail:
            self.text(left, mid - 3.2 * k, self.cut(title, room, s, 'Orbitron'), s, ink, 'Orbitron')
            self.text(left, mid + 11.6 * k, self.cut(detail, room, 12.1 * k), 12.1 * k, soft)
        else:
            self.text(left, mid + self.middle(s, 'Orbitron'), self.cut(title, room, s, 'Orbitron'), s, ink, 'Orbitron')
        return y + (h + ROW_GAP) * k

    def card(self, x, y, w, h, r=None, picture=None):
        """The glass card. `picture` is an opaque image that fills it."""
        r = CARD * self.k if r is None else r
        if picture is not None:
            self.image(picture, (x, y, w, h), r)
        else:
            self.fill((x, y, w, h), 'shell', r=r)
        self.outline((x, y, w, h), 'ink', self.shade(.13, .1), r, .8)

    def image(self, img, box, r=0):
        """A picture with the page's own corners. Opaque ones go in as JPEG, which keeps the file small."""
        x, y, w, h = box
        self.c.saveState()
        if r:
            self.c.clipPath(self.rounded(x, y, w, h, r), stroke=0, fill=0)
        img = img if isinstance(img, Image.Image) else Image.open(img)
        if img.mode == 'RGBA':
            self.c.drawImage(ImageReader(img), x, self.y(y + h), w, h, mask='auto')
        else:
            import io
            data = io.BytesIO()
            img.convert('RGB').save(data, 'JPEG', quality=92, subsampling=0)
            data.seek(0)
            self.c.drawImage(ImageReader(data), x, self.y(y + h), w, h)
        self.c.restoreState()

    def round_button(self, x, y, text, d=36, strong=False):
        """The setup guide's round button with a number or a glyph in it, centred on x and y."""
        k = self.k
        self.dot(x, y, d * k, 'ink', 1 if strong else .1)
        s = 15 * k
        self.text(x, y + self.middle(s, 'Orbitron'), text, s, 'page' if strong else 'ink', 'Orbitron', strong=True, align=.5)

    def chip(self, x, y, text, detail='', solid=False):
        """A capsule with a short fact, centred on y. Returns the x after it."""
        k = self.k
        s, h = 14 * k, 30 * k
        a = self.measure(text, s, strong=True)
        b = self.measure(detail, s) + 7 * k if detail else 0
        w = a + b + 24 * k
        if solid:
            self.fill((x, y - h / 2, w, h), 'ink', r=h / 2)
        else:
            self.fill((x, y - h / 2, w, h), 'ink', .07, r=h / 2, edge='ink', edge_alpha=.13, line=.75)
        self.text(x + 12 * k, y + self.middle(s), text, s, 'page' if solid else 'ink', strong=True)
        if detail:
            self.text(x + 12 * k + a + 7 * k, y + self.middle(s), detail, s, 'page' if solid else 'ink', alpha=.72)
        return x + w + 6 * k

    def figure(self, x, y, name, value, unit='', size=22):
        """A fact as in the setup guide: its name in small type and the value large under it."""
        k = self.k
        self.text(x, y + 11 * k, name, 15 * k, 'ink', alpha=.75)
        w = self.text(x, y + (18 + size) * k, value, size * k, 'ink', 'Orbitron')
        if unit:
            self.text(x + w + 4 * k, y + (18 + size) * k, unit, 15 * k, 'ink', alpha=.75)

    def switch(self, x, y, on, chosen=False):
        """The small switch at a row's end: `x` is its right edge, `y` its middle."""
        k = self.k
        w, h, i = 32 * k, 18 * k, 2.5 * k
        ink, page = ('page', 'ink') if chosen else ('ink', 'page')
        self.fill((x - w, y - h / 2, w, h), ink, 1 if on else .1, r=h / 2, edge=None if on else ink, edge_alpha=.3)
        d = h - 2 * i
        self.dot(x - i - d / 2 if on else x - w + i + d / 2, y, d, page if on else ink, 1 if on else .75)

    def tabs(self, names, at, y, x, w, h=44):
        """The view bar: where in the guide this page is. Its pick is inset evenly, so it is concentric with the bar."""
        k = self.k
        tall, i = h * k, 5 * k
        self.fill((x, y, w, tall), 'shell', r=tall / 2)
        self.outline((x, y, w, tall), 'ink', self.shade(.14, .1), tall / 2, .8)
        each = (w - 2 * i) / len(names)
        for n, name in enumerate(names):
            left = x + i + each * n
            if n == at:
                self.fill((left, y + i, each, tall - 2 * i), 'ink', r=tall / 2 - i)
            s = 10.3 * k
            self.text(left + each / 2, y + tall / 2 + self.middle(s, 'Orbitron'), name, s, 'page' if n == at else 'secondary', 'Orbitron', align=.5)
            self.c.linkRect('', f'tab-{n}', (left, self.y(y + tall), left + each, self.y(y)), relative=0, Border='[0 0 0]')

    # ---- Marks on a picture, as the setup guide puts them on its 3D board ----
    def hoop(self, points, gap=7):
        """An outline around a part, `gap` off it: a soft halo, then ink."""
        k = self.k
        p = grown(points, gap * k)
        self.line(p, 'background', 5 * k, .55, close=True)
        self.line(p, 'ink', 2 * k, close=True)

    def leader(self, a, b, dot=True):
        k = self.k
        self.line([a, b], 'background', 4 * k, .6)
        self.line([a, b], 'ink', 1.5 * k)
        if dot:
            self.dot(*b, 11 * k, 'background', .55)
            self.dot(*b, 7 * k, 'ink')

    def arrow(self, a, b, size=9):
        """The way that a part goes: a dashed line with a head at its place."""
        k = self.k
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        if d < 6 * k:
            return
        u = ((b[0] - a[0]) / d, (b[1] - a[1]) / d)
        head = min(size * k, d * .45)
        wing = [(b[0] - head * u[0] + s * head * .55 * u[1], b[1] - head * u[1] - s * head * .55 * u[0]) for s in (1, -1)]
        self.line([a, b], 'background', 4.4 * k, .5)
        self.line([wing[0], b, wing[1]], 'background', 4.4 * k, .5)
        self.line([a, b], 'ink', 1.5 * k, dash=((3.5 * k, 3.5 * k), 0))
        self.line([wing[0], b, wing[1]], 'ink', 1.7 * k)

    def label_size(self, text, detail=''):
        k = self.k
        w = max(self.measure(text, 18 * k, strong=True), self.measure(detail, 15.5 * k) if detail else 0)
        return w + 20 * k, (46 if detail else 32) * k

    def label(self, x, y, text, detail='', strong=False):
        """A label's box, its top left at x and y."""
        k = self.k
        w, h = self.label_size(text, detail)
        self.fill((x + .5 * k, y + 2 * k, w, h), 'background', self.shade(.45, .12), r=16 * k)
        self.fill((x, y, w, h), 'ink' if strong else 'shell', r=16 * k)
        if not strong:
            self.outline((x, y, w, h), 'ink', .35, 16 * k, .8)
        ink = 'page' if strong else 'ink'
        if detail:
            self.text(x + 10 * k, y + 20.5 * k, text, 18 * k, ink, strong=True)
            self.text(x + 10 * k, y + 37.5 * k, detail, 15.5 * k, ink, alpha=.75)
        else:
            self.text(x + 10 * k, y + h / 2 + self.middle(18 * k), text, 18 * k, ink, strong=True)

    # ---- The click wheel ----
    def wheel_at(self, cx, cy, d, volume=.6, centre='PLAY', view=0, name='ZBOARD_01', playing=False):
        """The app's wheel with its lettering, keys, centre and volume line."""
        s = d / 316
        pad = .24 * d
        self.image(wheel_image(self, d, volume), (cx - d / 2 - pad, cy - d / 2 - pad, d + 2 * pad, d + 2 * pad))
        # The lettering round the face
        scale = (d - 20 * s) / 300
        size, radius, a = 8.5 * scale, 134 * scale, -math.pi / 2
        ring = f'{name} · STEREO SPEAKER AMPLIFIER · BLUETOOTH & WI-FI'
        for ch in ring:
            w = self.measure(ch, size, 'Orbitron') if ch != ' ' else .32 * size
            step = (w + 2 * scale) / radius
            if a + step > 1.5 * math.pi - .04:
                break
            self.turned(cx, cy, radius, a + w / 2 / radius, ch, size, 'ring')
            a += step
        # The volume line's labels, beyond its ends
        half, size, radius = math.radians(ARC), 8.6 * s, (d / 2 + 14 * s)
        wide = self.measure('0', size, 'Orbitron') + 1 * s
        for text, start in ((f'VOL {round(volume * 100)}%', None), ('TAS5825M', -math.pi / 2 + half + math.radians(3))):
            first = start if start is not None else -math.pi / 2 - half - math.radians(3) - wide * len(text) / radius
            for i, ch in enumerate(text):
                self.turned(cx, cy, radius - size * .3, first + wide * (i + .5) / radius, ch, size, 'dim')
        # The mark, the keys and the centre
        self.logo(cx, cy - d / 2 + 55 * s, 21 * s)
        self.glyph('back', cx - d / 2 + 48 * s, cy, 20 * s)
        self.glyph('forward', cx + d / 2 - 48 * s, cy, 20 * s)
        self.glyph('pause' if playing else 'play', cx, cy + d / 2 - 48 * s, 22 * s)
        mw, mh = (4 * 23 + 4.8) * s, 25.2 * s
        my = cy - 12.6 * s
        self.fill((cx - mw / 2, my - mh / 2, mw, mh), 'ink', .08, r=mh / 2, edge='ink', edge_alpha=.14, line=.9 * s)
        for i in range(4):
            x = cx - mw / 2 + 2.4 * s + 23 * s * (i + .5)
            if i == view:
                self.fill((x - 9.1 * s, my - 7.8 * s, 18.2 * s, 15.6 * s), 'ink', r=7.8 * s)
            self.view_icon(i, x, my, 9.5 * s, 'page' if i == view else 'muted')
        self.text(cx, cy + 20.5 * s, centre, 13 * s, 'ink', 'Orbitron', track=1.8 * s, align=.5)

    def turned(self, cx, cy, radius, angle, ch, size, color):
        self.c.saveState()
        self.c.translate(cx + radius * math.cos(angle), self.y(cy + radius * math.sin(angle)))
        self.c.rotate(-math.degrees(angle) - 90)
        keep, self.h = self.h, 0
        self.text(0, 0, ch, size, color, 'Orbitron', align=.5)
        self.h = keep
        self.c.restoreState()

    def view_icon(self, i, x, y, s, color):
        """Play, input, EQ and mode, small."""
        u = s / 10
        if i == 0:
            self.color(color)
            p = self.c.beginPath()
            p.moveTo(x - 3 * u, self.y(y - 4 * u))
            p.lineTo(x + 4.4 * u, self.y(y))
            p.lineTo(x - 3 * u, self.y(y + 4 * u))
            p.close()
            self.c.drawPath(p, stroke=0, fill=1)
        elif i == 1:
            self.line([(x - 4.4 * u, y), (x + 1 * u, y)], color, 1.5 * u)
            self.line([(x - 1.4 * u, y - 2.6 * u), (x + 1.2 * u, y), (x - 1.4 * u, y + 2.6 * u)], color, 1.5 * u)
            self.line([(x + .6 * u, y - 4.2 * u), (x + 4.4 * u, y - 4.2 * u), (x + 4.4 * u, y + 4.2 * u), (x + .6 * u, y + 4.2 * u)], color, 1.5 * u)
        elif i == 2:
            for dx, at in ((-3.4, 1.6), (0, -1.8), (3.4, .6)):
                self.line([(x + dx * u, y - 4.2 * u), (x + dx * u, y + 4.2 * u)], color, 1.3 * u)
                self.line([(x + (dx - 1.3) * u, y + at * u), (x + (dx + 1.3) * u, y + at * u)], color, 1.7 * u)
        else:
            self.dot(x, y, 4 * u, color)
            for a in range(8):
                q = math.radians(45 * a)
                self.line([(x + 3.5 * u * math.cos(q), y + 3.5 * u * math.sin(q)), (x + 4.4 * u * math.cos(q), y + 4.4 * u * math.sin(q))], color, 1.4 * u)

    def glyph(self, name, x, y, size, color='ink'):
        """The app's outline icons, from their 24 x 24 paths."""
        k = size / 24
        shapes = dict(back=[[(19, 20), (9, 12), (19, 4), None], [(5, 19), (5, 5)]], forward=[[(5, 4), (15, 12), (5, 20), None], [(19, 5), (19, 19)]],
                      left=[[(15, 4), (7, 12), (15, 20)]], right=[[(9, 4), (17, 12), (9, 20)]], play=[[(6, 4), (20, 12), (6, 20), None]],
                      pause=[[(6, 4), (10, 4), (10, 20), (6, 20), None], [(14, 4), (18, 4), (18, 20), (14, 20), None]],
                      check=[[(5, 12.5), (10, 17.5), (19.5, 7)]], down=[[(12, 4), (12, 19)], [(6, 13.5), (12, 19.5), (18, 13.5)]],
                      dots=[[(5, 12), (5.01, 12)], [(12, 12), (12.01, 12)], [(19, 12), (19.01, 12)]])
        for shape in shapes[name]:
            pts = [(x + (p[0] - 12) * k, y + (p[1] - 12) * k) for p in shape if p]
            self.line(pts, color, (3.4 if name == 'dots' else 1.75) * k, close=shape[-1] is None)

    def logo(self, cx, cy, w, color='ink', alpha=1):
        """The Triangulate mark."""
        k = w / 890.81
        path = self.c.beginPath()
        at = lambda px, py: (cx + (px - 445.4) * k, self.y(cy + (py - 315.22) * k))      # noqa: E731
        for op, *q in LOGO:
            pts = [v for i in range(0, len(q), 2) for v in at(q[i], q[i + 1])]
            dict(M=path.moveTo, L=path.lineTo, C=path.curveTo, Z=path.close)[op](*pts)
        self.color(color, alpha)
        self.c.drawPath(path, stroke=0, fill=1, fillMode=0)


LOGO = [('M', 845.61, 630.43), ('L', 45.09, 630.43), ('C', 29.15, 630.43, 14.56, 621.51, 7.28, 607.34), ('C', 0, 593.16, 1.27, 576.1, 10.56, 563.16),
        ('L', 401.93, 17.72), ('C', 409.82, 6.72, 422.48, .14, 436.01, 0), ('C', 436.16, 0, 436.31, 0, 436.46, 0), ('C', 449.83, 0, 462.43, 6.29, 470.46, 17),
        ('L', 879.6, 562.43), ('C', 889.26, 575.31, 890.81, 592.54, 883.62, 606.94), ('C', 876.42, 621.34, 861.7, 630.44, 845.61, 630.44), ('Z',),
        ('M', 127.9, 545.43), ('L', 760.6, 545.43), ('L', 437.23, 114.34), ('L', 127.9, 545.43), ('Z',),
        ('M', 624.55, 511.95), ('C', 614.21, 511.95, 604.01, 507.18, 597.45, 498.18), ('L', 418.27, 252.44), ('C', 407.37, 237.49, 410.65, 216.53, 425.6, 205.64),
        ('C', 440.55, 194.74, 461.51, 198.02, 472.4, 212.97), ('L', 651.58, 458.71), ('C', 662.48, 473.66, 659.2, 494.62, 644.25, 505.51),
        ('C', 638.3, 509.85, 631.39, 511.94, 624.54, 511.94), ('Z',)]


def grown(points, by):
    """A convex outline moved outwards, with round corners."""
    p = np.array(points, float)
    n = len(p)
    if n < 3 or np.ptp(p, 0).max() < 3 * by:            # small things get a circle
        c = (p.min(0) + p.max(0)) / 2
        r = by + np.linalg.norm(p - c, axis=1).max()
        return [(c[0] + r * math.cos(a), c[1] + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 40, endpoint=False)]
    area = sum(p[i][0] * p[(i + 1) % n][1] - p[(i + 1) % n][0] * p[i][1] for i in range(n))
    p = p if area > 0 else p[::-1]
    out = []
    for i in range(n):
        a, b, c = p[i - 1], p[i], p[(i + 1) % n]
        n1, n2 = ((v[1], -v[0]) / np.hypot(*v) for v in (np.array(b - a), np.array(c - b)) if np.hypot(*v) > 0) if np.hypot(*(b - a)) and np.hypot(*(c - b)) else ((0, 0), (0, 0))
        t1, t2 = math.atan2(n1[1], n1[0]), math.atan2(n2[1], n2[0])
        turn = (t2 - t1) % (2 * math.pi)
        turn = 0 if turn > math.pi else turn            # two edges in line, give or take a rounding error
        for t in np.linspace(t1, t1 + turn, max(2, int(turn / .2))):
            out.append((b[0] + by * math.cos(t), b[1] + by * math.sin(t)))
    return out


def backdrop(z, w, h, light=(.5, .42), strength=1.):
    """The soft light behind a picture: the page's colour, brighter where the subject is. w and h in pixels."""
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.hypot((xx / w - light[0]) * w / max(w, h), (yy / h - light[1]) * h / max(w, h)) / .72
    g = np.clip(1 - d, 0, 1) ** 1.6 * strength
    a, b = (np.array(z.shell), np.array(z.mix('shell', 'ink', .16))) if z.dark else (np.array(z.mix('shell', 'ink', .035)), np.array(z.background))
    img = a + (b - a) * g[..., None]
    return np.clip(img + (np.random.default_rng(0).random((h, w, 1)) - .5) / 255, 0, 1)       # a little grain, or the shade shows steps


def over(base, rgba):
    """An RGBA picture on an opaque one, both as arrays."""
    top = np.asarray(rgba, float) / 255
    return base * (1 - top[..., 3:]) + top[..., :3] * top[..., 3:]


def picture(a):
    return Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8))


def wheel_image(z, d, volume, dpi=300):
    """The parts of the wheel that are light and shadow: its body, bezel, glass centre and glowing volume line."""
    k = dpi / 72
    pad = .24 * d
    n = int(round((d + 2 * pad) * k))
    s = d / 316 * k
    R, c = d / 2 * k, n / 2
    yy, xx = np.mgrid[0:n, 0:n] + .5
    dx, dy = xx - c, yy - c
    r = np.hypot(dx, dy)
    page, ink = np.array(z.page), np.array(z.ink)
    img = np.ones((n, n, 3)) * page
    disc = np.clip(R - r + .5, 0, 1)

    def blur(a, radius):
        for _ in range(3):                  # three box filters are as good as a bell curve, and far quicker
            a = ndimage.uniform_filter(a, max(1, round(1.88 * radius)))
        return a

    def on(img, color, a):
        return img + (np.array(color) - img) * a[..., None]
    shadow = np.roll(blur(disc, 25 * s / 2), int(24 * s), 0) * (1 - disc)
    img = on(img, (0, 0, 0), shadow * z.shade(.75, .16))
    # Its body: a light from the upper left
    t = np.hypot(xx - (c - R + .6 * R), yy - (c - R + .5 * R)) / (1.026 * 2 * R)
    stops = [(0, (1, 1, 1), z.shade(.14, 1)), (.58, rgb('131113' if z.dark else 'EEECEE'), z.shade(.92, .96)), (1, rgb('0A090A' if z.dark else 'DCDADC'), .98)]
    # Colour and opacity are mixed together, as a browser does, or the light would have a dark spot in it.
    body = np.stack([np.interp(t, [p for p, _, _ in stops], [q[i] * a for _, q, a in stops]) for i in range(3)], -1)
    alpha = np.interp(t, [p for p, _, _ in stops], [a for _, _, a in stops])
    img = img * (1 - (alpha * disc)[..., None]) + body * disc[..., None]
    up = np.clip(.5 - dy / R / 2, 0, 1)
    img = on(img, (1, 1, 1), blur(1 - disc, 6 * s) * disc * z.shade(.16, .5) * up ** 2)
    img = on(img, (0, 0, 0), blur(1 - disc, 12 * s) * disc * z.shade(.5, .12) * (1 - up) ** 2)
    # The bezel, a stroke of 6 inside the edge
    rim = np.clip(R - r + .5, 0, 1) * np.clip(r - (R - 6 * s) + .5, 0, 1)
    img = on(img, z.rim, rim * .85)
    # The centre: a disc of glass
    H = 67 * s
    hub = np.clip(H - r + .5, 0, 1)
    img = on(img, (1, 1, 1) if z.dark else (1, 1, 1), hub * z.shade(.055, .55))
    edge = hub * np.clip(r - (H - 1.4 * s) + .5, 0, 1)
    tilt = .5 - .5 * dy / np.maximum(r, 1)
    img = on(img, (1, 1, 1), edge * (z.shade(.10, .5) + z.shade(.34, .5) * tilt ** 2))
    img = on(img, (0, 0, 0), np.clip(blur(hub, 9 * s) - hub, 0, 1) * z.shade(.5, .13))
    # The volume line above it
    ar, half = R + 14 * s, ARC
    angle = np.degrees(np.arctan2(dx, -dy))

    def arc(a, b, width):
        body = np.clip(width / 2 - np.abs(r - ar) + .5, 0, 1) * (angle >= a) * (angle <= b)
        for q in (a, b):
            ex, ey = ar * math.sin(math.radians(q)), -ar * math.cos(math.radians(q))
            body = np.maximum(body, np.clip(width / 2 - np.hypot(dx - ex, dy - ey) + .5, 0, 1))
        return body
    end = -half + 2 * half * volume
    img = on(img, ink, arc(-half, half, 3 * s) * .09)
    img = on(img, ink, blur(arc(-half, end, 5 * s), 5 * s) * z.shade(.42, .25))
    img = on(img, ink, arc(-half, end, 3 * s) * np.clip(.4 + .6 * (angle + half) / max(end + half, 1), .4, 1))
    return picture(img)


def markup(text):
    """Splits **strong** from plain text."""
    return [(i % 2 == 1, p) for i, p in enumerate(re.split(r'\*\*', str(text))) if p]
