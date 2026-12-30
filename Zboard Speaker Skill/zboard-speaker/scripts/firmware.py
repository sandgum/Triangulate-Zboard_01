"""Custom firmware for a speaker on the Zboard_01: fetches the official source, tunes it to the speaker, checks it and compiles it for Z_UI.

    python firmware.py new PROJECT        # the official source in PROJECT/firmware, with bass protection and the speaker's own start values
    python firmware.py check PROJECT      # does Z_UI still work with it? Runs the firmware's logic here. Needs a C compiler (cc)
    python firmware.py setup              # the board's compiler, ESP-IDF. Once per computer: a few minutes and about 3 GB
    python firmware.py build PROJECT      # check, compile, look at the image, then PROJECT/<name>-<version>.bin and firmware.json

The values come from acoustics.json ("custom") and project.json (name, mode). What the firmware can do beyond the official one goes in
project.json as "firmware": [{"name": ..., "where": "Mode card", "what": ...}], and from there into the guide. Needs git and Python 3.10 or later.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / 'assets' / 'firmware'
SOURCE = json.loads((ASSETS / 'source.json').read_text())
IDF_REPO = 'https://github.com/espressif/esp-idf.git'
IDF_COMMIT = '2ef4b3a9efb42740056f535aa2ff3312f8434c38'     # the only one that the firmware has been tested with
IDF_VERSION = '6.3'
IDF_PARTS = ('bootloader/subproject/components/micro-ecc/micro-ecc spiffs/spiffs mbedtls/mbedtls lwip/lwip protobuf-c/protobuf-c '
             'unity/unity cmock/CMock esp_wifi/lib esp_phy/lib heap/tlsf esp_coex/lib bt/controller/lib_esp32s31/esp32s31-bt-lib '
             'bt/esp_ble_mesh/lib/lib bt/esp_ble_audio/lib/lib').split()      # what an ESP32-S31 with Bluetooth needs of its submodules
IDF_TOOLS = ('riscv32-esp-elf', 'cmake', 'ninja', 'esp-rom-elfs')
NEEDS_GB = 4                            # while it installs
CHIP = 32                               # ESP32-S31 in an image's header
SLOT = 0x7f0000                         # partitions.csv: the room for one firmware
ROM = range(0x2f800000, 0x2f900000)     # the chip's own functions
SERVICE = bytes.fromhex('01005e2d0a0b219e3b4c1d7a')     # the middle of every UUID in ble.c, back to front
FIXED = {
    'partitions.csv': 'the board has no other room for a firmware, and an update over Bluetooth never changes the partitions',
    'main/ota.c': 'it is the only way to install the next firmware without wires',
    'main/version.h': 'the board and the app compare versions with it'}
CORE_TEST = 'tests/core.c main/buttons.c main/chime.c main/dsp.c main/gate.c main/lights.c main/limit.c main/separator.c'.split()
MARK = '// Written by scripts/firmware.py'
NAMELESS = 'Zboard'                                     # without a project.json
ASK = 'If your commands run in a sandbox, ask the user to let this one run outside of it, with internet access'


def stop(why):
    sys.exit(f'firmware.py: {why}')


def load(path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (FileNotFoundError, PermissionError):            # not there, or hidden by a sandbox
        return {}


def slug(name):
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') or 'speaker'


def blob(data):
    """The checksum that git gives a file."""
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def tools_folder(given, project):
    """--tools or $ZBOARD_TOOLS. Without them a .zboard folder in the project or above it, or the one for the whole computer: the first with a compiler."""
    given = given or os.environ.get('ZBOARD_TOOLS')
    beside = [p / '.zboard' for p in (project, *project.parents) if (p / '.zboard').is_dir() and ' ' not in str(p)]
    usual = Path(os.environ.get('LOCALAPPDATA', 'C:/')) / 'zboard' if os.name == 'nt' else Path.home() / '.cache' / 'zboard'
    places = [Path(given)] if given else [*beside, usual]
    folder = next((p for p in places if load(p / 'ready.json')), places[0]).expanduser().resolve()
    if ' ' in str(folder):
        stop(f'ESP-IDF cannot work in a path with spaces, and {folder} has one. Pass --tools with another folder')
    return folder


def certificates(env):
    # Python from python.org on a Mac has no certificates of its own until its installer's script has run.
    if sys.platform == 'darwin' and 'SSL_CERT_FILE' not in env and Path('/etc/ssl/cert.pem').exists():
        env['SSL_CERT_FILE'] = '/etc/ssl/cert.pem'
    return env


def fetch(repo, commit, path, want):
    url = f'https://raw.githubusercontent.com/{repo}/{commit}/{urllib.request.quote(path)}'
    certificates(os.environ)
    for go in range(3):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                data = r.read()
            break
        except OSError as e:
            if go == 2:
                stop(f'could not fetch {url} ({e}). It needs raw.githubusercontent.com. {ASK}')
            time.sleep(1 + go)
    if blob(data) != want:
        stop(f'{url} is not the file it should be')
    return data


def cjson(firmware):
    """The JSON library that the firmware uses, for the checks on this computer. It stays with the project, so that they need no internet."""
    folder, pin = firmware / 'tests' / 'cjson', SOURCE['cjson']
    folder.mkdir(parents=True, exist_ok=True)
    for name, want in pin['files'].items():
        if not (folder / name).exists() or blob((folder / name).read_bytes()) != want:
            (folder / name).write_bytes(fetch(pin['repo'], pin['commit'], name, want))
    return folder


def apply(patch, folder):
    """A unified diff onto the files in a folder. Git's own `apply` leaves files out without a word inside another repository."""
    target, lines, at = None, [], 0
    done = {}
    for line in patch.splitlines() + ['--- end']:
        if line.startswith(('--- ', 'diff ')):
            if target:
                done[target] = lines
            target = None
        elif line.startswith('+++ '):
            target = line[4:].split('\t')[0].split('/', 1)[1]
            lines, shift = (folder / target).read_text(encoding='utf-8').split('\n'), 0
        elif line.startswith('@@') and target:
            old, new = re.match(r'@@ -(\d+)(?:,\d+)? \+(\d+)', line).groups()
            at = int(new) - 1
        elif target and line[:1] in ('+', '-', ' '):
            if line[0] == '+':
                lines.insert(at, line[1:])
                at += 1
            elif at >= len(lines) or lines[at] != line[1:]:
                stop(f'speaker.patch does not fit {target} at line {at + 1}: the source is not firmware {SOURCE["version"]}')
            elif line[0] == '-':
                del lines[at]
            else:
                at += 1
    for name, lines in done.items():
        (folder / name).write_text('\n'.join(lines), encoding='utf-8', newline='\n')
    return sorted(done)


def official(folder, given=None):
    """The official source, each file held against its checksum."""
    if given and not (Path(given) / 'CMakeLists.txt').exists():
        stop(f"{given} isn't the repository's 'Zboard_01 Firmware' folder")
    if given:
        got = {name: (Path(given) / name).read_bytes().replace(b'\r\n', b'\n') for name in SOURCE['files']}
        for name, want in SOURCE['files'].items():
            if blob(got[name]) != want:
                stop(f"{Path(given) / name} is not the one in {SOURCE['commit'][:7]}")
    else:
        def get(name):
            return fetch(SOURCE['repo'], SOURCE['commit'], f"{SOURCE['folder']}/{name}", SOURCE['files'][name])
        first, *others = SOURCE['files']
        got = {first: get(first)}                           # alone, so that a missing connection shows at once
        with ThreadPoolExecutor(8) as pool:
            got |= dict(zip(others, pool.map(get, others)))
    for name, data in got.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)


def new(project, given):
    folder = project / 'firmware'
    if (folder / 'main').exists():
        stop(f'{folder} already has a firmware. Edit it there, or delete the folder to start again from the official one')
    print(f"Fetching firmware {SOURCE['version']}, {len(SOURCE['files'])} files")
    official(folder, given)
    for name in apply((ASSETS / 'speaker.patch').read_text(encoding='utf-8'), folder):
        print(f'  changed  {name}')
    if not given:
        cjson(folder)
    tune(project)
    print(f'{folder} is ready. Next: python firmware.py build {project}')


def tune(project):
    """main/speaker.h: what this speaker needs at its first start."""
    path = project / 'firmware' / 'main' / 'speaker.h'
    if path.exists() and not path.read_text(encoding='utf-8').startswith(MARK):
        return print('  main/speaker.h was edited by hand, so it stays as it is')
    plan, sound = load(project / 'project.json'), load(project / 'acoustics.json')
    name, mode = plan.get('name', NAMELESS), plan.get('mode', 'stereo')
    own = sound.get('custom') or sound.get('settings')
    if not own and plan.get('box'):
        stop(f'{project / "acoustics.json"} has no values for the speaker. Run acoustics.py design first')
    if not own:
        path.write_text(f"""{MARK}: there is no acoustics.json, so this firmware is for no speaker in particular.
#pragma once
#define SPEAKER_ID "" // empty: the board keeps the EQ, levels and outputs that it has
#define SPEAKER_OUTPUT STEREO
#define SPEAKER_EQ {{0, 0, 0, 0, 0}}
#define SPEAKER_LEVELS {{0, 0}}
#define SPEAKER_CROSSOVER 3000
#define BASS_GUARD {{0}} // no bass protection: without a box there is nothing to work it out from
""", encoding='utf-8', newline='\n')
        return print('  no acoustics.json: made for no speaker in particular. The board keeps its settings, and there is no bass protection')
    eq, levels, guard, xo = own['eq'], own['drv'], own.get('guard') or [0], own.get('xo', 3000)
    if len(eq) != 5 or any(v != int(v) or v % 2 or abs(v) > 24 for v in eq):
        stop(f'the EQ is {eq}. It takes five even numbers from -24 to 24')
    if len(levels) != 2 or any(v != int(v) or not -30 <= v <= 0 for v in levels):
        stop(f'the levels are {levels}. They go from -30 to 0 dB')
    if mode == 'twoway' and not own.get('xo'):
        stop('a two-way speaker needs its crossover ("xo") in acoustics.json. Run acoustics.py design with --tweeter')
    if not 1000 <= xo <= 8000 or len(guard) > 24 or any(not 0 <= v <= 200 for v in guard):
        stop(f'the crossover {xo} Hz or the bass protection {guard} is out of range')
    values = f"""#define SPEAKER_OUTPUT {dict(stereo='STEREO', mono='MONO', twoway='TWO_WAY')[mode]}
#define SPEAKER_EQ {{{', '.join(str(int(v)) for v in eq)}}} // dB at 60, 250, 1000, 4000 and 12000 Hz, in steps of 2
#define SPEAKER_LEVELS {{{', '.join(str(int(v)) for v in levels)}}} // dB for speakers A and B, 0 to -30
#define SPEAKER_CROSSOVER {int(xo)} // Hz, for TWO_WAY
// The bass protection's low-cut in Hz, at full output and for every 3 dB under it. {{0}} for a speaker without one.
#define BASS_GUARD {{{', '.join(str(int(v)) for v in guard)}}}
"""
    ident = slug(name)[:14] + '-' + hashlib.sha1(values.encode()).hexdigest()[:8]
    path.write_text(f"""{MARK} from acoustics.json and project.json, with every build. Take this line out to edit it by hand.
// What {name} needs. The board takes it over the first time that it starts with another SPEAKER_ID than before.
#pragma once
#define SPEAKER_ID "{ident}" // up to 23 letters
{values}""", encoding='utf-8', newline='\n')
    print(f"  tuned to {name}: {mode}, EQ {eq}, levels {levels} dB" + (f', crossover {xo} Hz' if mode == 'twoway' else '') +
          (f', low-cut up to {max(guard)} Hz' if any(guard) else ', no low-cut'))


def made_for(project):
    """The numbers of acoustics.json that are in the firmware, for make_pdf.py. None if there are none, or if they were set by hand."""
    speaker = project / 'firmware' / 'main' / 'speaker.h'
    if not (project / 'acoustics.json').exists() or not speaker.read_text(encoding='utf-8').startswith(MARK):
        return None
    sound = load(project / 'acoustics.json')
    return dict(mode=load(project / 'project.json').get('mode', 'stereo'), **(sound.get('custom') or sound.get('settings') or {}))


def rules(folder):
    """What Z_UI and the board's updates rely on, as far as the source shows it."""
    wrong, notes = [], []
    text = {name: (folder / name).read_text(encoding='utf-8') for name in ('CMakeLists.txt', 'main/CMakeLists.txt', 'main/main.c', 'main/ble.c', 'sdkconfig.defaults')
            if (folder / name).exists()}
    if len(text) < 5:
        return [f'{folder} is not a whole firmware. Run firmware.py new'], notes
    for name, why in FIXED.items():
        if not (folder / name).exists() or blob((folder / name).read_bytes()) != SOURCE['files'][name]:
            wrong.append(f'{name} was changed: {why}')
    if not re.search(r'^\s*project\(zboard_01\)', text['CMakeLists.txt'], re.M):
        wrong.append('the project has to be called zboard_01, or the board refuses the update')
    table = re.search(r'#define UUID\(n\).*?attrs\[COUNT\] = \{.*?\n\};', text['main/ble.c'], re.S)
    if not table or hashlib.sha1(re.sub(r'\s+', '', table[0]).encode()).hexdigest() != SOURCE['gatt']:
        wrong.append('the Bluetooth service or its characteristics in main/ble.c were changed. Phones remember them, and Z_UI looks for exactly these')
    elif blob(text['main/ble.c'].encode()) not in (SOURCE['files']['main/ble.c'], SOURCE['patched']['main/ble.c']):
        notes.append('main/ble.c was changed. The checks here do not run it: read the change again, and try it with a phone')
    if 'esp_ota_mark_app_valid_cancel_rollback' not in text['main/main.c']:
        wrong.append('main/main.c no longer confirms an update, so the board would return to the old firmware each time')
    official = set((ASSETS / 'sdkconfig.txt').read_text().split())
    gone = official - set(re.findall(r'^CONFIG_\S+', text['sdkconfig.defaults'], re.M))
    if gone:
        wrong.append('sdkconfig.defaults has lost ' + ', '.join(sorted(gone)))
    return wrong, notes


def compiler():
    return next((c for c in (os.environ.get('CC'), 'cc', 'clang', 'gcc') if c and shutil.which(c)), None)


def run(cmd, cwd=None, env=None, log=None, seconds=None):
    """Runs a command. Returns whether it worked, and what it said."""
    try:
        r = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=seconds)
    except subprocess.TimeoutExpired as e:
        return False, (e.stdout or b'').decode(errors='replace') + f'\nstopped after {seconds} s'
    out = r.stdout.decode(errors='replace')
    if log:
        with open(log, 'a', encoding='utf-8') as f:
            f.write(f"\n$ {' '.join(map(str, cmd))}\n{out}")
    return r.returncode == 0, out


def desktop(folder):
    """Runs the firmware's sound, buttons and app commands on this computer. Returns what failed, or None without a compiler."""
    cc = compiler()
    if not cc:
        return None
    json_folder, own = cjson(folder), folder / 'tests' / 'custom.c'
    work, bad = Path(tempfile.mkdtemp(prefix='zboard-check-')), []
    (work / 'idf').mkdir()
    flags = [cc, '-std=gnu11', '-O2', '-w', '-I', folder / 'main']
    ok, out = run([*flags, *CORE_TEST, '-lm', '-o', work / 'core'], cwd=folder, seconds=120)
    if ok:
        ok, out = run([work / 'core'], seconds=120)
    if not ok:
        bad.append('tests/core.c: ' + ' | '.join(l for l in out.splitlines() if re.search('error|ssert', l))[:600])
    # main.c against stand-ins for ESP-IDF. Whatever header of ESP-IDF it asks for is the same one here.
    ours = {p.name for p in (folder / 'main').rglob('*.h')} | {'cJSON.h'}
    for name in set(re.findall(r'#include [<"]([\w./-]+\.h)[">]', ''.join(p.read_text(encoding='utf-8') for p in (folder / 'main').glob('*.[ch]')))):
        if Path(name).name not in ours and re.match(r'(esp_|driver/|freertos/|nvs|hal/|soc/)', name):
            (work / 'idf' / name).parent.mkdir(parents=True, exist_ok=True)
            (work / 'idf' / name).write_text('#include "desktop.h"\n')
    buffer = re.search(r'char latest\[(\d+)\]', (folder / 'main' / 'ble.c').read_text(encoding='utf-8'))
    # dsp.c is there for dsp_boost(), and with it the separator that it links to.
    parts = [ASSETS / 'protocol.c', *(folder / 'main' / f for f in ('main.c', 'buttons.c', 'dsp.c', 'separator.c')), json_folder / 'cJSON.c']
    flags += ['-I', work / 'idf', '-I', ASSETS, '-I', folder / 'tests', '-I', json_folder, '-pthread',
              f'-DBLE_BUFFER={buffer[1] if buffer else 2048}', '-DPROJECT="zboard_01"']
    if own.exists():
        parts, flags = parts + [own], flags + ['-DCUSTOM']
    ok, out = run([*flags, *parts, '-lm', '-o', work / 'protocol'], seconds=120)
    if not ok:
        missing = sorted(set(re.findall(r'"_(\w+)", referenced|undefined reference to [`\'](\w+)', out)))
        hint = ' '.join(a or b for a, b in missing)
        bad.append('main.c does not build for the check here. ' + (f'Add stand-ins for {hint} in firmware/tests/ (firmware.md, "Give it a test")' if hint else
                   ' | '.join(l for l in out.splitlines() if 'error' in l)[:600]))
    else:
        for how in (['first', work / 'flash'], ['again', work / 'flash'], ['stuck']):
            ok, out = run([work / 'protocol', *how], seconds=60)
            faults = [l[6:] for l in out.splitlines() if l.startswith('FAIL')]
            bad += faults or ([] if ok else [f"the check '{how[0]}' crashed: {out.strip()[-300:]}"])
            print('  ' + (out.strip().splitlines() or ['?'])[-1])
            if bad:
                break                   # the runs after it would only repeat it
    shutil.rmtree(work, ignore_errors=True)
    return bad


def check(project):
    folder = project / 'firmware'
    wrong, notes = rules(folder)
    # A check that doesn't run has to say so.
    wrong += [f'tests/{name} belongs in {folder / "tests"}. Where it is now, nothing runs it' for name in ('custom.c', 'desktop_extra.h')
              if (project / 'tests' / name).exists()]
    if not wrong and not (folder / 'tests' / 'custom.c').exists():
        if blob((folder / 'main/main.c').read_text(encoding='utf-8').encode()) not in (SOURCE['files']['main/main.c'], SOURCE['patched']['main/main.c']):
            notes.append('main/main.c was changed, and there is no firmware/tests/custom.c, so nothing here tries what is new (firmware.md, "Give it a test")')
    if not wrong:
        faults = desktop(folder)
        if faults is None:
            notes.append('there is no C compiler here (cc, clang or gcc), so the firmware\'s logic was not run. '
                         'On a Mac, xcode-select --install brings one; on Debian or Ubuntu, build-essential')
        else:
            wrong += faults
    for n in notes:
        print(f'  note   {n}')
    for w in wrong:
        print(f'  WRONG  {w}')
    if wrong:
        stop("this firmware isn't ready for the board. Fix what is WRONG above and run it again")
    print('  The source still speaks Z_UI\'s protocol and can be updated over Bluetooth')
    return notes


def environment(tools):
    """What ESP-IDF needs to be told, without its export script: that one insists on tools for debugging too."""
    idf, home = tools / 'esp-idf', tools / 'espressif'
    windows = os.name == 'nt'

    def newest(pattern):
        found = sorted(home.glob(pattern))
        return found[-1] if found else stop(f'{home} is incomplete ({pattern}). Run firmware.py setup again')
    python = newest(f'python_env/idf{IDF_VERSION}_py*_env')
    binaries = python / ('Scripts' if windows else 'bin')
    path = [newest('tools/riscv32-esp-elf/*/riscv32-esp-elf/bin'),
            newest('tools/cmake/*/CMake.app/Contents/bin' if sys.platform == 'darwin' else 'tools/cmake/**/bin'), newest('tools/ninja/*'), binaries]
    env = {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONHOME', 'MAKEFLAGS', 'CC', 'CXX', 'CFLAGS')}
    env |= dict(PATH=os.pathsep.join(map(str, path)) + os.pathsep + env.get('PATH', ''), IDF_PATH=str(idf), IDF_TOOLS_PATH=str(home),
                IDF_PYTHON_ENV_PATH=str(python), ESP_IDF_VERSION=IDF_VERSION, ESP_ROM_ELF_DIR=str(newest('tools/esp-rom-elfs/*')) + os.sep,
                IDF_SKIP_CHECK_SUBMODULES='1', IDF_COMPONENT_CACHE_PATH=str(tools / 'components'), IDF_CCACHE_ENABLE='0')
    return certificates(env), str(binaries / ('python.exe' if windows else 'python'))


def setup(tools):
    ready = tools / 'ready.json'
    have = load(ready)
    if have.get('commit') == IDF_COMMIT and have.get('libraries') == SOURCE['commit']:
        return print(f'The compiler is already in {tools}')
    if not shutil.which('git'):
        stop('it needs git (git-scm.com)')
    if sys.version_info < (3, 10):
        stop(f'ESP-IDF {IDF_VERSION} needs Python 3.10 or later, and this is {sys.version.split()[0]}')
    try:
        tools.mkdir(parents=True, exist_ok=True)
        tempfile.TemporaryFile(dir=tools).close()
    except OSError:
        stop(f"{tools} can't be written to. {ASK}, or pass --tools with another folder")
    if have.get('commit') == IDF_COMMIT:
        return libraries(tools, ready)
    free = shutil.disk_usage(tools).free / 1e9
    if free < NEEDS_GB:
        stop(f'it needs {NEEDS_GB} GB, and there are {free:.1f} GB free at {tools}. Free some, or pass --tools with a folder on another disk')
    idf, log, began = tools / 'esp-idf', tools / 'setup.log', time.time()
    env = certificates(dict(os.environ, IDF_PATH=str(idf), IDF_TOOLS_PATH=str(tools / 'espressif'), PIP_CACHE_DIR=str(tools / 'pip'),
                            GIT_TERMINAL_PROMPT='0', PYTHONNOUSERSITE='1'))
    env.pop('PYTHONPATH', None)
    log.write_text('')

    def step(what, cmd, tries=2, **more):
        print(f'  {what}', flush=True)
        for go in range(tries):
            ok, out = run(cmd, env=env | (more if go else {}), log=log, cwd=idf if idf.exists() else None)
            if ok:
                return
            time.sleep(2)
        lines = [l for l in out.splitlines() if re.search('(?i)error|fatal|denied|could not|unable', l)] or out.splitlines()
        stop(f'{what} did not work: ' + ' | '.join(lines[-4:])[:700] + f'\nThe whole story is in {log}. The hosts it needs are in firmware.md. {ASK}')

    print(f'Installing ESP-IDF {IDF_VERSION} at {IDF_COMMIT[:8]} into {tools}. It takes a few minutes')
    idf.mkdir(exist_ok=True)
    if not (idf / '.git' / 'config').exists():
        step('a folder for it', ['git', 'init', '-q', '.'])
    # Some of its libraries have addresses relative to this one.
    step('where it comes from', ['git', 'config', 'remote.origin.url', IDF_REPO])
    step('its source, 130 MB', ['git', 'fetch', '-q', '--depth', '1', 'origin', IDF_COMMIT])
    step('unpacking it', ['git', 'checkout', '-q', '--force', 'FETCH_HEAD'])
    step('its libraries', ['git', 'submodule', 'update', '--init', '--depth', '1', '--jobs', '8', *(f'components/{p}' for p in IDF_PARTS)])
    tool = [sys.executable, idf / 'tools' / 'idf_tools.py', '--non-interactive']
    step('the compiler for the ESP32-S31', [*tool, 'install', '--targets', 'esp32s31', *IDF_TOOLS])
    # In some sandboxes pip cannot use the system's certificate store. The second try takes the file instead.
    step('its Python packages', [*tool, 'install-python-env'], PIP_CERT=env.get('SSL_CERT_FILE', ''), PIP_USE_DEPRECATED='legacy-certs')
    environment(tools)
    shutil.rmtree(tools / 'espressif' / 'dist', ignore_errors=True)
    shutil.rmtree(tools / 'pip', ignore_errors=True)
    ready.write_text(json.dumps(dict(commit=IDF_COMMIT)))
    libraries(tools, ready)
    print(f'Done in {(time.time() - began) / 60:.1f} minutes. Everything that a firmware needs is here now, so builds work without the internet')


def libraries(tools, ready):
    """cJSON, led_strip and TinyUSB, as the official firmware pins them. A first try with it brings them into the cache."""
    print('  the libraries of the firmware', flush=True)
    env, python = environment(tools)
    with tempfile.TemporaryDirectory(dir=tools) as t:
        official(Path(t) / 'firmware')
        ok, out = configure(Path(t) / 'firmware', tools, env, python, tools / 'setup.log')
    if not ok:
        stop(f"the firmware's libraries could not be fetched: {' | '.join([l for l in out.splitlines() if 'rror' in l][-4:])[:600]}\n"
             f"The whole story is in {tools / 'setup.log'}. The hosts it needs are in firmware.md. {ASK}")
    ready.write_text(json.dumps(dict(commit=IDF_COMMIT, libraries=SOURCE['commit'], date=str(datetime.date.today()))))


def offline(out):
    return re.search(r'ERROR:\s+Cannot\s+establish\s+a\s+connection', out)


def stand_ins(folder, env, python):
    """A place for small replacements of Python modules that ask the system what a sandbox may refuse to tell."""
    folder = folder / 'stand-ins'
    folder.mkdir(exist_ok=True)
    # ESP-IDF looks for CMake among all processes, to name a file after it. On a Mac and on Linux that is its parent, which it takes if there is no list.
    if os.name != 'nt' and not run([python, '-c', 'import psutil; psutil.Process().parent()'], env=env)[0]:
        (folder / 'psutil.py').write_text('class Process:\n    def parent(self):\n        return None\n')
    env['PYTHONPATH'] = str(folder)
    return folder


def configure(work, tools, env, python, log):
    """ESP-IDF's first step in a folder. It fetches the libraries, or takes them from the cache."""
    truststore = stand_ins(work.parent, env, python) / 'truststore.py'
    for _ in range(2):
        shutil.rmtree(work / 'build', ignore_errors=True)       # ESP-IDF refuses to clear a half-made one
        (work / 'sdkconfig').unlink(missing_ok=True)
        ok, out = run([python, tools / 'esp-idf' / 'tools' / 'idf.py', '--preview', 'set-target', 'esp32s31'], cwd=work, env=env, log=log)
        if ok or not offline(out) or truststore.exists():
            break
        # Its downloader lets the system judge certificates, which some sandboxes don't allow. Without `truststore` it
        # judges them itself, by the list that comes with it.
        truststore.write_text('raise ImportError("the system store is out of reach here")\n')
    return ok, out


def sync(source, work):
    """Copies what changed, so that a second build only compiles that."""
    keep = set()
    for path in source.rglob('*'):
        name = path.relative_to(source)
        if path.is_dir() or name.parts[0] in ('build', 'managed_components') or path.name.startswith('.smbdelete') or name.name == 'sdkconfig':
            continue
        keep.add(name)
        to, data = work / name, path.read_bytes()
        if not to.exists() or to.read_bytes() != data:
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_bytes(data)
    for path in [p for part in ('main', 'tests') for p in (work / part).rglob('*')]:
        if path.is_file() and path.relative_to(work) not in keep:
            path.unlink()


def workshop(tools, folder, name):
    """Where a build runs: a copy, because ESP-IDF can't have a space in the path. A sandbox may show the tools and still not let us write there."""
    name = f'{slug(name)[:20]}-{hashlib.sha1(str(folder).encode()).hexdigest()[:6]}'
    for place in (tools / 'work', Path(tempfile.gettempdir()).resolve() / 'zboard-work'):
        try:
            (place / name).mkdir(parents=True, exist_ok=True)
            tempfile.TemporaryFile(dir=place / name).close()
            return place / name
        except OSError:
            continue
    stop(f'neither {tools} nor the folder for temporary files can be written to. {ASK}')


def look(image, elf, objects, env, version):
    """Everything about a finished image that the board and Z_UI will check, and a trap that only shows on the board."""
    d, wrong = image.read_bytes(), []
    if d[:1] != b'\xe9' or struct.unpack('<H', d[12:14])[0] != CHIP:
        wrong.append('it is not an image for the ESP32-S31')
    if not 256 <= len(d) <= SLOT:
        wrong.append(f'{len(d)} bytes do not fit the board\'s slot of {SLOT}')
    if d[23] != 1 or hashlib.sha256(d[:-32]).digest() != d[-32:]:
        wrong.append('its checksum is wrong')
    said = d[48:80].split(b'\0')[0].decode(errors='replace'), d[80:112].split(b'\0')[0].decode(errors='replace')
    if said != (version, 'zboard_01'):
        wrong.append(f'it calls itself {said}')
    if d.count(SERVICE) < 4:
        wrong.append('the Bluetooth service that Z_UI looks for is not in it')
    # A name that the chip's ROM uses as well wins over ours without a word: the call then lands in the ROM.
    nm = shutil.which('riscv32-esp-elf-nm', path=env['PATH'])
    ours = set(re.findall(r'^[0-9a-f]+ T (\w+)$', run([nm, '--defined-only', objects])[1], re.M))
    taken = [n for a, n in re.findall(r'^([0-9a-f]+) \w (\w+)$', run([nm, elf])[1], re.M) if n in ours and int(a, 16) in ROM]
    if not ours:
        wrong.append('its functions could not be read')
    if taken:
        wrong.append(f"the chip's ROM has its own {', '.join(taken)}. Give yours another name, or the ROM's is called")
    return wrong


def build(project, tools, first_setup):
    folder = project / 'firmware'
    if not (folder / 'main').exists():
        stop(f'{folder} has no firmware yet. Run firmware.py new first')
    tune(project)
    notes = check(project)
    if load(tools / 'ready.json').get('commit') != IDF_COMMIT:
        if not first_setup:
            stop(f'the source is fine, but there is no compiler in {tools}. Run firmware.py setup, or build with --setup. '
                 'If it is there, your sandbox hides it: allow it to read that folder')
        setup(tools)
    plan, before, today = load(project / 'project.json'), load(project / 'firmware.json'), datetime.date.today()
    name = plan.get('name', NAMELESS)
    # Z_UI offers any official release with a higher number than the board's. No official one will reach a year.
    stem = f'{today.year}.{today.month:02d}{today.day:02d}.'
    count = int(re.match(r'\d+', before['version'][len(stem):])[0]) + 1 if before.get('version', '').startswith(stem) else 1
    version = f'{stem}{count}-{slug(name)}'[:31].rstrip('-')

    env, python = environment(tools)
    work = workshop(tools, folder, name)
    defaults = (work / 'sdkconfig.defaults').read_bytes() if (work / 'sdkconfig.defaults').exists() else b''
    sync(folder, work)
    listed = work / 'CMakeLists.txt'
    listed.write_text(re.sub(r'set\(PROJECT_VER "[^"]*"\)', f'set(PROJECT_VER "{version}")', listed.read_text(encoding='utf-8')), encoding='utf-8')
    if version not in listed.read_text(encoding='utf-8'):
        stop('CMakeLists.txt has no line set(PROJECT_VER "...") for the version')
    log, began = work / 'build.log', time.time()
    log.write_text('')
    print(f'Compiling {version}', flush=True)
    ok = True
    if defaults != (work / 'sdkconfig.defaults').read_bytes() or not (work / 'build' / 'build.ninja').exists():
        ok, out = configure(work, tools, env, python, log)
    else:
        stand_ins(work.parent, env, python)
    if ok:
        ok, out = run([python, tools / 'esp-idf' / 'tools' / 'idf.py', '--preview', 'build'], cwd=work, env=env, log=log)
    if not ok:
        if offline(out):
            stop(f'it could not fetch cJSON, led_strip and TinyUSB from components.espressif.com and components-file.espressif.com. {ASK}')
        lines = [l for l in out.splitlines() if re.search(r'error:|undefined reference|multiple definition|FAILED|CMake Error|fatal|overflow', l)
                 and 'xcrun_db' not in l]              # a sandboxed Mac's git grumbles about its cache
        print('\n'.join((lines or out.splitlines())[-25:]))
        stop(f'it does not compile. The whole log is in {log}')
    warnings = sorted({l.split('/main/')[-1] for l in out.splitlines() if 'warning:' in l and f'{work.name}/main/' in l})
    for w in warnings[:10]:
        print(f'  warning  {w}')
    image = work / 'build' / 'zboard_01.bin'
    wrong = look(image, work / 'build' / 'zboard_01.elf', work / 'build' / 'esp-idf' / 'main' / 'libmain.a', env, version)
    if wrong:
        stop('it compiles, but ' + '; '.join(wrong))
    data = image.read_bytes()
    for old in project.glob(f'{slug(name)}-20*.bin'):       # only the newest one is worth installing
        old.unlink()
    to = project / f'{version_file(version, name)}.bin'
    to.write_bytes(data)
    changes = list(plan.get('firmware', []))
    speaker = (folder / 'main' / 'speaker.h').read_text(encoding='utf-8')
    if '#define BASS_GUARD {0}' not in speaker and '"Bass protection"' in (folder / 'main' / 'main.c').read_text(encoding='utf-8'):
        changes.insert(0, dict(name='Bass protection', where='Mode card', what='Holds back the deepest bass as you turn it up, so that the cones never '
                               'go further than they can. Quiet music keeps all of its bass.'))
    if '#define SPEAKER_ID ""' not in speaker and 'tune_speaker()' in (folder / 'main' / 'main.c').read_text(encoding='utf-8'):
        changes.append(dict(name='Set up for this speaker', where='First start', what=f'Sets the speaker levels, the EQ and the outputs for {name}. After that they are yours to change.'))
    (project / 'firmware.json').write_text(json.dumps(dict(
        version=version, file=to.name, size=len(data), sha256=hashlib.sha256(data).hexdigest(), date=str(today),
        based_on=dict(version=SOURCE['version'], repo=SOURCE['repo'], commit=SOURCE['commit']), checked=not any('not run' in n for n in notes),
        made_for=made_for(project),
        changes=changes), indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'{to}\n  {len(data) / 1e6:.2f} MB of {SLOT / 1e6:.2f} MB, compiled in {time.time() - began:.0f} s and checked. '
          'Install it with Z_UI: Mode card, Board, the dots, "Choose a file"')


def version_file(version, name):
    """What the file is called on the phone: the speaker first, so that it is easy to find."""
    return f"{slug(name)}-{version.split('-')[0]}"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('do', choices=('new', 'check', 'setup', 'build'))
    p.add_argument('project', nargs='?', type=Path)
    p.add_argument('--tools', help='where the compiler lives: 3 GB, no spaces in the path (default: $ZBOARD_TOOLS, a .zboard folder in the '
                                   'project or above it, or ~/.cache/zboard)')
    p.add_argument('--setup', action='store_true', help='with build: install the compiler first if it is missing')
    p.add_argument('--from', dest='given', help="with new: a local copy of the repository's 'Zboard_01 Firmware' folder, instead of GitHub")
    a = p.parse_args()
    if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    tools = tools_folder(a.tools, (a.project or Path()).resolve())
    if a.do == 'setup':
        return setup(tools)
    if not a.project or not a.project.is_dir():
        stop('which project? Give the folder of the speaker, or an empty one for a firmware alone')
    project = a.project.resolve()
    if a.do == 'new':
        new(project, a.given)
    elif a.do == 'check':
        tune(project)
        check(project)
    else:
        build(project, tools, a.setup)


if __name__ == '__main__':
    main()
