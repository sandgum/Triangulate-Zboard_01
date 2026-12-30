"""Moves the skill to a newer firmware: a commit of this repository that is already on GitHub.

    python3 update_firmware.py            # the newest commit of main on this computer
    python3 update_firmware.py 9d19c85

Writes assets/firmware/source.json (which files, with their checksums) and speaker.patch (speaker_patch.py's changes to them).
If a change no longer fits, it says which one: correct it in speaker_patch.py. Afterwards make a firmware with
scripts/firmware.py new, check and build, and look through references/ble-protocol.md, gpio.md and firmware.md for what is new.
"""
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO, ASSETS = HERE.parent.parent, HERE.parent / 'zboard-speaker' / 'assets' / 'firmware'


def git(*args):
    return subprocess.run(['git', '-C', str(REPO), *args], check=True, capture_output=True).stdout


def blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


commit = git('rev-parse', sys.argv[1] if len(sys.argv) > 1 else 'main').decode().strip()
source = json.loads((ASSETS / 'source.json').read_text(encoding='utf-8'))
known = set(source['files'])
# All of main/, and what else a build needs. The rest of the folder is training, tools and samples.
wanted = [f"{source['folder']}/{n}" for n in ('main', *sorted(n for n in known if not n.startswith('main/')))]
with tarfile.open(fileobj=io.BytesIO(git('archive', commit, *wanted))) as tar:
    data = {m.name[len(source['folder']) + 1:]: tar.extractfile(m).read() for m in tar if m.isfile()}
names = list(data)
print('new files:', sorted(set(names) - known) or 'none', '· gone:', sorted(known - set(names)) or 'none')

with tempfile.TemporaryDirectory() as tmp:
    for side in ('base', 'src'):
        for n in names:
            to = Path(tmp) / side / n
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_bytes(data[n])
    subprocess.run([sys.executable, HERE / 'speaker_patch.py', Path(tmp) / 'src'], check=True)
    patch = subprocess.run(['diff', '-ruN', 'base', 'src'], cwd=tmp, capture_output=True, text=True).stdout
    patch = re.sub(r'^((?:---|\+\+\+) \S+).*$', r'\1', patch, flags=re.M)
    base = Path(tmp) / 'base'
    ble = (base / 'main' / 'ble.c').read_text(encoding='utf-8')
    table = re.search(r'#define UUID\(n\).*?attrs\[COUNT\] = \{.*?\n\};', ble, re.S)[0]
    source |= dict(version=re.search(r'set\(PROJECT_VER "([^"]+)"\)', (base / 'CMakeLists.txt').read_text())[1], commit=commit,
                   files={n: blob((base / n).read_bytes()) for n in sorted(names)}, gatt=hashlib.sha1(re.sub(r'\s+', '', table).encode()).hexdigest(),
                   patched={n: blob((Path(tmp) / 'src' / n).read_bytes()) for n in ('main/ble.c', 'main/main.c')})
(ASSETS / 'speaker.patch').write_text(patch, encoding='utf-8', newline='\n')
(ASSETS / 'source.json').write_text(json.dumps(source, indent=1) + '\n', encoding='utf-8', newline='\n')
print(f"Firmware {source['version']}, {commit[:7]}: {len(names)} files. Now try scripts/firmware.py new, check and build")
