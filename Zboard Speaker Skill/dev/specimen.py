"""Draws the style guide's own PDF from style.py: python specimen.py SKILL_FOLDER RENDERS OUT.pdf"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, sys.argv[1] + '/scripts')
import style                                                                        # noqa: E402
from style import CARD, INSET, ROW, ROW_GAP, TEXT_INSET, TOKENS, Page, backdrop, over, picture, rgb   # noqa: E402

pics = Path(sys.argv[2])
z = Page(sys.argv[3], 'dark', 'A4', 'Z_UI on paper: style guide', 'Zboard')
k, M, GAP, DPI = z.k, 22., 9., 210
W, FOOT = z.w - 2 * M, z.h - M - 44 * k
TABS = ['Look', 'Colour', 'Type', 'Shape', 'Parts', 'Pictures']
X, IN = M + (INSET + TEXT_INSET) * k, W - 2 * (INSET + TEXT_INSET) * k


def page(i, title, status='', theme='dark', first=True):
    z.look(theme)
    z.next()
    if first:
        z.c.bookmarkPage(f'tab-{i}')
    z.tabs(TABS, i, FOOT, M, W)
    z.card(M, M, W, FOOT - GAP - M)
    mid = M + (INSET + ROW / 2) * k
    z.kicker(X, mid, title)
    z.small(M + W - (INSET + TEXT_INSET) * k, mid, status.upper(), 10, align=1, track=.8)
    return M + (INSET + ROW) * k


def scene(name, w, h, area, light=(.5, .4), r=1.):
    A, B = int(w * DPI / 72), int(h * DPI / 72)
    img = backdrop(z, A, B, light)
    top = Image.open(pics / z.theme / f'{name}.png')
    ax, ay, aw, ah = (int(v * DPI / 72) for v in area)
    q = min(aw / top.width, ah / top.height)
    top = top.resize((int(top.width * q), int(top.height * q)), Image.LANCZOS)
    x, y = ax + (aw - top.width) // 2, ay + (ah - top.height) // 2
    img[y:y + top.height, x:x + top.width] = over(img[y:y + top.height, x:x + top.width], top)
    return img


# ---- Look ----
z.c.bookmarkPage('tab-0')
d, s = 272., 1.12
cy = FOOT - 18 - d / 2
z.wheel_at(z.w / 2, cy, d, .6, 'LOOK')
z.tabs(TABS, 0, FOOT, M, W)
h = cy - d / 2 - 14 * d / 316 - 24 - M
img = scene('board', W, h, (W * .32, 52, W * .64, h - 198), (.62, .36))
t = np.clip((np.arange(len(img)) / len(img) - .6) / .4, 0, 1)
a = np.interp(t, [0, .45, 1], [0, .5, .82])[:, None, None]
z.card(M, M, W, h, CARD * s, picture(img * (1 - a) + np.array(z.background) * a))
i = (INSET + TEXT_INSET) * s
z.kicker(M + i, M + (INSET + ROW / 2) * s, 'Style guide', s)
z.small(M + W - i, M + (INSET + ROW / 2) * s, 'FOR BUILD GUIDES', 10, s, align=1, track=.8, color='ink', alpha=.75)
y = M + h - (INSET + ROW) * s
z.ticks(M + i, y + 4 * s, W - 2 * i, 27, k=s)
z.small(M + i, y + 26 * s, 'Dark for screens', 11, s, 'ink', alpha=.7)
z.small(M + W - i, y + 26 * s, 'Light for paper', 11, s, 'ink', align=1, alpha=.7)
z.text(M + i, y - 18 * s, 'One glass card, one click wheel, and type.', 13 * s, 'ink', alpha=.6)
z.text(M + i, y - 36 * s, 'Black and white. Only pictures have colour.', 15 * s, 'ink', alpha=.8)
z.title(M + i, y - 64 * s, 'Z_UI on paper', 25, s)

# ---- Colour ----
y = page(1, 'Colour', 'Theme.swift')
use = dict(background='Behind everything, and the shade under a cover\'s title', page='The page. Text on ink', shell='Cards and panels', wheel='The wheel\'s body',
           rim='The wheel\'s bezel', ink='Text, chosen rows, marks', muted='Kickers, second lines, trailing facts', secondary='Quieter text',
           dim='Axis numbers, the wheel\'s labels', ring='The lettering on the wheel', tick_idle='Ticks that are off', tick_active='Ticks that are on')
z.text(X + IN - 128 * k, y - 2, 'Dark', 15 * k, 'muted', align=.5)
z.text(X + IN - 34 * k, y - 2, 'Light', 15 * k, 'muted', align=.5)
y += 10
for n, pair in TOKENS.items():
    mid = y + 21 * k
    z.text(X, mid - 2.5 * k, n.replace('_', ' '), 12.5 * k, 'ink', 'Orbitron')
    z.text(X, mid + 13 * k, use[n], 13.2 * k, 'muted')
    for v, cx in zip(pair, (X + IN - 128 * k, X + IN - 34 * k)):
        z.fill((cx - 40 * k, y + 4 * k, 80 * k, 34 * k), rgb(v), r=17 * k, edge='ink', edge_alpha=.22, line=.7)
        c = rgb(v)
        z.text(cx, mid + z.middle(12.5 * k), v, 12.5 * k, (0, 0, 0) if sum(c) > 1.5 else (1, 1, 1), align=.5, strong=True)
    y += 45 * k
y += 10 * k
z.section(M + INSET * k, y, W - 2 * INSET * k, 'Ink, thinned')
y += 16 * k
for n, (a, what) in enumerate(((.05, 'Under curves'), (.07, 'Chips'), (.10, 'Round buttons'), (.13, 'Chip and card edges'), (.28, 'EQ ticks that are off'), (.35, 'Label edges'))):
    cx = X + IN / 6 * n
    z.fill((cx, y, IN / 6 - 8, 26 * k), 'ink', a, r=8 * k)
    z.text(cx, y + 42 * k, f'{a:.0%}', 13 * k, 'ink', strong=True)
    for j, q in enumerate(z.wrap(what, IN / 6 - 6, 12 * k)):
        z.text(cx, y + 57 * k + j * 13.5 * k, q, 12 * k, 'muted')

# ---- Type ----
y = page(2, 'Type', 'Orbitron and Oxanium')
y = z.lines(X, y, 'Orbitron is for titles, large figures and lettering. Oxanium is for sentences and for everything small that matters.', IN, 18.5 * k, lead=1.34) + 14 * k
samples = [('Kicker', 'Orbitron 8.6, capitals, tracked .8, muted', lambda x, yy: z.kicker(x, yy, 'What to buy')),
           ('Cover title', 'Orbitron 25 on the cover, strong', lambda x, yy: z.title(x, yy, 'Kestrel', 25)),
           ('Step title', 'Orbitron 21, strong', lambda x, yy: z.title(x, yy, 'Close the front', 21)),
           ('Figure', 'Orbitron 22, its unit Oxanium 15 at 75%', lambda x, yy: z.text(x + z.text(x, yy + z.middle(22 * k, 'Orbitron'), '60', 22 * k, 'ink', 'Orbitron') + 4 * k, yy + z.middle(22 * k, 'Orbitron'), 'Hz', 15 * k, 'ink', alpha=.75)),
           ('Row title', 'Orbitron 12', lambda x, yy: z.text(x, yy + z.middle(12 * k, 'Orbitron'), 'Heat-set insert M3 × 5.7', 12 * k, 'ink', 'Orbitron')),
           ('Step text', 'Oxanium 18, lines 1.3 apart', lambda x, yy: z.text(x, yy + z.middle(18 * k), 'Press the front onto the tape.', 18 * k)),
           ('Label', 'Oxanium 18 strong, its detail 15.5', lambda x, yy: z.text(x, yy + z.middle(18 * k), '7 × M3 × 16', 18 * k, strong=True)),
           ('Small', 'Oxanium 12.1, muted. The smallest there is', lambda x, yy: z.small(x, yy, 'Brass, 1 × pack of 50, uses 14', 11)),
           ('Lettering', 'Orbitron 8.5, tracked 2, on the wheel only', lambda x, yy: z.text(x, yy + 3 * k, 'STEREO SPEAKER AMPLIFIER', 8.5 * k, 'ring', 'Orbitron', track=2 * k))]
for name, spec, draw in samples:
    mid = y + 21 * k
    z.text(X, mid - 2 * k, name, 14.5 * k, 'ink', strong=True)
    z.text(X, mid + 13 * k, spec, 12.5 * k, 'muted')
    draw(X + IN * .56, mid)
    z.line([(X, y + 47 * k), (X + IN, y + 47 * k)], 'ink', .5, .08)
    y += 51 * k
y += 6 * k
y = z.lines(X, y, 'Weights: Medium on dark, SemiBold on light, and one step more for strong. Dark type on a light page needs it to look the same. Sizes are the app\'s points; on paper everything is drawn at 80%.', IN, 15.5 * k, 'muted')
y = z.lines(X, y + 6 * k, 'Pairs are kerned. Letters that neither font has, like Ω, ₹ and →, are drawn in their stroke. For other scripts, name a font that has them in project.json.', IN, 15.5 * k, 'muted')

# ---- Shape ----
y = page(3, 'Shape', 'Every radius is concentric')
y = z.lines(X, y, 'A shape inside another has the outer radius less the distance between them. So a row\'s round end sets the card\'s corner: 25 + 16 = 41.', IN, 18.5 * k, lead=1.34) + 14 * k
q = 2.15
bw, bh = IN, 238 * k
z.c.saveState()
p = z.c.beginPath()
p.rect(X, z.y(y + bh), bw, bh)
z.c.clipPath(p, stroke=0, fill=0)
ox, oy = X + 8, y + 8
z.fill((ox, oy, 900, 600), 'ink', .05, r=CARD * q * k, edge='ink', edge_alpha=.6, line=1)
rx, ry = ox + INSET * q * k, oy + INSET * q * k
z.fill((rx, ry, 860, ROW * q * k), 'ink', r=ROW / 2 * q * k)
z.fill((rx, ry + (ROW + ROW_GAP) * q * k, 860, ROW * q * k), 'ink', .1, r=ROW / 2 * q * k)
z.c.restoreState()
cx, c0 = rx + ROW / 2 * q * k, ry + ROW / 2 * q * k
for r_, deg, name, c_ in ((ROW / 2, 158, '25', 'page'), (CARD, 236, '41', 'page')):
    a = np.radians(deg)
    e = (cx + r_ * q * k * np.cos(a), c0 + r_ * q * k * np.sin(a))
    mid = (cx + ROW / 2 * q * k * np.cos(a), c0 + ROW / 2 * q * k * np.sin(a))
    z.line([(cx, c0), mid], c_, 1.4 * k)
    if r_ == CARD:
        z.line([mid, e], 'ink', 1.4 * k)
        z.dot(*e, 7 * k, 'ink')
    z.text(cx + ROW * .27 * q * k * np.cos(a) + (4 if deg > 200 else 0), c0 + ROW * .27 * q * k * np.sin(a) + (13 * k if deg < 200 else 0), name, 14 * k, c_, strong=True, align=0 if deg > 200 else .5)
z.dot(cx, c0, 8 * k, 'page')
z.text(cx + 30 * k, c0 + z.middle(18 * k), 'A row is 50 tall, so its ends have radius 25', 18 * k, 'page', strong=True)
z.text(cx + 30 * k, c0 + (ROW + ROW_GAP) * q * k + z.middle(18 * k), 'The card is 16 around it: radius 41', 18 * k, 'ink', strong=True)
y += bh + 14 * k
z.section(M + INSET * k, y, W - 2 * INSET * k, 'Distances')
y += 14 * k
for a, b, c in (('Page margin', '22 pt', 'Around the cards and the view bar'), ('Between cards', '9 pt', ''), ('Card inset', '16', 'From the card\'s edge to its rows'),
                ('Text inset', '18', 'From a row\'s end to its text, so text starts 34 in'), ('Step panel', '11', 'From the card\'s edge. Its radius is 41 − 11 = 30'),
                ('Picture tiles', '16', 'Inset like rows. Their radius is 41 − 16 = 25')):
    z.text(X, y + 15 * k, a, 14.5 * k, 'ink', strong=True)
    z.text(X + IN * .27, y + 15 * k, b, 14.5 * k, 'ink')
    z.text(X + IN * .39, y + 15 * k, c, 14.5 * k, 'muted')
    y += 25 * k
y = z.lines(X, y + 10 * k, 'Corners are iOS\'s continuous ones: they leave the straight side early and gently. Where a side is too short for that, as at a capsule\'s end, it becomes a half circle.', IN, 15.5 * k, 'muted') + 12 * k
r = 46 * k
for j, (name, smooth) in enumerate((('Continuous', True), ('A plain circle: not this', False))):
    bx = X + j * (IN / 2 + 4)
    if smooth:
        z.fill((bx, y, IN / 2 - 12, 92 * k + 20), 'ink', .06, r=r, edge='ink', edge_alpha=.8, line=1.2)
    else:
        z.color('ink', .3, stroke=True)
        z.c.setLineWidth(1.2)
        z.c.setDash(3, 3)
        z.c.roundRect(bx, z.y(y + 92 * k + 20), IN / 2 - 12, 92 * k + 20, r, stroke=1, fill=0)
        z.c.setDash()
    z.text(bx + (IN / 2 - 12) / 2, y + (92 * k + 20) / 2 + z.middle(15 * k), name, 15 * k, 'ink' if smooth else 'muted', align=.5, strong=smooth)


# ---- Parts ----
def parts(theme, first):
    y = page(4, 'Parts', 'dark' if theme == 'dark' else 'light', theme, first)
    x, w = M + INSET * k, W - 2 * INSET * k
    z.section(x, y + 6 * k, w, 'Rows')
    y += 18 * k
    y = z.row(x, y, w, 'Heat-set insert M3 × 5.7', '₹129.00', detail='Brass, Ø4.6 · 1 × pack of 50, uses 14 · Shop C ↗')
    y = z.row(x, y, w, 'Everything', '₹7,987.00', detail='The chosen row, one on a page: a pill of ink', chosen=True, strong=True)
    y = z.row(x, y, w, 'Bluetooth', 'Connected', dot=True)
    z.section(x, y + 10 * k, w, 'Figures')
    y += 24 * k
    for j, (a, b, c) in enumerate((('Deepest bass', '60', 'Hz'), ('Loudest at 1 m', '95', 'dB'), ('Air inside', '4.0', 'litres'))):
        z.figure(X + IN / 3 * j, y, a, b, c)
    y += 62 * k
    z.section(x, y, w, 'Chips, buttons, switches')
    cx = X
    for a in (('7 ×', 'M3 × 16'), ('Foam tape', ''), ('220 °C', '', True)):
        cx = z.chip(cx, y + 32 * k, *a)
    z.round_button(cx + 28 * k, y + 32 * k, '3')
    z.round_button(cx + 74 * k, y + 32 * k, 'A', strong=True)
    z.switch(cx + 146 * k, y + 32 * k, True)
    z.switch(cx + 190 * k, y + 32 * k, False)
    y += 66 * k
    z.section(x, y, w, 'Ticks')
    z.ticks(X, y + 24 * k, IN, 27)
    z.lines(X, y + 38 * k, '45 of them, 2 wide. On: 10 tall. Off: 8. They show a share of something, like the range that a speaker covers.', IN, 14 * k, 'muted')
    y += 90 * k
    z.section(x, y, w, 'Marks on pictures')
    yy = y + 62 * k
    ring = [(X + 28 * np.cos(v) + 40, yy + 11 * np.sin(v)) for v in np.linspace(0, 6.28, 60)[:-1]]
    z.fill((X + 14, yy - 9, 52, 18), 'muted', .5, r=6)
    z.hoop(ring)
    lw, lh = z.label_size('7 × M3 × 16')
    z.leader((X + 118, yy), (X + 76, yy), dot=False)
    z.label(X + 118, yy - lh / 2, '7 × M3 × 16')
    lw2, lh2 = z.label_size('B+', 'Right')
    z.leader((X + 262, yy), (X + 236, yy + 12))
    z.label(X + 262, yy - lh2 / 2, 'B+', 'Right')
    z.label(X + 316, yy - z.label_size('USB', 'SW1')[1] / 2, 'USB', 'SW1', strong=True)
    z.arrow((X + 392, yy + 16), (X + 452, yy - 16))
    y = yy + 34 * k
    for j, t_ in enumerate(('An outline for a small part', 'A dot for a big one', 'The answer itself: ink', 'The way it goes')):
        z.lines(X + (0, 226, 316, 388)[j], y, t_, (200, 78, 68, 80)[j], 12.6 * k, 'muted', lead=1.25)
    y += 50 * k
    z.section(x, y, w, 'The view bar, on every page\'s foot')
    z.lines(X, y + 12 * k, 'A bar of 44 with a pick of 4 inside it. Each name leads to its section.', IN, 14 * k, 'muted')


parts('dark', True)
parts('light', False)


# ---- Pictures ----
def pictures(theme, first):
    y = page(5, 'Pictures', theme, theme, first)
    x, w = M + INSET * k, W - 2 * INSET * k
    r = CARD * k - INSET * k
    for j, name in enumerate(('step-11', 'part-Body')):
        bw = (w - 7) * (.64 if j == 0 else .36)
        bx = x if j == 0 else x + (w - 7) * .64 + 7
        z.card(bx, y, bw, 196 * k, r, picture(scene(name, bw, 196 * k, (6, 6, bw - 12, 196 * k - 12))))
    y += 196 * k + 16 * k
    rules = [('Always from the model', 'Every picture is rendered from the project\'s own 3D files. No stock pictures, no drawings from memory.'),
             ('New is bright, old is faded', 'What comes in at a step has its real colours. What is already there fades towards the page.'),
             ('One light', 'Soft, from above, slightly to the left, with a bright rim. The backdrop is the card itself, a little lighter behind the part.'),
             ('A picture fills its card', 'It is clipped by the card\'s corners. Text lies on a glass panel over its foot: the picture blurred, 80% shell over it.'),
             ('Show the work, not the thing', 'Turn the camera to where the hands are. Go close for small things: the picture then runs to the card\'s edges.'),
             ('Two labels, not six', 'Name what the text can\'t. Labels never cover a part that is being fitted, and never each other.')]
    for a, b in rules:
        z.title(X, y + 10 * k, a, 17)
        y = z.lines(X, y + 23 * k, b, IN, 16 * k, 'muted', lead=1.3) + 13 * k


pictures('dark', True)
pictures('light', False)
z.save()
print(z.pages, 'pages', z.missing)
