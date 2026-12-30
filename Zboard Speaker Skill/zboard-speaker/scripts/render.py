"""Pictures of the speaker, lit like the board in Z_UI: soft light from above, a bright rim, nothing behind.

    python render.py cad/assembly.json --out renders                  # each step, the cover's and each printed part, in both themes
    python render.py cad/assembly.json --out renders --only step-03   # only that one
    python render.py model.glb --out board.png --view -35 35    # any model

Next to each picture goes a JSON file that says where each named part is in it, so that make_pdf.py can draw
labels and arrows on top. Rays are traced with Embree. Where it has no build (Linux on ARM), shadow maps drawn with
Numba take over by themselves, or with plain NumPy, which is twenty times slower.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from PIL.PngImagePlugin import PngInfo

sys.path.insert(0, str(Path(__file__).parent))
import stamp
import zmesh

try:
    from embreex import rtcore_scene
    from embreex.mesh_construction import TriangleMesh
except ImportError:
    rtcore_scene = None
njit = None
if rtcore_scene is None:                # no Embree for this machine, such as Linux on ARM: Numba is the next best
    try:
        os.environ.setdefault('NUMBA_CACHE_DIR', str(Path(tempfile.gettempdir()) / 'zboard-numba'))
        from numba import njit
    except ImportError:
        pass

CREASE = math.cos(math.radians(32))
FIELD = 20.             # degrees. Narrow, so that parts keep their proportions, as in a catalogue
TILE = 3                # neighbours in a square of 3 x 3 samples each ask for other directions, then share what they found
RAYS = 20               # directions for each sample

# The studio: where each lamp hangs (X right, -Y towards the viewer, Z up, turning with the camera), its half
# angle and soft edge in degrees, and its brightness.
EXPOSURE = 1.05
LAMPS = [((-.40, -.38, .84), 34, 16, 6.6), ((.80, .45, .42), 20, 12, 6.5), ((-.92, .30, .18), 16, 12, 3.6), ((.45, -.88, .10), 26, 22, 1.1)]
ROOM_UP, ROOM_DOWN = .45, .16


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def studio(d, rough=0.):
    """Light from direction d. Rough surfaces see the lamps blurred."""
    out = ROOM_DOWN + (ROOM_UP - ROOM_DOWN) * (.5 + .5 * d[..., 2])
    for at, half, soft, bright in LAMPS:
        a = np.degrees(np.arccos(np.clip(d @ unit(np.array(at)), -1, 1)))
        s = soft + 70 * rough
        k = np.clip((half + s / 2 - a) / s, 0, 1)
        out = out + bright * (half / (half + 35 * rough)) ** 2 * k * k * (3 - 2 * k)
    return out


def directions(n):
    """Directions that sample the studio: many towards the lamps, few elsewhere, each worth the same."""
    i = np.arange(20000)
    z = 1 - 2 * (i + .5) / len(i)
    a = i * math.pi * (3 - math.sqrt(5))
    d = np.stack([np.sqrt(1 - z * z) * np.cos(a), np.sqrt(1 - z * z) * np.sin(a), z], 1)
    light = studio(d)
    total = light.mean() * 4 * math.pi
    pick = np.searchsorted(np.cumsum(light) / light.sum(), (np.arange(n) + .5) / n)
    return d[np.random.default_rng(1).permutation(pick)], total / n


def corner_normals(v, f):
    """Smooth normals at each triangle's corners, but sharp where faces meet at an edge."""
    keys, at = np.unique(np.round(v / 1e-3).astype(np.int64), axis=0, return_inverse=True)
    at = at.reshape(-1)
    g = at[f]
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    u = unit(n)
    corner, face = g.reshape(-1), np.repeat(np.arange(len(f)), 3)
    order = np.argsort(corner, kind='stable')
    corner, face = corner[order], face[order]
    start = np.searchsorted(corner, np.arange(len(keys)))
    many = np.diff(np.append(start, len(corner)))
    out = np.zeros((len(f) * 3, 3))
    small = np.nonzero(many[corner] <= 24)[0]
    for k in range(int(min(24, many.max() if len(many) else 0))):
        has = small[many[corner[small]] > k]
        other = face[start[corner[has]] + k]
        ok = np.einsum('ij,ij->i', u[face[has]], u[other]) > CREASE
        out[has[ok]] += n[other[ok]]
    result = np.empty_like(out)
    result[order] = out
    flat = np.linalg.norm(result, axis=1) < 1e-12
    result[flat] = u[np.repeat(np.arange(len(f)), 3)][flat]
    return unit(result).reshape(-1, 3, 3)


def raster(p, w, h, best=None):
    """Nearest triangle at each pixel. p: triangles x 3 x (x, y, closeness), pixels with x to the right and y down."""
    if best is None:
        best = np.zeros(w * h)
    tri = np.full(w * h, -1)
    if njit:
        fill(np.ascontiguousarray(p, dtype=np.float64), w, h, best, tri)
        return tri, best
    lo = np.clip(np.floor(p[:, :, :2].min(1) - .5), 0, [w, h]).astype(int)
    hi = np.clip(np.ceil(p[:, :, :2].max(1) + .5), 0, [w, h]).astype(int)
    size = np.maximum(hi - lo, 0)
    count = size.prod(1)
    alive = np.nonzero(count)[0]
    ends = np.cumsum(count[alive])
    a = 0
    while a < len(alive):
        b = max(a + 1, int(np.searchsorted(ends, (ends[a - 1] if a else 0) + 6_000_000)))
        t = np.repeat(alive[a:b], count[alive[a:b]])
        base = np.repeat(np.concatenate([[0], np.cumsum(count[alive[a:b]])[:-1]]), count[alive[a:b]])
        k = np.arange(len(t)) - base
        x, y = lo[t, 0] + k % size[t, 0], lo[t, 1] + k // size[t, 0]
        q = p[t]
        px, py = x + .5, y + .5
        d = (q[:, 1, 0] - q[:, 0, 0]) * (q[:, 2, 1] - q[:, 0, 1]) - (q[:, 2, 0] - q[:, 0, 0]) * (q[:, 1, 1] - q[:, 0, 1])
        d = np.where(np.abs(d) < 1e-12, 1e-12, d)
        u = ((px - q[:, 0, 0]) * (q[:, 2, 1] - q[:, 0, 1]) - (q[:, 2, 0] - q[:, 0, 0]) * (py - q[:, 0, 1])) / d
        v = ((q[:, 1, 0] - q[:, 0, 0]) * (py - q[:, 0, 1]) - (px - q[:, 0, 0]) * (q[:, 1, 1] - q[:, 0, 1])) / d
        ok = (u >= 0) & (v >= 0) & (u + v <= 1)
        z = q[:, 0, 2] + u * (q[:, 1, 2] - q[:, 0, 2]) + v * (q[:, 2, 2] - q[:, 0, 2])
        pix, z, t = (y * w + x)[ok], z[ok], t[ok]
        order = np.argsort(z)
        pix, z, t = pix[order], z[order], t[order]           # the closest comes last and wins
        near = np.full(w * h, -1)
        near[pix] = np.arange(len(pix))
        got = np.nonzero(near >= 0)[0]
        i = near[got]
        better = z[i] > best[got]
        best[got[better]], tri[got[better]] = z[i[better]], t[i[better]]
        a = b
    return tri, best


if njit:
    @njit(cache=True)
    def fill(p, w, h, best, tri):
        """The same, one pixel after the other: slow in Python, and fast once Numba has compiled it."""
        for t in range(len(p)):
            x0, y0, z0 = p[t, 0, 0], p[t, 0, 1], p[t, 0, 2]
            ax, ay, az = p[t, 1, 0] - x0, p[t, 1, 1] - y0, p[t, 1, 2] - z0
            bx, by, bz = p[t, 2, 0] - x0, p[t, 2, 1] - y0, p[t, 2, 2] - z0
            d = ax * by - bx * ay
            if abs(d) < 1e-12:
                continue
            left, right = max(0, int(np.floor(x0 + min(0, ax, bx) - .5))), min(w, int(np.ceil(x0 + max(0, ax, bx) + .5)))
            top, foot = max(0, int(np.floor(y0 + min(0, ay, by) - .5))), min(h, int(np.ceil(y0 + max(0, ay, by) + .5)))
            for y in range(top, foot):
                for x in range(left, right):
                    qx, qy = x + .5 - x0, y + .5 - y0
                    u, v = (qx * by - bx * qy) / d, (ax * qy - qx * ay) / d
                    if u >= 0 and v >= 0 and u + v <= 1:
                        z = z0 + u * az + v * bz
                        if z > best[y * w + x]:
                            best[y * w + x], tri[y * w + x] = z, t


class Camera:
    def __init__(self, view, points, size, zoom=1., margin=.06, field=FIELD):
        t, h = np.radians(view)
        self.back = np.array([math.sin(t) * math.cos(h), -math.cos(t) * math.cos(h), math.sin(h)])
        self.right = np.array([math.cos(t), math.sin(t), 0.])
        self.up = np.cross(self.back, self.right)
        self.axes = np.stack([self.right, self.up, self.back])
        self.size = w, ht = size
        self.f = ht / 2 / math.tan(math.radians(field) / 2)
        # As close as it gets with every point inside the picture.
        q = points @ self.axes.T
        fx, fy = self.f / (w / 2 * (1 - 2 * margin)), self.f / (ht / 2 * (1 - 2 * margin))
        lo, hi = q.min(0), q.max(0)
        c = (lo + hi) / 2
        for _ in range(12):
            r = q - c
            away = max((np.abs(r[:, 0]) * fx + r[:, 2]).max(), (np.abs(r[:, 1]) * fy + r[:, 2]).max())
            x, y = r[:, 0] / (away - r[:, 2]), r[:, 1] / (away - r[:, 2])
            step = np.array([(x.max() + x.min()) / 2 * away, (y.max() + y.min()) / 2 * away, 0])
            c = c + step
            if np.abs(step).max() < 1e-3 * away:
                break
        self.distance = away / zoom
        self.eye = c @ self.axes + self.back * self.distance

    def project(self, p):
        """Pixels, x to the right and y down, and the distance."""
        q = (np.asarray(p, float) - self.eye) @ self.axes.T
        z = np.maximum(-q[..., 2], 1e-6)
        return np.stack([self.size[0] / 2 + self.f * q[..., 0] / z, self.size[1] / 2 - self.f * q[..., 1] / z, z], -1)

    def rays(self, x, y):
        d = np.stack([(x - self.size[0] / 2) / self.f, -(y - self.size[1] / 2) / self.f, np.full_like(x, -1.)], -1)
        return unit(d @ self.axes)


class Solids:
    """Triangles that can be looked at and that throw shadows."""

    def __init__(self, tri):
        self.tri = tri
        self.scene, self.maps = None, {}
        if rtcore_scene is not None and len(tri):
            self.scene = rtcore_scene.EmbreeScene()
            TriangleMesh(self.scene, tri.reshape(-1, 3).astype(np.float32), np.arange(len(tri) * 3, dtype=np.int32).reshape(-1, 3))

    def look(self, cam, x, y, rays):
        """The triangle in front at each sample, and how far it is."""
        if not len(self.tri):
            return np.full(len(rays), -1), np.full(len(rays), np.inf)
        if self.scene is not None:
            hit = self.scene.run(np.repeat(cam.eye[None], len(rays), 0).astype(np.float32), rays.astype(np.float32), output=1)
            return np.where(hit['primID'] >= 0, hit['primID'], -1), np.where(hit['primID'] >= 0, hit['tfar'], np.inf)
        w, h = cam.size
        p = cam.project(self.tri)
        p[..., 2] = 1 / p[..., 2]
        t, near = raster(p, w, h)
        i = (y.astype(int) * w + x.astype(int))
        flat = 1 / np.maximum(near[i], 1e-9)
        return t[i], np.where(t[i] >= 0, flat / np.maximum(-(rays @ cam.axes[2]), 1e-6), np.inf)

    def lit(self, p, d, pick):
        """For each point and each of its picked directions: does light get through? Points with the same first direction
        have the others in common too."""
        n, k = pick.shape
        if not len(self.tri):
            return np.ones((n, k), bool)
        if self.scene is not None:
            o = np.repeat(p, k, 0).astype(np.float32)
            return (self.scene.run(o, d[pick.reshape(-1)].astype(np.float32), query='OCCLUDED') < 0).reshape(n, k)
        out = np.ones((n, k), bool)
        size = 420
        ask = [(np.nonzero(pick[:, 0] == first)[0], col) for first in np.unique(pick[:, 0]) for col in range(k)]
        for row, col in ask:
            j = pick[row[0], col]
            if j not in self.maps:
                z = d[j]
                x = unit(np.cross([0, 0, 1.] if abs(z[2]) < .9 else [1., 0, 0], z))
                axes = np.stack([x, np.cross(z, x), z])
                q = self.tri @ axes.T
                lo, hi = q.reshape(-1, 3).min(0), q.reshape(-1, 3).max(0)
                s = size / max(hi[0] - lo[0], hi[1] - lo[1], 1e-6)
                q = np.concatenate([(q[..., :2] - lo[:2]) * s, q[..., 2:] - lo[2] + 1], -1)
                self.maps[j] = axes, lo, s, raster(q, size, size)[1]
            axes, lo, s, depth = self.maps[j]
            q = p[row] @ axes.T
            x, y = np.clip(((q[:, :2] - lo[:2]) * s).astype(int), 0, size - 1).T
            out[row, col] = depth[y * size + x] < q[:, 2] - lo[2] + 1 + 2.5 / s
        return out


def tone(x):
    """Linear light to sRGB, with a soft shoulder."""
    x = np.maximum(x, 0)
    x = x * (1 + x / 7) / (1 + x)
    return np.where(x <= .0031308, 12.92 * x, 1.055 * np.power(np.maximum(x, 1e-9), 1 / 2.4) - .055)


def shade(cam, solids, tri, dist, rays, look, turn, dirs, worth):
    """What each sample that hit something shows: the light on it, its own colour, its reflections and its normal.

    `look` has the arrays that describe the triangles, `turn` says which directions each sample asks for.
    """
    t = look['tri'][tri]
    p = cam.eye + rays * dist[:, None]
    e1, e2, q = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0], p - t[:, 0]
    a, b, c = (np.einsum('ij,ij->i', *x) for x in ((e1, e1), (e1, e2), (e2, e2)))
    d1, d2 = np.einsum('ij,ij->i', q, e1), np.einsum('ij,ij->i', q, e2)
    det = np.maximum(a * c - b * b, 1e-18)
    u, v = np.clip((c * d1 - b * d2) / det, 0, 1), np.clip((a * d2 - b * d1) / det, 0, 1)
    ns = look['normal'][tri]
    n = unit(ns[:, 0] * (1 - u - v)[:, None] + ns[:, 1] * u[:, None] + ns[:, 2] * v[:, None])
    g = unit(np.cross(e1, e2))
    g = np.where(np.einsum('ij,ij->i', g, rays)[:, None] > 0, -g, g)
    n = np.where(np.einsum('ij,ij->i', n, g)[:, None] < 0, -n, n)
    facing = np.clip(-np.einsum('ij,ij->i', n, rays), 0, 1)
    out = p + g * look['bias']
    pick = turn[:, None] + np.arange(RAYS)[None] * TILE ** 2
    cos = np.clip(np.einsum('ij,ikj->ik', n, dirs[pick]), 0, None)
    light = (cos * solids.lit(out, dirs, pick)).mean(1) * worth * len(dirs) / math.pi
    color, metal, rough = look['color'][tri], look['metal'][tri], look['rough'][tri]
    mirror = rays - 2 * np.einsum('ij,ij->i', rays, n)[:, None] * n
    seen = np.empty(len(p))
    for r in np.unique(np.round(rough, 1)):
        i = np.abs(rough - r) <= .0501
        seen[i] = studio(mirror[i] @ cam.lamps.T, max(r, .05) ** 2)
    # What a mirror direction sees of the parts themselves is dark, unless they stand far off.
    where = np.nonzero((rough < .75) | (metal > .3))[0]
    shut = np.ones(len(p), bool)
    if len(where):
        shut[where] = solids.lit(out[where], mirror[where], np.arange(len(where))[:, None])[:, 0] if solids.scene is not None else True
    seen = np.where(shut, seen, .18)
    grazing = (1 - facing) ** 5
    f0 = .04 + (color - .04) * metal[:, None]
    fresnel = f0 + (np.maximum(1 - rough, .04)[:, None] - f0) * grazing[:, None] * (1 - .6 * rough)[:, None]
    fresnel = np.maximum(fresnel, 0)
    return light, color * (1 - metal)[:, None], fresnel * seen[:, None], n, facing


def share(light, part, dist, normal, w, h, near):
    """Averages the light over each sample's neighbours on the same surface, which takes the grain out."""
    img = [a.reshape(h, w, *a.shape[1:]) for a in (light.astype(np.float32), part, dist.astype(np.float32), normal)]
    total, weight = np.zeros((h, w), np.float32), np.zeros((h, w), np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            a, b = (slice(max(dy, 0), h + min(dy, 0)), slice(max(dx, 0), w + min(dx, 0))), \
                (slice(max(-dy, 0), h + min(-dy, 0)), slice(max(-dx, 0), w + min(-dx, 0)))
            ok = (img[1][a] == img[1][b]) & (np.abs(img[2][a] - img[2][b]) < near) & (np.einsum('ijk,ijk->ij', img[3][a], img[3][b]) > .9)
            total[a] += img[0][b] * ok
            weight[a] += ok
    return (total / np.maximum(weight, 1)).reshape(-1)


def picture(meshes, size, view=(-35, 25), focus=None, zoom=1., dim=(), clear=(), scale=2, theme='dark', field=FIELD, margin=.06, lift=0.):
    """Renders meshes (from zmesh) onto nothing. Returns RGBA and the camera.

    dim: names that step back, so that the others stand out. clear: names drawn see-through. focus: meshes that fill
    the picture. theme: 'dark' or 'light', the page that the picture is for. lift: the least that a part reflects, so
    that a black part can still be read on a black page.
    """
    ink = np.array((.96, .95, .96) if theme == 'dark' else (.06, .05, .06))
    w, h = size
    fill = np.concatenate([m.v[np.unique(m.f)] for m in (focus or meshes)])
    cam = Camera(view, fill, (w * scale, h * scale), zoom, margin, field)
    cam.lamps = np.stack([cam.right, -unit(cam.back * [1, 1, 0] + cam.up * [1, 1, 0] * 1e-6), [0, 0, 1.]])   # the studio turns with the camera
    dirs, worth = directions(RAYS * TILE ** 2)
    dirs = dirs @ cam.lamps
    solid = [m for m in meshes if m.alpha >= 1 and m.name not in clear]
    glass = [m for m in meshes if m.alpha < 1 or m.name in clear]

    def seen_as(m):
        c = np.array(m.color[:3], float)
        grey = c @ [.2126, .7152, .0722]
        return c + max(0., lift - grey) * (1 - m.metal)

    def gather(ms):
        n = [len(m.f) for m in ms]
        pick = lambda f: np.repeat(np.array([f(m) for m in ms], float), n, 0) if ms else np.zeros((0, 3))      # noqa: E731
        tri = np.concatenate([m.v[m.f] for m in ms]) if ms else np.zeros((0, 3, 3))
        return dict(tri=tri, normal=np.concatenate([corner_normals(m.v, m.f) for m in ms]) if ms else tri, color=pick(seen_as),
                    metal=pick(lambda m: m.metal), rough=pick(lambda m: m.rough), part=np.repeat(np.arange(len(ms)), n),
                    bias=cam.distance * 2e-5)
    look = gather(solid)
    solids = Solids(look['tri'])
    yy, xx = np.mgrid[0:h * scale, 0:w * scale]
    x, y = xx.reshape(-1) + .5, yy.reshape(-1) + .5
    rays = cam.rays(x, y)
    turn = (xx % TILE + TILE * (yy % TILE)).reshape(-1)
    tri, dist = solids.look(cam, x, y, rays)
    rgb, alpha = np.zeros((len(x), 3)), np.zeros(len(x))
    light, own = np.zeros(len(x)), np.zeros((len(x), 3))
    part = np.full(len(x), -1)
    normal = np.zeros((len(x), 3), np.float32)
    hit = np.nonzero(tri >= 0)[0]
    for i in np.array_split(hit, max(1, len(hit) // 400_000)):
        if len(i):
            light[i], own[i], rgb[i], normal[i], _ = shade(cam, solids, tri[i], dist[i], rays[i], look, turn[i], dirs, worth)
    alpha[hit] = 1
    part[hit] = look['part'][tri[hit]] if len(hit) else -1
    rgb += own * share(light, part, np.where(np.isfinite(dist), dist, 0), normal, w * scale, h * scale, .01 * cam.distance)[:, None]
    # A fine line where one part ends and another begins, or where the depth jumps.
    img = lambda a: a.reshape(h * scale, w * scale, *a.shape[1:])       # noqa: E731
    pid, dd, nn = img(part), img(np.where(np.isfinite(dist), dist, 0)), img(normal)
    line = np.zeros(pid.shape)
    for ax in (0, 1):
        for s in (1, -1):
            q = np.roll(pid, s, ax)
            jump = np.abs(np.roll(dd, s, ax) - dd) > .012 * cam.distance
            behind = dd > np.roll(dd, s, ax)
            line = np.maximum(line, (((q != pid) | jump) & (pid >= 0) & (q >= 0) & behind) * 1.)
            fold = np.einsum('ijk,ijk->ij', np.roll(nn, s, ax), nn) < .5
            line = np.maximum(line, (fold & (q == pid) & (pid >= 0)) * .25)
    rgb *= (1 - .6 * line.reshape(-1))[:, None]
    rgb = tone(rgb * EXPOSURE)
    if dim:
        off = np.array([m.name in dim for m in solid] + [False])
        faint = off[part] & (part >= 0)
        grey = rgb[faint] @ [.3, .59, .11]
        soft = rgb[faint] * .3 + grey[:, None] * .7
        rgb[faint] = soft * .5 if theme == 'dark' else 1 - (1 - soft) * .42
    # See-through parts, the farthest first.
    layers = []
    for m in glass:
        one = gather([m])
        s = Solids(one['tri'])
        t, d = s.look(cam, x, y, rays)
        i = np.nonzero((t >= 0) & (d < dist + 1e-3))[0]
        if len(i):
            lit, c, shine, _, facing = shade(cam, solids, t[i], d[i], rays[i], one, turn[i], dirs, worth)
            c = tone((c * lit[:, None] + shine) * EXPOSURE)
            ghost = m.name in clear
            a = np.clip((.05 if ghost else m.alpha * .8) + (.5 if ghost else .4) * (1 - facing) ** 2.5, 0, 1)
            layers.append((i, d[i], ink * .7 + c * .3 if ghost else c, a))
    for i, d, c, a in sorted(layers, key=lambda z: -np.median(z[1])):
        k = a + alpha[i] * (1 - a)
        rgb[i] = (c * a[:, None] + rgb[i] * (alpha[i] * (1 - a))[:, None]) / np.maximum(k, 1e-6)[:, None]
        alpha[i] = k
    rgb, alpha = img(rgb), img(alpha)
    pre = (rgb * alpha[..., None]).reshape(h, scale, w, scale, 3).mean((1, 3))
    al = alpha.reshape(h, scale, w, scale).mean((1, 3))
    out = np.concatenate([pre / np.maximum(al, 1e-6)[..., None], al[..., None]], -1)
    cam.scale = scale
    cam.names, cam.ids = [m.name for m in solid], pid[::scale, ::scale]          # which part each pixel shows
    return (np.clip(out, 0, 1) * 255 + .5).astype(np.uint8), cam


def hull(p):
    """Convex hull of 2D points, for the outlines that Z_UI draws around a part."""
    p = sorted(set(map(tuple, np.round(p, 1))))
    if len(p) < 3:
        return p

    def half(points):
        out = []
        for q in points:
            while len(out) > 1 and (out[-1][0] - out[-2][0]) * (q[1] - out[-2][1]) <= (out[-1][1] - out[-2][1]) * (q[0] - out[-2][0]):
                out.pop()
            out.append(q)
        return out
    return half(p)[:-1] + half(p[::-1])[:-1]


def turned(pose, about):
    """A 4 x 4 matrix that turns the parts by `pose` degrees around x, then y, then z."""
    m = np.eye(3)
    for axis, a in enumerate(np.radians(pose)):
        c, s = math.cos(a), math.sin(a)
        i, j = [(1, 2), (2, 0), (0, 1)][axis]
        r = np.eye(3)
        r[i, i], r[i, j], r[j, i], r[j, j] = c, -s, s, c
        m = r @ m
    out = np.eye(4)
    out[:3, :3], out[:3, 3] = m, about - m @ about
    return out


class Job:
    """An assembly and what each of its steps shows."""

    def __init__(self, path):
        self.path = path = Path(path)
        self.data = json.load(open(path, encoding='utf-8'))
        project = path.parent.parent / 'project.json'
        self.project = json.load(open(project, encoding='utf-8')) if project.exists() else {}
        self.meshes = zmesh.load_glb(path.with_name('assembly.glb'))
        self.group = {p['name']: p['group'] for p in self.data['parts']}
        self.board = self.data.get('board', {}).get('name')

    def names(self, wanted):
        """Mesh names for part names, groups, the board or one of its parts ('Zboard_01/J3')."""
        wanted = set(wanted)
        return {m.name for m in self.meshes if m.name in wanted or self.group.get(m.name) in wanted or m.name.split('/')[0] in wanted}

    def shown(self, i):
        step = self.data['steps'][i]
        new = self.names(step['add'])
        if step['only']:
            shown = self.names(step['only']) | new
        else:
            shown = set(new)
            for s in self.data['steps'][:i]:
                shown |= self.names(s['add']) | self.names(s['only'])
        return shown - self.names(step['hide']), new

    def place(self, i):
        """The meshes of step i where they belong in its picture, and the arrows for those that move."""
        step = self.data['steps'][i]
        shown, new = self.shown(i)
        away = step['away']
        if not isinstance(away, dict):
            away = {n: away for n in step['add']}
        shift = {}
        for key, by in away.items():
            for n in self.names([key]):
                shift[n] = np.array(by, float)
        ms = [m for m in self.meshes if m.name in shown]
        lo, hi = np.min([m.box[0] for m in ms], 0), np.max([m.box[1] for m in ms], 0)
        pose = turned(step['pose'], (lo + hi) / 2)
        out, moves = [], {}
        for m in ms:
            by = shift.get(m.name, np.zeros(3))
            t = np.eye(4)
            t[:3, 3] = by
            q = m.moved(pose @ t)
            out.append(q)
            if by.any():
                key = m.name.split('/')[0] if m.name.startswith(f'{self.board}/') else m.name
                c = m.box.mean(0) if key == m.name else None
                moves.setdefault(key, []).append((c, by))
        arrows = []
        wanted = None if step.get('arrow') is None else {n.split('/')[0] for n in self.names(step['arrow'])}
        for key, rows in moves.items():
            if wanted is not None and key not in wanted:
                continue
            c = rows[0][0]
            if c is None:
                c = np.mean([m.box for m in ms if m.name.split('/')[0] == key], (0, 1))
            by = rows[0][1]
            ends = np.stack([c + by, c]) @ pose[:3, :3].T + pose[:3, 3]
            arrows.append((key, ends))
        return out, new, arrows


def spot(name, meshes):
    """Points of a named part, or of the board's part, or of the whole board."""
    return [m for m in meshes if m.name == name or m.name.split('/')[0] == name]


def shown_best(cam, meshes):
    """What to point at when a name stands for several things, like four screws: the one that shows most, and a visible
    point of it. Meshes that touch each other are one thing.
    """
    left, things = list(meshes), []
    while left:
        now = [left.pop(0)]
        for m in now:
            near = [x for x in left if (x.box[0] <= m.box[1] + .5).all() and (m.box[0] <= x.box[1] + .5).all()]
            now += near
            left = [x for x in left if not any(x is n for n in near)]
        things.append(now)
    best = (0, things[0], None)
    for now in things:
        ids = [i for i, n in enumerate(cam.names) if any(n == m.name for m in now)]
        y, x = np.nonzero(np.isin(cam.ids, ids)) if ids else ([], [])
        if len(x) > best[0]:
            i = np.argmin((x - np.mean(x)) ** 2 + (y - np.mean(y)) ** 2)
            best = (len(x), now, np.array([x[i] + .5, y[i] + .5]))
    return best[1:]


def marks(cam, job, step, meshes, arrows):
    """Where the labels and arrows go, in the finished picture's pixels."""
    s = cam.scale
    out = dict(size=[cam.size[0] // s, cam.size[1] // s], labels=[], arrows=[])
    groups = {}
    for m in meshes:
        for key in {m.name, job.group.get(m.name, m.name), m.name.split('/')[0]}:
            groups.setdefault(key, []).append(m)
    for c in step['callouts']:
        if 'part' in c:
            ms = groups.get(c['part'], [])
            if not ms:
                continue
            m, at = shown_best(cam, ms)
            p = cam.project(np.concatenate([x.v[np.unique(x.f)] for x in m]))[:, :2] / s
            edge = hull(p)
            at = (p.min(0) + p.max(0)) / 2 if at is None else at
        else:
            lo, hi = np.min([m.box[0] for m in meshes], 0), np.max([m.box[1] for m in meshes], 0)
            q = turned(step['pose'], (lo + hi) / 2) @ np.append(np.array(c['point'], float), 1)
            at, edge = cam.project(q[:3])[:2] / s, []
        out['labels'].append({**{k: v for k, v in c.items() if k not in ('part', 'point')}, 'at': [round(float(v), 1) for v in at],
                              'hull': [[float(a), float(b)] for a, b in edge]})
    seen = set()
    for key, ends in arrows:
        a, b = cam.project(ends)[:, :2] / s
        if np.hypot(*(a - b)) > 12:
            row = [round(float(v), 1) for v in (*a, *b)]
            if tuple(row) not in seen:
                seen.add(tuple(row))
                out['arrows'].append({'part': key, 'from': row[:2], 'to': row[2:]})
    return out


def paint(job, what, a, theme):
    """One picture: 'step-03', 'hero', or 'part-Body' as it lies on the bed."""
    scale = 1 if a.draft else 2
    out = a.out / theme
    out.mkdir(parents=True, exist_ok=True)
    if what.startswith('step-'):
        i = int(what[5:]) - 1
        step = job.data['steps'][i]
        meshes, new, arrows = job.place(i)
        fixed = {m.name for m in meshes} - new
        focus = [m for n in step['focus'] for m in meshes if m.name in job.names([n])] or None
        img, cam = picture(meshes, a.size, step['view'], focus, step['zoom'], dim=fixed if new else (), clear=job.names(step['clear']), scale=scale,
                           theme=theme, lift=.17 if theme == 'dark' else .1)
        json.dump(marks(cam, job, step, meshes, arrows), open(out / f'{what}.json', 'w'))
    elif what == 'hero':
        h = job.project.get('hero') or {}
        last = job.names([n for s in job.data['steps'] for n in [*s['add'], *s['only']]]) if job.data['steps'] else {m.name for m in job.meshes}
        meshes = [m for m in job.meshes if m.name in last]
        img, _ = picture(meshes, (1640, 1330), h.get('view', (-32, 14)), None, h.get('zoom', .92), scale=scale, theme=theme, lift=.035, margin=.09)
    elif what == 'board':
        img, _ = picture(zmesh.load(Path(__file__).parent.parent / 'assets' / 'zboard_01.glb'), (900, 700), (-32, 40), scale=scale, theme=theme)
    else:
        q = next(q for q in job.data['parts'] if 'part-' + Path(q.get('file', '-')).stem == what)
        look = next(m for m in job.meshes if m.name == q['name'])
        m = zmesh.load(job.path.parent / q['file'])[0]
        m.color, m.metal, m.rough, m.alpha = look.color, look.metal, look.rough, look.alpha
        img, _ = picture([m], (820, 520), (-35, 32), scale=scale, theme=theme, lift=.17 if theme == 'dark' else .1)
    info = PngInfo()
    info.add_text('model', stamp.picture(job.path.parent, job.data, what))
    Image.fromarray(img).save(out / f'{what}.png', pnginfo=info)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('model')
    p.add_argument('--out', required=True, type=Path, help='a folder, which gets dark/ and light/, or one .png')
    p.add_argument('--only', nargs='*', help="some of them: step-03, hero, board, part-Body")
    p.add_argument('--size', type=int, nargs=2, default=(1640, 800))
    p.add_argument('--view', type=float, nargs=2, default=(-32, 18))
    p.add_argument('--pose', type=float, nargs=3, default=(0, 0, 0))
    p.add_argument('--theme', choices=('dark', 'light', 'both'), default='both')
    p.add_argument('--clear', nargs='*', default=())
    p.add_argument('--hide', nargs='*', default=())
    p.add_argument('--zoom', type=float, default=1.)
    p.add_argument('--lift', type=float, default=.05, help='the least that a part reflects, 0 to 1')
    p.add_argument('--draft', action='store_true', help='quick and rough')
    p.add_argument('--jobs', type=int, default=min(4, os.cpu_count() or 1))
    a = p.parse_args()
    scale = 1 if a.draft else 2
    if a.out.suffix == '.png':
        if a.model.endswith('.json'):
            job = Job(a.model)
            ms = [m for m in job.meshes if m.name not in job.names(a.hide)]
            clear = job.names(a.clear)
        else:
            ms, clear = [m for m in zmesh.load(a.model) if m.name not in a.hide], set(a.clear)
        a.theme = 'dark' if a.theme == 'both' else a.theme
        mid = np.mean([np.min([m.box[0] for m in ms], 0), np.max([m.box[1] for m in ms], 0)], 0)
        img, _ = picture([m.moved(turned(a.pose, mid)) for m in ms], a.size, a.view, None, a.zoom, clear=clear, scale=scale,
                         theme=a.theme, lift=a.lift)
        a.out.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(img).save(a.out)
        return
    job = Job(a.model)
    every = [f'step-{i + 1:02}' for i in range(len(job.data['steps']))] + ['hero', 'board']
    every += ['part-' + Path(q['file']).stem for q in job.data['parts'] if q['what'] == 'printed']
    themes = ('dark', 'light') if a.theme == 'both' else (a.theme,)
    todo = [(w, t) for t in themes for w in a.only or every]
    if len(todo) == 1:
        start = time.time()
        paint(job, *todo[0][:1], a, todo[0][1])
        print(f'{todo[0][1]}/{todo[0][0]}  {time.time() - start:.1f} s')
        return
    if rtcore_scene is None:
        print('No Embree here. ' + ('Numba does it, in about twice the time.' if njit else 'Without Numba either, each picture takes minutes: run setup.py.'),
              file=sys.stderr)
    # Each picture gets a process of its own. Python's process pool needs semaphores, which some sandboxes refuse.
    same = [sys.executable, __file__, a.model, '--out', str(a.out), '--size', *map(str, a.size)] + ['--draft'] * a.draft

    def run(q):
        return subprocess.run([*same, '--theme', q[1], '--only', q[0]], capture_output=True, text=True)
    failed = 0
    with ThreadPoolExecutor(max(1, a.jobs)) as pool:
        for q, r in zip(todo, pool.map(run, todo)):
            print(r.stdout.strip() if r.returncode == 0 else f'{q[1]}/{q[0]} failed: {r.stderr.strip()[-400:]}', flush=True)
            failed += r.returncode != 0
    if failed:
        sys.exit(1)


if __name__ == '__main__':
    main()
