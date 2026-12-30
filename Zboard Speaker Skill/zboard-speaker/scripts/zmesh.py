"""Triangle meshes with a name and a colour, and the GLB files that hold them.

    python zmesh.py model.glb            # what is in it, in millimetres

A GLB is metres with Y up. Everything here is millimetres with Z up, as in the CAD scripts.
"""
import json
import struct
import sys
from dataclasses import dataclass, field

import numpy as np

SIZES = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
TYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}


@dataclass
class Mesh:
    name: str
    v: np.ndarray                       # n x 3, millimetres
    f: np.ndarray                       # m x 3
    color: tuple = (.8, .8, .8)         # linear RGB, 0 to 1, as in glTF
    metal: float = 0.
    rough: float = .6
    alpha: float = 1.
    extra: dict = field(default_factory=dict)

    def moved(self, m):
        """The same mesh through a 4 x 4 matrix."""
        m = np.asarray(m, float)
        f = self.f[:, ::-1] if np.linalg.det(m[:3, :3]) < 0 else self.f
        return Mesh(self.name, self.v @ m[:3, :3].T + m[:3, 3], f, self.color, self.metal, self.rough, self.alpha,
                    dict(self.extra))

    @property
    def box(self):
        return np.array([self.v.min(0), self.v.max(0)])


def srgb(hex_or_rgb):
    """'#5C6166' or (0..1, 0..1, 0..1) in sRGB to the linear RGB that glTF uses."""
    if isinstance(hex_or_rgb, str):
        h = hex_or_rgb.lstrip('#')
        c = np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])
    else:
        c = np.array(hex_or_rgb, float)
    return tuple(np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4))


def _matrix(node):
    if 'matrix' in node:
        return np.array(node['matrix'], float).reshape(4, 4).T
    x, y, z, w = node.get('rotation', [0, 0, 0, 1])
    r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4)
    m[:3, :3] = r * np.array(node.get('scale', [1, 1, 1]))
    m[:3, 3] = node.get('translation', [0, 0, 0])
    return m


UP = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1.]])  # Y up to Z up


def load_glb(path, by_node=True):
    """Every coloured piece of a GLB. The name is that of the topmost named node, or of the nearest."""
    data = open(path, 'rb').read()
    if data[:4] != b'glTF':
        raise ValueError(f'{path} is not a GLB file')
    n = struct.unpack('<I', data[12:16])[0]
    g = json.loads(data[20:20 + n])
    blob = data[20 + n + 8:]

    def read(i):
        a = g['accessors'][i]
        view = g['bufferViews'][a['bufferView']]
        at = view.get('byteOffset', 0) + a.get('byteOffset', 0)
        t, c = np.dtype(TYPES[a['componentType']]), SIZES[a['type']]
        step = view.get('byteStride') or t.itemsize * c
        if step == t.itemsize * c:
            return np.frombuffer(blob, t, a['count'] * c, at).reshape(-1, c)
        raw = np.frombuffer(blob, np.uint8, step * (a['count'] - 1) + t.itemsize * c, at)
        rows = np.lib.stride_tricks.as_strided(raw, (a['count'], t.itemsize * c), (step, 1))
        return np.frombuffer(rows.tobytes(), t).reshape(-1, c)

    out = []

    def walk(i, m, name):
        node = g['nodes'][i]
        m = m @ _matrix(node)
        name = (name or node.get('name')) if by_node else (node.get('name') or name)
        if 'mesh' in node:
            for p in g['meshes'][node['mesh']]['primitives']:
                v = read(p['attributes']['POSITION']).astype(float)
                f = read(p['indices']).reshape(-1, 3).astype(int) if 'indices' in p else np.arange(len(v)).reshape(-1, 3)
                mat = g['materials'][p['material']] if 'material' in p else {}
                pbr = mat.get('pbrMetallicRoughness', {})
                c = pbr.get('baseColorFactor', [.8, .8, .8, 1])
                v = v @ m[:3, :3].T + m[:3, 3]
                if np.linalg.det(m[:3, :3]) < 0:
                    f = f[:, ::-1]
                out.append(Mesh(name or g['meshes'][node['mesh']].get('name', 'part'), v @ UP[:3, :3].T * 1000, f,
                                tuple(c[:3]), pbr.get('metallicFactor', 1.), pbr.get('roughnessFactor', 1.), c[3]))
        for child in node.get('children', []):
            walk(child, m, name)

    for i in g['scenes'][g.get('scene', 0)]['nodes']:
        walk(i, np.eye(4), None)
    return out


def save_glb(meshes, path):
    """Writes meshes to a GLB, one node for each name."""
    g = {'asset': {'version': '2.0', 'generator': 'zboard-speaker'}, 'scene': 0, 'scenes': [{'nodes': []}],
         'nodes': [], 'meshes': [], 'materials': [], 'accessors': [], 'bufferViews': [], 'buffers': []}
    blob, looks, names = bytearray(), {}, {}

    def add(array, kind, target, bounds=False):
        while len(blob) % 4:
            blob.append(0)
        g['bufferViews'].append({'buffer': 0, 'byteOffset': len(blob), 'byteLength': array.nbytes, 'target': target})
        blob.extend(array.tobytes())
        a = {'bufferView': len(g['bufferViews']) - 1, 'count': len(array) if kind != 'SCALAR' else array.size, 'type': kind,
             'componentType': {np.dtype(np.float32): 5126, np.dtype(np.uint32): 5125, np.dtype(np.uint16): 5123}[array.dtype]}
        if bounds:
            a |= {'min': array.min(0).tolist(), 'max': array.max(0).tolist()}
        g['accessors'].append(a)
        return len(g['accessors']) - 1

    for m in meshes:
        look = tuple(round(float(x), 4) for x in (*m.color, m.alpha, m.metal, m.rough))
        if look not in looks:
            looks[look] = len(g['materials'])
            mat = {'pbrMetallicRoughness': {'baseColorFactor': list(look[:4]), 'metallicFactor': look[4], 'roughnessFactor': look[5]}}
            if look[3] < 1:
                mat['alphaMode'] = 'BLEND'
            g['materials'].append(mat)
        used, f = np.unique(m.f, return_inverse=True)
        v = (m.v[used] / 1000 @ UP[:3, :3]).astype(np.float32)
        f = f.reshape(-1).astype(np.uint16 if len(v) < 65536 else np.uint32)
        p = {'attributes': {'POSITION': add(v, 'VEC3', 34962, True)}, 'indices': add(f, 'SCALAR', 34963), 'material': looks[look]}
        if m.name not in names:
            names[m.name] = len(g['meshes'])
            g['meshes'].append({'name': m.name, 'primitives': []})
            g['nodes'].append({'name': m.name, 'mesh': names[m.name]})
            g['scenes'][0]['nodes'].append(len(g['nodes']) - 1)
        g['meshes'][names[m.name]]['primitives'].append(p)
    while len(blob) % 4:
        blob.append(0)
    g['buffers'].append({'byteLength': len(blob)})
    head = json.dumps(g, separators=(',', ':')).encode()
    head += b' ' * (-len(head) % 4)
    with open(path, 'wb') as out:
        out.write(b'glTF' + struct.pack('<II', 2, 28 + len(head) + len(blob)))
        out.write(struct.pack('<I', len(head)) + b'JSON' + head + struct.pack('<I', len(blob)) + b'BIN\0' + blob)


def load(path, name=None, color=(.8, .8, .8), **look):
    """A GLB with its own colours, or an STL, 3MF, OBJ or PLY in the colour given."""
    if str(path).lower().endswith('.glb'):
        return load_glb(path)
    import trimesh
    m = trimesh.load(path, force='mesh')
    return [Mesh(name or str(path), np.asarray(m.vertices, float), np.asarray(m.faces, int), color, **look)]


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for path in sys.argv[1:]:
        boxes = {}
        for m in load(path):
            lo, hi, n = boxes.get(m.name, (np.full(3, 1e9), np.full(3, -1e9), 0))
            boxes[m.name] = np.minimum(lo, m.box[0]), np.maximum(hi, m.box[1]), n + len(m.f)
        print(f'{path}: {len(boxes)} parts, {sum(b[2] for b in boxes.values())} triangles')
        for name, (lo, hi, n) in boxes.items():
            print(f'  {name:14} {np.round(lo, 2).tolist()} to {np.round(hi, 2).tolist()}  {n} triangles')
