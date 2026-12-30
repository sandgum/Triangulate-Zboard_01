"""Finds the user's slicer, reads their printer's bed from it, and slices the parts for real times and weights.

    python slicer.py find                                       # which slicers are installed
    python slicer.py printers --match "ender 3"                 # the printers that it knows
    python slicer.py printer "Bambu Lab P1S 0.4 nozzle"         # bed, height, default settings, as JSON for project.json
    python slicer.py slice cad/assembly.json --printer "..." --material PETG --walls 5 --infill 20

Works with OrcaSlicer, Bambu Studio and PrusaSlicer, without opening a window. Add --slicer orca|bambu|prusa if there
are several, or --app PATH for one in an unusual place. It never sends anything to a printer.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import stamp

HOME = Path.home()
WIN = [Path(os.environ.get(k, 'C:/none')) for k in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA')]
MAC = [Path('/Applications'), HOME / 'Applications']
PLACES = {
    'orca': [m / 'OrcaSlicer.app/Contents/MacOS/OrcaSlicer' for m in MAC] + [w / 'OrcaSlicer/orca-slicer.exe' for w in WIN]
    + ['orca-slicer', 'OrcaSlicer', '/opt/OrcaSlicer*', str(HOME / 'Applications/OrcaSlicer*.AppImage'), str(HOME / 'Downloads/OrcaSlicer*.AppImage')],
    'bambu': [m / 'BambuStudio.app/Contents/MacOS/BambuStudio' for m in MAC] + [w / 'Bambu Studio/bambu-studio.exe' for w in WIN]
    + ['bambu-studio', str(HOME / 'Applications/Bambu*.AppImage'), str(HOME / 'Downloads/Bambu*.AppImage')],
    'prusa': [m / p / 'PrusaSlicer.app/Contents/MacOS/PrusaSlicer' for m in MAC for p in ('', 'Original Prusa Drivers')]
    + [w / 'Prusa3D/PrusaSlicer/prusa-slicer-console.exe' for w in WIN] + ['prusa-slicer', 'PrusaSlicer', str(HOME / 'Applications/PrusaSlicer*.AppImage')],
    'cura': [m / 'UltiMaker Cura.app/Contents/MacOS/UltiMaker-Cura' for m in MAC] + [str(w / 'UltiMaker Cura*/UltiMaker-Cura.exe') for w in WIN] + ['cura'],
}
TEST = 'Test piece'
NAMES = dict(orca='OrcaSlicer', bambu='Bambu Studio', prusa='PrusaSlicer', cura='Cura')
RESOURCES = ['../Resources', 'resources', '../share/OrcaSlicer', '../share/BambuStudio', '../share/PrusaSlicer', '../resources']


def find():
    out = {}
    for kind, places in PLACES.items():
        for p in places:
            p = str(p)
            hits = sorted(glob.glob(p)) if '*' in p else [shutil.which(p)] if os.sep not in p and '/' not in p else [p] if os.path.isfile(p) else []
            hits = [h for h in hits if h]
            if hits:
                out[kind] = hits[-1]
                break
    return out


def run(cmd, seconds=300, **kw):
    try:
        return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, errors='replace', timeout=seconds, **kw)
    except subprocess.TimeoutExpired:
        raise SystemExit(f'{Path(str(cmd[0])).name} did not answer within {seconds} s. Slice in its window instead') from None


def program(app):
    """The program itself, also if somebody names a Mac's .app folder."""
    app = Path(app).expanduser()
    if app.suffix == '.app' and app.is_dir():
        inside = app / 'Contents' / 'MacOS'
        named = inside / app.stem
        return named if named.is_file() else next((p for p in sorted(inside.iterdir()) if p.is_file()), app)
    return app


class Slicer:
    """What the three have in common. `settings` holds the design's wishes: layer, walls, infill, supports."""

    def __init__(self, kind, app):
        self.kind, self.app = kind, program(app)
        near = self.app.resolve().parent
        found = [near / r / 'profiles' for r in RESOURCES if (near / r / 'profiles').is_dir()]
        if not found:
            raise SystemExit(f'No profiles next to {app}. If it is an AppImage, unpack it first with --appimage-extract and pass the program inside with --app')
        self.profiles = found[0]
        self.work = Path(tempfile.mkdtemp(prefix='zboard-slice-'))


class Prusa(Slicer):
    def load(self):
        if not hasattr(self, 'all'):
            self.all = {}
            for f in sorted(self.profiles.glob('*.ini')):
                now = None
                for line in open(f, encoding='utf-8', errors='replace'):
                    line = line.rstrip('\n')
                    if line.startswith('['):
                        now = self.all.setdefault(line[1:-1], {})
                    elif now is not None and '=' in line and not line.lstrip().startswith('#'):
                        k, v = line.split('=', 1)
                        now[k.strip()] = v.strip()
        return self.all

    def flat(self, kind, name):
        d, out = self.load()[f'{kind}:{name}'], {}
        for p in filter(None, (x.strip() for x in d.get('inherits', '').split(';'))):
            out |= self.flat(kind, p)
        return out | {k: v for k, v in d.items() if k != 'inherits'}

    def printers(self):
        return [k[8:] for k in self.load() if k.startswith('printer:') and not k.startswith('printer:*')]

    def printer(self, name):
        c = self.flat('printer', name)
        pts = [tuple(map(float, p.split('x'))) for p in c['bed_shape'].split(',')]
        return dict(bed=[round(max(p[0] for p in pts) - min(p[0] for p in pts), 1), round(max(p[1] for p in pts) - min(p[1] for p in pts), 1),
                         float(c.get('max_print_height', 200))],
                    round=len(pts) > 8, nozzle=float(c.get('nozzle_diameter', '0.4').split(',')[0]), process=c.get('default_print_profile', ''),
                    filament=c.get('default_filament_profile', '').strip('"').split('"')[0])

    def filament(self, material, info):
        """The generic one whose name fits the printer's usual filament best."""
        tail = info['filament'].split('@')[1] if '@' in info['filament'] else ''
        names = [k[9:] for k in self.load() if k.startswith('filament:') and f'Generic {material}'.lower() in k.lower()]
        best = [n for n in names if (n.split('@')[1] if '@' in n else '') == tail]
        if not best:
            raise SystemExit(f'No generic {material} for this printer. Pass one with --filament: {", ".join(names[:12])}')
        return min(best, key=len)

    def slice(self, printer, process, filament, files, wish):
        c = self.flat('print', process) | self.flat('filament', filament) | self.flat('printer', printer)
        c |= dict(printer_settings_id=printer, print_settings_id=process, filament_settings_id=f'"{filament}"', binary_gcode='0')
        for k in ('compatible_printers', 'compatible_printers_condition', 'compatible_prints', 'compatible_prints_condition', 'renamed_from',
                  'default_print_profile', 'default_filament_profile'):
            c.pop(k, None)
        ini = self.work / 'all.ini'
        ini.write_text(''.join(f'{k} = {v}\n' for k, v in c.items()), encoding='utf-8')
        extra = ['--perimeters', wish['walls'], '--fill-density', f"{wish['infill']}%", '--layer-height', wish['layer']]
        extra += ['--support-material'] if wish['supports'] else []
        for name, f, to in files:
            r = run([self.app, '--load', ini, *extra, '-g', '-o', to, f])
            if r.returncode or not Path(to).exists():
                raise SystemExit(f'{name}: {(r.stderr or r.stdout).strip()[-500:]}')
            text = open(to, encoding='utf-8', errors='replace').read()
            t = re.search(r'estimated printing time \(normal mode\) = (.+)', text).group(1)
            g = re.search(r'filament used \[g\] = ([\d.]+)', text)
            s = sum(int(n) * dict(d=86400, h=3600, m=60, s=1)[u] for n, u in re.findall(r'(\d+)([dhms])', t))
            yield name, s, float(g.group(1)) if g else None


class Bambu(Slicer):
    """Bambu Studio, and older versions of OrcaSlicer, whose profiles are JSON files."""

    def load(self):
        if not hasattr(self, 'all'):
            self.all = {}
            for f in sorted(self.profiles.glob('*/**/*.json')):
                try:
                    j = json.load(open(f, encoding='utf-8'))
                except (ValueError, UnicodeDecodeError):
                    continue
                if isinstance(j, dict) and 'name' in j:
                    self.all[f.relative_to(self.profiles).parts[0], j.get('type'), j['name']] = j
        return self.all

    def flat(self, vendor, kind, name):
        j, out = self.load()[vendor, kind, name], {}
        if j.get('inherits'):
            out = self.flat(vendor, kind, j['inherits'])
        for i in j.get('include', []):
            k = self.all.get((vendor, kind, i)) or self.all.get((vendor, None, i)) or {}
            out |= {a: b for a, b in k.items() if a not in ('name', 'type', 'inherits', 'include', 'from', 'instantiation', 'setting_id')}
        return out | {a: b for a, b in j.items() if a not in ('inherits', 'include')}

    def usable(self, kind):
        return [(v, n) for (v, k, n), j in self.load().items() if k == kind and j.get('instantiation') == 'true']

    def vendor(self, kind, name):
        for v, n in self.usable(kind):
            if n == name:
                return v
        raise SystemExit(f'There is no {kind} preset called "{name}"')

    def printers(self):
        return [n for _, n in self.usable('machine')]

    def printer(self, name):
        return shape(self.flat(self.vendor('machine', name), 'machine', name))

    def filament(self, material, info):
        for v, n in self.usable('filament'):
            if n.split('@')[0].strip().lower() == f'generic {material}'.lower() and info['name'] in self.flat(v, 'filament', n).get('compatible_printers', []):
                return n
        raise SystemExit(f'No generic {material} for this printer. Pass the name of one with --filament')

    def slice(self, printer, process, filament, files, wish):
        paths = []
        for kind, name in (('machine', printer), ('process', process), ('filament', filament)):
            j = self.flat(self.vendor(kind, name), kind, name)
            j.pop('instantiation', None)
            if kind == 'process':
                j |= dict(wall_loops=str(wish['walls']), sparse_infill_density=f"{wish['infill']}%", layer_height=str(wish['layer']),
                          enable_support='1' if wish['supports'] else '0')
            paths.append(self.work / f'{kind}.json')
            json.dump(j | {'from': 'system', 'inherits': ''}, open(paths[-1], 'w'))
        for name, f, to in files:
            out = self.work / 'out'
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir()
            r = run([self.app, '--curr-bed-type', 'Textured PEI Plate', '--load-settings', f'{paths[0]};{paths[1]}', '--load-filaments', paths[2],
                     '--arrange', 1, '--orient', 0, '--slice', 0, '--outputdir', out, f])
            if not (out / 'result.json').exists():
                raise SystemExit(f'{name}: {(r.stderr or r.stdout).strip()[-500:]}')
            j = json.load(open(out / 'result.json'))
            if j.get('return_code') or not j.get('sliced_plates'):
                raise SystemExit(f"{name}: {j.get('error_string') or r.stdout[-400:]}")
            shutil.copy(next(out.glob('plate_1*.gcode')), to)
            plate = j['sliced_plates'][0]
            yield name, plate['main_predication'], sum(x['total_used_g'] for x in plate['filaments'])


class Orca(Bambu):
    """OrcaSlicer from 2.5 on keeps its presets in packed files. It reads them itself, from a data folder of our own."""

    def __init__(self, kind, app):
        super().__init__(kind, app)
        self.packed = not any(self.profiles.glob('*/machine/*.json'))
        if self.packed:
            self.data = self.work / 'data'
            (self.data / 'system').mkdir(parents=True)

    def names(self, vendor):
        """The names in a packed file: each is stored with its length in front."""
        raw = (self.profiles / f'{vendor}.opc').read_bytes()
        out = []
        for m in re.finditer(rb'([\x04-\x7f])\0{7}', raw):
            s = raw[m.end():m.end() + m.group(1)[0]]
            if len(s) == m.group(1)[0] and all(31 < c < 127 for c in s):
                out.append(s.decode())
        return list(dict.fromkeys(out))

    def printers(self):
        if not self.packed:
            return super().printers()
        return [n for f in sorted(self.profiles.glob('*.opc')) for n in self.names(f.stem) if '@' not in n and re.search(r'\d(\.\d+)? ?(mm )?nozzle$', n, re.I)]

    def vendor_of(self, printer):
        for f in sorted(self.profiles.glob('*.opc')):
            if printer.encode() in f.read_bytes() and printer in self.names(f.stem):
                return f.stem
        raise SystemExit(f'There is no printer preset called "{printer}"')

    def preset(self, kind, name, **more):
        """A preset of our own on top of the slicer's."""
        folder = self.data / 'user' / 'default' / kind
        folder.mkdir(parents=True, exist_ok=True)
        ids = dict(machine='printer_settings_id', process='print_settings_id', filament='filament_settings_id')
        mine = f'Zboard {kind}'
        j = {'type': kind, 'name': mine, 'from': 'User', 'inherits': name, 'version': '2.5.0.0', ids[kind]: [mine] if kind == 'filament' else mine} | more
        json.dump(j, open(folder / f'{mine}.json', 'w'))
        return folder / f'{mine}.json'

    def ready(self, printer):
        for v in {self.vendor_of(printer), 'OrcaFilamentLibrary'}:
            if (self.profiles / f'{v}.opc').exists() and not (self.data / 'system' / f'{v}.opc').exists():
                shutil.copy(self.profiles / f'{v}.opc', self.data / 'system')

    def printer(self, name):
        if not self.packed:
            return super().printer(name)
        self.ready(name)
        cube = self.work / 'cube.stl'
        cube.write_text(cube_stl())
        out = self.work / 'settings.json'
        r = run([self.app, '--datadir', self.data, '--load-settings', self.preset('machine', name), '--export-settings', out, cube])
        if not out.exists():
            raise SystemExit(f'OrcaSlicer could not read "{name}": {(r.stderr or r.stdout).strip()[-400:]}')
        return shape(json.load(open(out)))

    def filament(self, material, info):
        if not self.packed:
            return super().filament(material, info)
        have = self.names(self.vendor_of(info['name'])) + self.names('OrcaFilamentLibrary')
        # Presets carry the printer's short name after an @, as its usual filament and process do.
        tails = [x.split('@')[1].strip() for x in (info['filament'], info['process']) if '@' in x]
        for n in [f'Generic {material} @{x}' for x in tails] + [f'Generic {material} @System', f'Generic {material}']:
            if n in have:
                return n
        some = [n for n in have if material.lower() in n.lower()]
        raise SystemExit(f'No generic {material} for this printer. Pass one with --filament: {", ".join(some[:12])}')

    def slice(self, printer, process, filament, files, wish):
        if not self.packed:
            yield from super().slice(printer, process, filament, files, wish)
            return
        self.ready(printer)
        m = self.preset('machine', printer)
        p = self.preset('process', process, wall_loops=str(wish['walls']), sparse_infill_density=f"{wish['infill']}%", layer_height=str(wish['layer']),
                        enable_support='1' if wish['supports'] else '0')
        f = self.preset('filament', filament)
        for name, file, to in files:
            out = self.work / 'out'
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir()
            r = run([self.app, '--datadir', self.data, '--load-settings', f'{m};{p}', '--load-filaments', f, '--curr-bed-type', 'Textured PEI Plate',
                     '--arrange', 1, '--orient', 0, '--slice', 0, '--export-statistics', '--outputdir', out, file])
            stats = next(out.glob('*.statistics.json'), None)
            if not stats:
                raise SystemExit(f'{name}: {(r.stderr or r.stdout).strip()[-600:]}')
            shutil.copy(next(out.glob('*.gcode')), to)
            # It falls back to its defaults without a word when it can't read a preset.
            used = dict(re.findall(r'^; (wall_loops|filament_type|printer_model) = (.*)$', open(to, encoding='utf-8', errors='replace').read(), re.M))
            if used.get('wall_loops') != str(wish['walls']) or wish['material'].split()[0].upper() not in used.get('filament_type', '').upper():
                raise SystemExit(f'OrcaSlicer ignored the settings and used {used}')
            s = json.load(open(stats))['summary']
            yield name, s['time'], s['weight']


def shape(c):
    """The printer's numbers from a flattened machine preset."""
    def points(v):
        return [tuple(map(float, p.split('x'))) for p in (v if isinstance(v, list) else str(v).split(','))] if v else []

    def first(v):
        return v[0] if isinstance(v, list) else v
    pts = points(c['printable_area'])
    out = dict(bed=[round(max(p[0] for p in pts) - min(p[0] for p in pts), 1), round(max(p[1] for p in pts) - min(p[1] for p in pts), 1),
                    float(first(c.get('printable_height', 200)))],
               round=len(pts) > 8, nozzle=float(first(c.get('nozzle_diameter', [.4]))), process=first(c.get('default_print_profile', '')),
               filament=first(c.get('default_filament_profile', '')))
    no = [p for p in points(c.get('bed_exclude_area'))] if c.get('bed_exclude_area') not in (None, [], ['0x0'], '') else []
    if no:
        out['exclude'] = [min(p[0] for p in no), min(p[1] for p in no), max(p[0] for p in no), max(p[1] for p in no)]
    return out


def cube_stl(s=20):
    v = [(x, y, z) for x in (0, s) for y in (0, s) for z in (0, s)]
    f = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    return 'solid c\n' + ''.join('facet normal 0 0 0\nouter loop\n' + ''.join('vertex %g %g %g\n' % v[i] for i in t) + 'endloop\nendfacet\n' for t in f) + 'endsolid c\n'


def pick(a):
    have = find()
    if a.app:
        kind = a.slicer or next((k for k in ('orca', 'bambu', 'prusa') if k in a.app.lower()), None)
        if not kind:
            raise SystemExit('Say which one it is with --slicer orca|bambu|prusa')
    else:
        kind = a.slicer or next((k for k in ('orca', 'bambu', 'prusa') if k in have), None)
        if not kind or kind not in have:
            raise SystemExit('No OrcaSlicer, Bambu Studio or PrusaSlicer here' + (f' (found {NAMES["cura"]}, which this script does not drive)' if 'cura' in have else ''))
        a.app = have[kind]
    return dict(orca=Orca, bambu=Bambu, prusa=Prusa)[kind](kind, a.app)


def clock(s):
    return f'{int(s // 3600)} h {int(s % 3600 // 60):02} min'


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('do', choices=('find', 'printers', 'printer', 'slice'))
    p.add_argument('what', nargs='?')
    p.add_argument('--slicer', choices=('orca', 'bambu', 'prusa'))
    p.add_argument('--app')
    p.add_argument('--match', default='')
    p.add_argument('--printer')
    p.add_argument('--process', help="default: the printer's own")
    p.add_argument('--filament', help='default: the generic one for --material')
    p.add_argument('--material', default='PETG')
    p.add_argument('--walls', type=int, default=5)
    p.add_argument('--infill', type=int, default=20)
    p.add_argument('--layer', type=float, default=.2)
    p.add_argument('--supports', action='store_true')
    p.add_argument('--out', type=Path, help='default: print/ next to the assembly')
    a = p.parse_args()
    if a.do == 'find':
        have = find()
        print('\n'.join(f'{k:6} {NAMES[k]:13} {v}' for k, v in have.items()) or 'none')
        return
    s = pick(a)
    try:
        if a.do == 'printers':
            words = a.match.lower().split()
            names = [n for n in s.printers() if all(w in n.lower() for w in words)]
            print('\n'.join(names[:80]) + (f'\n... {len(names) - 80} more: narrow it with --match' if len(names) > 80 else '') if names else 'none')
            return
        name = a.printer or a.what
        if a.do == 'printer':
            print(json.dumps(dict(name=name, slicer=s.kind) | s.printer(name), indent=1))
            return
        if not a.printer:
            raise SystemExit('Say which printer with --printer')
        info = s.printer(a.printer) | dict(name=a.printer)
        process, filament = a.process or info['process'], a.filament or s.filament(a.material, info)
        data = json.load(open(a.what, encoding='utf-8'))
        out = a.out or Path(a.what).parent / 'print'
        out.mkdir(parents=True, exist_ok=True)
        parts = [q for q in data['parts'] if q['what'] == 'printed']
        files = [(q['name'], Path(a.what).parent / q['file'], out / (Path(q['file']).stem + '.gcode')) for q in parts]
        if data.get('test_piece'):
            files.append((TEST, Path(a.what).parent / data['test_piece'], out / 'Test_piece.gcode'))
        wish = dict(layer=a.layer, walls=a.walls, infill=a.infill, supports=a.supports, material=a.material)
        rows, known, test = [], {q['name']: q for q in parts}, {}
        for n, sec, g in s.slice(a.printer, process, filament, files, wish):
            if n not in known:                              # it comes before the others, and isn't part of the speaker
                test = dict(test=dict(seconds=round(sec), grams=round(g, 1) if g is not None else None))
                print(f'{n:<24}{clock(sec):>12}{g or 0:9.1f} g, before all the others', flush=True)
                continue
            q, k = known[n], known[n].get('count', 1)
            rows.append(dict(name=n, seconds=round(sec * k), grams=round(g * k, 1) if g is not None else None, count=k, size=q['size']))
            print(f'{n:<24}{clock(sec * k):>12}{(g or 0) * k:9.1f} g', flush=True)
        total = dict(seconds=sum(r['seconds'] for r in rows), grams=round(sum(r['grams'] or 0 for r in rows), 1))
        print(f"{'all':<24}{clock(total['seconds']):>12}{total['grams']:9.1f} g")
        json.dump(dict(model=stamp.model(Path(a.what).parent), slicer=NAMES[s.kind], printer=a.printer, process=process, filament=filament, **wish, parts=rows, total=total, **test),
                  open(Path(a.what).parent / 'prints.json', 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    finally:
        shutil.rmtree(s.work, ignore_errors=True)


if __name__ == '__main__':
    main()
