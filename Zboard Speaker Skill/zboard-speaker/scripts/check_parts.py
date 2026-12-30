"""Checks the enclosure before anything is printed or cut.

    python check_parts.py cad/assembly.json [--project project.json]

For each printed part: one closed solid, fits the bed, no wall too thin, what overhangs. For the whole speaker:
nothing sits inside anything else, plugs reach their ports and fingers the volume buttons, the antenna is clear of metal,
every bought part has its step, and the box holds the air that the acoustics asked for, with no leak. Writes checks.json next
to the assembly. Exits with 1 on a problem. What it has no data for is listed as NOT CHECKED: "all good" means all of it.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import manifold3d as m3
import numpy as np
import trimesh
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).parent))
import render
import stamp
import zmesh
from acoustics import port_length, port_tuning

BOARD = json.load(open(Path(__file__).resolve().parent.parent / 'assets' / 'board.json', encoding='utf-8'))
OVERLAP = 1.        # mm3 that two parts may share before it counts: faces that touch are never exact
ANTENNA = 15.       # mm around the ESP32's antenna without metal
STEEP = 45.         # degrees from upright that prints without supports
SLENDER = 8             # a post that stands free may be this many times taller than thick
EDGE = 2.           # mm around a part that the bed needs for a skirt or a brim


class Rays:
    """The first thing that each ray meets, with Embree or by trying every triangle."""

    def __init__(self, tri):
        self.tri = np.asarray(tri, float)
        self.solids = render.Solids(self.tri)

    def __call__(self, o, d):
        if self.solids.scene is not None:
            hit = self.solids.scene.run(o.astype(np.float32), d.astype(np.float32), output=1)
            return np.where(hit['primID'] >= 0, hit['tfar'], np.inf)
        a, e1, e2 = self.tri[:, 0], self.tri[:, 1] - self.tri[:, 0], self.tri[:, 2] - self.tri[:, 0]
        out = np.full(len(o), np.inf)
        for i in range(len(o)):
            p = np.cross(d[i], e2)
            det = np.einsum('ij,ij->i', e1, p)
            det = np.where(np.abs(det) < 1e-12, np.inf, det)
            s = o[i] - a
            u = np.einsum('ij,ij->i', s, p) / det
            q = np.cross(s, e1)
            v = q @ d[i] / det
            t = np.einsum('ij,ij->i', e2, q) / det
            t = t[(u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-4)]
            out[i] = t.min() if len(t) else np.inf
        return out


def thickness(mesh, n):
    """How thick the part is behind points spread over its surface: (area share, millimetres) for each."""
    p, face = trimesh.sample.sample_surface(mesh, n, seed=1)
    normal = mesh.face_normals[face]
    return Rays(mesh.triangles)(p - normal * .01, -normal) + .01


def fits(size, printer):
    bed = printer['bed']
    if size[2] > bed[2]:
        return False
    size = size[0] + 2 * EDGE, size[1] + 2 * EDGE
    x0, y0, x1, y1 = printer.get('exclude') or (0, 0, 0, 0)       # a corner that the printer needs for itself
    free = [(bed[0], bed[1])] if x1 - x0 <= 0 else [(bed[0] - (x1 - x0), bed[1]), (bed[0], bed[1] - (y1 - y0))]
    return any((size[0] <= w and size[1] <= d) or (size[1] <= w and size[0] <= d) for w, d in free)


def solid(v, f):
    """A mesh for exact overlaps, or None if it isn't closed."""
    v, at = np.unique(np.round(v, 4), axis=0, return_inverse=True)
    f = at.reshape(-1)[f]
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])]
    m = m3.Mesh(v.astype(np.float32), f.astype(np.uint32))
    m.merge()
    try:
        s = m3.Manifold(m)
    except Exception:       # older versions report it in status() instead
        return None
    return s if s.status() == m3.Error.NoError and s.volume() > 0 else None


def posts(mesh, step=2.):
    """Thin posts that stand free while the part prints, as (thickness, height, x, y) on the bed. They wobble under the nozzle."""
    s = solid(mesh.vertices, mesh.faces)
    if s is None:
        return []
    going, out = [], []
    for z in np.arange(step / 2, mesh.bounds[1][2], step):
        islands = sorted(s.slice(float(z)).decompose(), key=lambda c: -c.area())
        still = []
        for c in islands[1:]:                              # the biggest one carries the others
            x0, y0, x1, y1 = c.bounds()
            here = [min(x1 - x0, y1 - y0), step, (x0 + x1) / 2, (y0 + y1) / 2]
            for r in going:
                if math.dist(r[2:], here[2:]) < 3:
                    here = [min(here[0], r[0]), r[1] + step, *here[2:]]
                    going.remove(r)
                    break
            still.append(here)
        out += going
        going = still
    return [r for r in out + going if r[1] > max(40., SLENDER * r[0])]


def board_solids(matrix):
    w, d, t = BOARD['pcb']['size']
    pcb = m3.Manifold.cube((w, d, t))
    for h in BOARD['holes']:
        pcb -= m3.Manifold.cylinder(t + 2, h['d'] / 2).translate((h['x'], h['y'], -1))
    out = {'PCB': pcb}
    for ref, p in BOARD['parts'].items():
        x0, y0, _, x1, y1, z1 = p['box']
        nose = BOARD['ports'].get(ref, {}).get('nose_d')          # the jack's round nose stands out over the edge
        out[ref] = m3.Manifold.cube((x1 - x0, y1 - max(y0, 0), z1 - t)).translate((x0, max(y0, 0), t))
        if nose:
            q = BOARD['ports'][ref]
            out[ref] += m3.Manifold.cylinder(-y0, nose / 2).rotate((90, 0, 0)).translate((q['x'], 0, q['z']))
    for ref, (x0, y0, x1, y1) in BOARD['leads'].items():
        out[ref + ' leads'] = m3.Manifold.cube((x1 - x0, y1 - y0, BOARD['leads_below'])).translate((x0, y0, -BOARD['leads_below']))
    return {k: s.transform(np.asarray(matrix, float)[:3]) for k, s in out.items()}


def may_touch(a, b):
    """Pairs that are meant to share space: threads, and inserts melted into plastic."""
    kinds = {'insert' if 'nsert' in n['name'] else 'screw' if 'crew' in n['name'] else n['what'] for n in (a, b)}
    return kinds == {'insert', 'printed'} or kinds == {'insert', 'screw'} or kinds == {'insert', 'sheet'} \
        or bool(a.get('self_tapping') or b.get('self_tapping')) and 'screw' in kinds


def voxels(tri, lo, pitch, shape):
    """Which cells of a grid lie inside a closed mesh, by counting how often a line from below enters and leaves it."""
    nx, ny, nz = shape
    p = np.asarray(tri, float) - lo
    p = p / pitch + [.0137, .0211, 0]                # off the grid, so that no line runs along an edge
    a = np.clip(np.ceil(p[:, :, :2].min(1) - .5), 0, [nx, ny]).astype(int)
    b = np.clip(np.floor(p[:, :, :2].max(1) - .5) + 1, 0, [nx, ny]).astype(int)
    size = np.maximum(b - a, 0)
    count = size.prod(1)
    toggle = np.zeros((nx * ny, nz + 1), np.int32)
    alive = np.nonzero(count)[0]
    for part in np.array_split(alive, max(1, int(count.sum() // 4_000_000) + 1)):
        if not len(part):
            continue
        t = np.repeat(part, count[part])
        k = np.arange(len(t)) - np.repeat(np.concatenate([[0], np.cumsum(count[part])[:-1]]), count[part])
        x, y = a[t, 0] + k % size[t, 0], a[t, 1] + k // size[t, 0]
        q = p[t]
        px, py = x + .5, y + .5
        d = (q[:, 1, 0] - q[:, 0, 0]) * (q[:, 2, 1] - q[:, 0, 1]) - (q[:, 2, 0] - q[:, 0, 0]) * (q[:, 1, 1] - q[:, 0, 1])
        d = np.where(np.abs(d) < 1e-12, np.inf, d)
        u = ((px - q[:, 0, 0]) * (q[:, 2, 1] - q[:, 0, 1]) - (q[:, 2, 0] - q[:, 0, 0]) * (py - q[:, 0, 1])) / d
        v = ((q[:, 1, 0] - q[:, 0, 0]) * (py - q[:, 0, 1]) - (px - q[:, 0, 0]) * (q[:, 1, 1] - q[:, 0, 1])) / d
        ok = (u >= 0) & (v >= 0) & (u + v < 1) & np.isfinite(d)
        z = q[:, 0, 2] + u * (q[:, 1, 2] - q[:, 0, 2]) + v * (q[:, 2, 2] - q[:, 0, 2])
        z = np.clip(np.ceil(z[ok] - .5), 0, nz).astype(int)
        np.add.at(toggle, ((x * ny + y)[ok], z), 1)
    return (np.cumsum(toggle, 1)[:, :nz] % 2 == 1).reshape(nx, ny, nz)


def skin(tri, lo, pitch, shape):
    """The cells that a surface runs through. It closes what is thinner than a cell, like a cone or a strip of foam."""
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1) / 2
    rng = np.random.default_rng(1)
    n = int(20 * area.sum() / pitch ** 2) + 100          # so many that no cell is missed
    t = tri[rng.choice(len(tri), n, p=area / area.sum())]
    u, v = rng.random((2, n, 1))
    u, v = np.where(u + v > 1, 1 - u, u), np.where(u + v > 1, 1 - v, v)
    cell = ((t[:, 0] + u * (t[:, 1] - t[:, 0]) + v * (t[:, 2] - t[:, 0]) - lo) / pitch).astype(int)
    out = np.zeros(shape, bool)
    out[tuple(np.clip(cell, 0, np.array(shape) - 1).T)] = True
    return out


def gap(free, start):
    """The cell where the air gets out: the tightest place on the widest way from the chamber to the outside."""
    room = ndimage.distance_transform_edt(free)

    def way(least):
        lab = ndimage.label(room >= least)[0]
        return lab[start] and lab[start] == lab[0, 0, 0]

    steps = np.unique(room[room > 0])
    lo, hi = 0, len(steps) - 1
    while lo < hi:                          # how wide a ball gets from one to the other
        mid = (lo + hi + 1) // 2
        lo, hi = (mid, hi) if way(steps[mid]) else (lo, mid - 1)
    lab = ndimage.label(room > steps[lo])[0]
    a, b = lab == lab[start], lab == lab[0, 0, 0]
    while not (a & b).any():                # let both grow through that place until they meet
        a, b = (ndimage.binary_dilation(x) & (room >= steps[lo]) for x in (a, b))
    return np.argwhere(a & b)[0]


def closest(meshes, point):
    """The part that is closest to a point, and a second one if it's about as close."""
    away = {m.name: float(np.linalg.norm(trimesh.triangles.closest_point(m.v[m.f].astype(float), np.tile(point, (len(m.f), 1))) - point, axis=1).min())
            for m in meshes}
    first = min(away.values())
    return sorted((n for n in away if away[n] < first + 3), key=away.get)[:2]


def air(data, meshes, pitch):
    """Fills the chamber from a point inside. Returns its litres, whether the fill got out, and where."""
    lo, hi = np.min([m.box[0] for m in meshes], 0) - 4 * pitch, np.max([m.box[1] for m in meshes], 0) + 4 * pitch
    shape = np.ceil((hi - lo) / pitch).astype(int)
    full, thin = np.zeros(shape, bool), np.zeros(shape, bool)
    for m in meshes:
        tri = m.v[m.f].astype(float)
        inside = voxels(tri, lo, pitch, shape)
        full |= inside
        cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        volume = abs(np.einsum('ij,ij->i', tri[:, 0], cross).sum()) / 6
        if 4 * volume / np.linalg.norm(cross, axis=1).sum() < 2.5 * pitch:          # its usual thickness
            thin |= skin(tri, lo, pitch, shape)
    at = np.stack(np.meshgrid(*[lo[i] + (np.arange(shape[i]) + .5) * pitch for i in range(3)], indexing='ij'), -1)
    for hole in data.get('openings', []):
        i = 'xyz'.index(hole['axis'])
        off = at - np.array(hole['at'], float)
        side = np.delete(off, i, -1)
        thin |= (np.abs(off[..., i]) < 1.6 * pitch) & ((side ** 2).sum(-1) < (hole['d'] / 2) ** 2)
    label, _ = ndimage.label(~(full | thin))
    start = np.array([data['inside']]).reshape(-1, 3)        # one point, or one for each chamber
    found = []
    for s in start:
        k = label[tuple(((s - lo) / pitch).astype(int))]
        if k == 0:
            raise ValueError(f'The point {s.tolist()} in "inside" is not in the air. Move it')
        # The skins took a layer of air that is really there.
        room = ndimage.binary_dilation(label == k, iterations=1, mask=~full)
        out = bool(k == label[0, 0, 0])
        at = lo + (gap(label > 0, tuple(((s - lo) / pitch).astype(int))) + .5) * pitch if out else None
        found.append((k, float(room.sum()) * pitch ** 3 / 1e6, out, at))
    return found


def covered(ref, m, others):
    """What keeps a finger from one of the board's buttons: nothing if it is open, or has a pin on it that comes out."""
    b, up, far = BOARD['buttons'][ref], m[:3, 2], 500.
    o = np.array([[b['x'] + x, b['y'] + y, b['top_z'] + .01, 1.] for x, y in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))]) @ m[:3].T
    d = np.repeat(up[None], len(o), 0)
    over = []
    for x in others:
        look = Rays(x.v[x.f])
        start = look(o, d).min()
        if np.isfinite(start):
            over.append((start, far - look(o + far * d, -d).min(), x))
    if not over:
        return []
    start, end, first = min(over, key=lambda h: h[0])
    if start > 2 or np.sort(np.ptp(first.box, 0))[1] > 30:      # not a pin: too far from the button, or a whole panel
        return [first.name]
    return [x.name for _, there, x in over if x is not first and there > end + .1]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('assembly', type=Path)
    p.add_argument('--project', type=Path)
    a = p.parse_args()
    data = json.load(open(a.assembly, encoding='utf-8'))
    where = a.project or a.assembly.parent.parent / 'project.json'
    project = json.load(open(where, encoding='utf-8')) if where.exists() else {}
    printer = project.get('printer') or {}
    nozzle = printer.get('nozzle', .4)
    meshes = [m for m in zmesh.load_glb(a.assembly.with_name('assembly.glb'))]
    problems, notes, parts, skipped = [], [], [], []

    for part in data['parts']:
        if part['what'] != 'printed':
            continue
        mesh = trimesh.load(a.assembly.parent / part['file'], force='mesh')
        mesh.merge_vertices()
        row = dict(name=part['name'], size=part['size'], cm3=round(abs(mesh.volume) / 1e3, 1))
        if not mesh.is_watertight:
            problems.append(f"{part['name']}: its surface is not closed, so a slicer may misread it")
        bodies = mesh.body_count
        if bodies > 1:
            problems.append(f"{part['name']}: {bodies} separate pieces. Something floats, or doesn't touch what should carry it")
        if printer.get('bed') and not fits(part['size'], printer):
            problems.append(f"{part['name']}: {' x '.join(f'{x:.0f}' for x in part['size'])} mm doesn't fit the bed of {printer['bed']}")
        t = thickness(mesh, 6000 if render.rtcore_scene is not None else 500)
        row['thin_share'] = round(float((t < 2 * nozzle - .02).mean()), 4)
        row['thinnest'] = round(float(np.quantile(t, .002)), 2)
        if row['thin_share'] > .02:
            problems.append(f"{part['name']}: {row['thin_share']:.0%} of it is thinner than two lines of a {nozzle} mm nozzle")
        down = mesh.face_normals[:, 2] < -math.cos(math.radians(90 - STEEP)) - 1e-3
        low = mesh.triangles[:, :, 2].max(1) < .3
        row['overhang_cm2'] = round(float(mesh.area_faces[down & ~low].sum() / 100), 1)
        row['on_bed_cm2'] = round(float(mesh.area_faces[(mesh.face_normals[:, 2] < -.999) & low].sum() / 100), 1)
        if row['on_bed_cm2'] < .02 * part['size'][0] * part['size'][1] / 100:
            notes.append(f"{part['name']}: stands on only {row['on_bed_cm2']} cm2. Use a brim, or lay it another way")
        for thick, tall, x, y in posts(mesh):
            problems.append(f"{part['name']}: a post {thick:.0f} mm thick stands free for {tall:.0f} mm, near x {x:.0f}, y {y:.0f} mm on the bed. "
                            'It wobbles while it prints: let it run into a wall, or join it with a rib')
        parts.append(row)

    if parts and not printer.get('bed'):
        skipped.append('whether the printed parts fit the bed: project.json has no "printer" with a "bed"')

    # Nothing inside anything else.
    solids, broken = [], []
    for part in data['parts']:
        for m in meshes:
            if m.name == part['name']:
                s = solid(m.v, m.f)
                if s is None:
                    broken.append(part['name'])
                else:
                    solids.append((part, s, s.bounding_box()))
    if data.get('board'):
        name = data['board']['name']
        for ref, s in board_solids(data['board']['matrix']).items():
            solids.append((dict(name=f'{name}/{ref}', what='board', group=name), s, s.bounding_box()))
    clash = {}
    for i, (pa, sa, ba) in enumerate(solids):
        for pb, sb, bb in solids[i + 1:]:
            if (pa['what'] == pb['what'] == 'board') or pa['group'] == pb['group'] or may_touch(pa, pb):
                continue
            wires = [p['group'].lower().startswith('wire') for p in (pa, pb)]
            if any(wires) and (all(wires) or (pa, pb)[wires[0]]['what'] not in ('printed', 'sheet')):
                continue                                   # a wire ends in things, but never goes through a wall
            if any(ba[k] >= bb[k + 3] or bb[k] >= ba[k + 3] for k in range(3)):
                continue
            v = (sa ^ sb).volume()
            if v > OVERLAP:
                key = (pa['group'], pb['group'] if pb['what'] != 'board' else pb['name'])
                clash[key] = clash.get(key, 0) + v
    problems += [f'{x} and {y} share {v:.0f} mm3' for (x, y), v in clash.items()]
    if broken:
        notes.append(f'Not checked for overlaps, because their meshes are not closed: {", ".join(broken)}')

    # The board: plugs get in, and the antenna has room.
    if data.get('board'):
        m = np.array(data['board']['matrix'], float)
        others = [x for x in meshes if not x.name.startswith(data['board']['name'] + '/')]
        look = Rays(np.concatenate([x.v[x.f] for x in others]))
        power = data['board'].get('power', 'usb')
        for ref in project.get('ports', ['J2'] if power == 'usb' else []):
            port = BOARD['ports'][ref]
            w, h = (.94 * x for x in port['plug_body'])
            u, v = np.meshgrid(np.linspace(-.5, .5, 9), np.linspace(-.5, .5, 7))
            ring = (np.abs(u * w) - (w - h) / 2).clip(0) ** 2 + (v * h) ** 2 <= (h / 2) ** 2
            # From outside the wall: a plug's body may stop where the port's face is.
            y = min(port['face_y'], 0) - .1
            o = np.stack([port['x'] + (u * w)[ring], np.full(ring.sum(), y), port['z'] + (v * h)[ring], np.ones(ring.sum())], 1) @ m[:3].T
            far = look(o, np.repeat(-m[None, :3, 1], len(o), 0))
            if (far < 45).any():
                problems.append(f"{ref}: something is in the way of its plug, {far.min():.1f} mm in front of the board's edge")
        if data.get('buttons'):                             # the designer says how they are pressed
            skipped.append(f"whether SW3 and SW4 can be pressed from outside ({data['buttons']}): look for yourself")
        else:
            for ref in ('SW3', 'SW4'):
                lid = covered(ref, m, others)
                if lid:
                    problems.append(f"{ref} can't be pressed from outside, because of {' and '.join(lid)}. Without both buttons the board takes no "
                                    "new firmware over Bluetooth: plungers() makes push pins, or leave a hole of 5 mm above each")
        if data.get('steps') and not any(ref in json.dumps(data['steps']) for ref in ('SW1', 'SW5')):
            problems.append('No step sets SW1 and SW5 before the board goes in, and later nobody can reach them: switch_step()')
        box = np.array(BOARD['keepouts']['antenna']['itself'], float)
        corner = np.array([[x, y, z, 1] for x in box[[0, 3]] for y in box[[1, 4]] for z in box[[2, 5]]]) @ m[:3].T
        lo, hi = corner.min(0), corner.max(0)
        for x in others:
            if x.metal >= .5 or 'magnet' in x.name:
                near = np.linalg.norm(np.maximum(np.maximum(lo - x.v, x.v - hi), 0), axis=1).min()
                if near < ANTENNA and np.ptp(x.box, axis=0).max() > 8:       # a small screw doesn't matter
                    problems.append(f'{x.name} is {near:.0f} mm from the antenna. It needs {ANTENNA:.0f} mm')

    else:
        skipped.append('ports, buttons and antenna: the model has no board. a.board(...) puts it in')
    if data.get('steps'):
        shown = {n for s in data['steps'] for n in s['add']}
        lost = dict.fromkeys(q['group'] for q in data['parts'] if q['what'] == 'bought' and not {q['name'], q['group']} & shown)
        problems += [f'{g}: no step says when it goes in' for g in lost]

    # The air.
    result = {}
    if data.get('inside'):
        closed = set(data.get('seal') or [])
        group = {q['name']: q['group'] for q in data['parts']}
        wall = [x for x in meshes if x.name in closed or group.get(x.name) in closed or any('driver' in str(g).lower() for g in (x.name, group.get(x.name)))
                and 'crew' not in x.name and 'nsert' not in x.name]
        size = np.ptp(np.concatenate([x.box for x in wall]), 0)
        pitch = max(1., float((size.prod() / 3.5e6) ** (1 / 3)))
        chambers = air(data, wall, pitch)
        result = dict(air_litres=[round(v, 2) for _, v, *_ in chambers], grid_mm=round(pitch, 2), leak=any(out for _, _, out, _ in chambers))
        if result['leak']:
            at = next(at for *_, at in chambers if at is not None)
            problems.append(f"The air chamber has a way out, or a wall under a millimetre, near x {at[0]:.0f}, y {at[1]:.0f}, z {at[2]:.0f} mm, at {' and '.join(closest(wall, at))}")
        else:
            each = sum(v for _, v, *_ in chambers) / len({k for k, *_ in chambers})
            plan = project.get('box') or {}
            tube = math.pi / 4 * plan.get('port_d', 0) ** 2 / 100, data.get('port_length_cm') or plan.get('port_length', 0)
            if plan.get('kind') == 'ported' and all(tube):
                each -= tube[0] * tube[1] / 1e3         # the air in the port belongs to the port
                result['tuning_hz'] = round(port_tuning(*tube, each), 1)
            # The levels, the EQ and every figure in the guide come from acoustics.json. So it has to be about this box.
            sound = where.with_name('acoustics.json')
            if not sound.exists():
                skipped.append('whether this is the box of the calculation: there is no acoustics.json')
            sound = json.load(open(sound, encoding='utf-8')).get('box', {}) if sound.exists() else {}
            for file, box in (('project.json', plan), ('acoustics.json', sound)):
                if box.get('net') and abs(each - box['net']) > .08 * box['net']:
                    problems.append(f"The box holds {each:.2f} litres, and {file} says {box['net']:.2f}")
                if box.get('fb') and abs(result.get('tuning_hz', box['fb']) - box['fb']) > .06 * box['fb']:
                    problems.append(f"The port of {tube[1]:.1f} cm tunes the box to {result['tuning_hz']:.0f} Hz, and {file} says {box['fb']:.0f}. "
                                    f"{port_length(tube[0], box['fb'], each):.1f} cm would do that. Or work out the sound again for the box as it is")
    else:
        skipped.append("the air chamber's volume and leaks: a.extra has no 'inside' and 'seal'")
    out = dict(model=stamp.model(a.assembly.parent), ok=not problems, problems=problems, skipped=skipped, notes=notes, parts=parts, **result)
    json.dump(out, open(a.assembly.with_name('checks.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)

    for r in parts:
        print(f"{r['name']:<22} {' x '.join(f'{x:.0f}' for x in r['size']):<16} mm  {r['cm3']:7.1f} cm3  thinnest {r['thinnest']:.1f} mm  "
              f"overhang {r['overhang_cm2']:.1f} cm2")
    if result:
        print(f"air {', '.join(f'{v:.2f}' for v in result['air_litres'])} litres, {'LEAKS' if result['leak'] else 'no way out'} (it can't see gaps under {2 * result['grid_mm']:.1f} mm)")
    for n in notes:
        print('note:', n)
    for q in problems:
        print('PROBLEM:', q)
    for q in skipped:
        print('NOT CHECKED:', q)
    print(f'{len(problems)} to fix' if problems else 'nothing wrong in what was checked' if skipped else 'all good')
    sys.exit(bool(problems))


if __name__ == '__main__':
    main()
