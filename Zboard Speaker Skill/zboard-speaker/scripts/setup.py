"""Gets Python ready for the other scripts: a folder of its own with the packages that they need, in versions that work.

    python3 setup.py                          # prints the Python to run every other script with
    python3 setup.py --into .zboard/python    # in the workspace instead of ~/.cache/zboard, for a sandbox that can't use that

Runs with any Python from 3.8. The others need 3.12 to 3.14: if there is none on this computer, uv fetches one into the
same folder. Nothing outside it is changed, and deleting it undoes everything. A download of about 250 MB, 600 MB on
the disk, one or two minutes.
Once it needs the internet: pypi.org and files.pythonhosted.org, and github.com with release-assets.githubusercontent.com
if there is no such Python. After that it only looks, so it can stay in a script.
"""
import argparse
import json
import os
import platform
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

# Tested together in December 2026.
PACKAGES = {'build123d': '0.15.0', 'numpy': '2.6.0', 'scipy': '1.18.1', 'trimesh': '5.2.6', 'manifold3d': '4.0.0', 'ezdxf': '1.4.5',
            'reportlab': '5.2.0', 'fonttools': '4.69.1', 'pillow': '13.0.0', 'pypdfium2': '5.16.1'}
EMBREE = {'embreex': '4.4.0.post1'}                     # traces the rays for the pictures
NUMBA = {'numba': '0.68.1', 'numpy': '2.5.5'}           # does it where Embree has no build. It needs the older NumPy
GOOD = (12, 13, 14)                                     # Python 3.x that all of them have builds for
IMPORTS = f'import sys; sys.path.insert(0, {str(Path(__file__).parent)!r}); import caches, build123d, numpy, scipy, trimesh, manifold3d, ezdxf, reportlab, fontTools, PIL, pypdfium2'


def run(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)


def minor(python):
    r = run([python, '-c', 'import sys; print(*sys.version_info[:2])'])
    major, small = (r.stdout.split() + ['0', '0'])[:2]
    return int(small) if r.returncode == 0 and major == '3' else 0


def inside(folder):
    return folder / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def certificates():
    """Some sandboxes keep programs from asking the system about certificates. A file with the list does it too."""
    env = dict(os.environ)
    for f in ('/etc/ssl/cert.pem', '/etc/ssl/certs/ca-certificates.crt', '/etc/pki/tls/certs/ca-bundle.crt'):
        if 'SSL_CERT_FILE' not in env and Path(f).exists():
            env['SSL_CERT_FILE'] = f
    return env


def obstacles(into, hosts):
    """What a sandbox forbids. Without this, pip tries for minutes and then names the wrong reason."""
    found = []
    try:
        into.parent.mkdir(parents=True, exist_ok=True)
        tempfile.TemporaryFile(dir=into.parent).close()
    except OSError:
        found.append(f"{into.parent} can't be written to")
    lost = []
    for host in hosts:
        try:
            urllib.request.urlopen(f'https://{host}', timeout=20).close()
        except urllib.error.HTTPError:
            pass                                        # it answers, and that is enough
        except OSError as e:
            if not isinstance(getattr(e, 'reason', e), ssl.SSLError):
                lost.append(host)
    return found + ([f"{' and '.join(lost)} can't be reached"] if lost else [])


def find_uv(into):
    """uv, from the computer or from PyPI into a folder of its own."""
    if shutil.which('uv'):
        return shutil.which('uv')
    home = into.parent / 'uv'
    uv = home / ('Scripts/uv.exe' if os.name == 'nt' else 'bin/uv')
    if not uv.exists():
        run([sys.executable, '-m', 'venv', home])
        pip(inside(home), ['uv'])
    return uv if uv.exists() else None


def pip(python, names):
    env = certificates()
    for extra in ([], ['--use-deprecated=legacy-certs']):
        r = run([python, '-m', 'pip', 'install', '--disable-pip-version-check', '-q', *extra, *names], env=env)
        if r.returncode == 0 or 'SSL' not in r.stdout + r.stderr:
            break
        env['PIP_CERT'] = env.get('SSL_CERT_FILE', '')
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--into', type=Path, default=Path.home() / '.cache' / 'zboard' / 'python')
    a = p.parse_args()
    into, began = Path(os.path.abspath(a.into.expanduser())), time.time()
    machine = platform.machine().lower()
    embree = not (machine in ('aarch64', 'arm64') and platform.system() != 'Darwin')
    want = {**PACKAGES, **(EMBREE if embree else NUMBA)}
    ready, python = into / 'ready.json', inside(into)
    if ready.exists() and json.loads(ready.read_text()) == want and run([python, '-c', IMPORTS]).returncode == 0:
        print(python)
        return
    if into.exists() and any(into.iterdir()) and not (into / 'pyvenv.cfg').exists():
        sys.exit(f"{into} has other things in it. Give an empty or new folder with --into")
    here = next((q for q in [sys.executable, *filter(None, map(shutil.which, ('python3.13', 'python3.12', 'python3.14')))] if minor(q) in GOOD), None)
    blocked = obstacles(into, ['pypi.org'] if here else ['pypi.org', 'github.com'])
    if blocked:
        sys.exit(f"setup.py: {', and '.join(blocked)}.\nIf your commands run in a sandbox, ask the user to let this one run outside of it, "
                 'with internet access. It is needed once.' + ('\nOr give it a folder in the workspace: --into .zboard/python' if 'written' in blocked[0] else ''))
    if into.parent.name == '.zboard':
        (into.parent / '.gitignore').write_text('*\n')  # nobody wants 600 MB in their repository

    print('Setting up Python and the packages: about 250 MB to download, 600 MB on the disk', file=sys.stderr, flush=True)
    names = [f'{k}=={v}' for k, v in want.items()]
    if here:
        r = run([here, '-m', 'venv', '--clear', into])
        r = pip(python, names) if r.returncode == 0 else r
    if not here or r.returncode:
        uv = find_uv(into)
        if not uv:
            sys.exit('Python 3.12 to 3.14 is needed, and neither it nor uv could be installed. Get Python from python.org, or uv from docs.astral.sh/uv, '
                     'and run this again.' + (f'\n{r.stderr.strip()[-600:]}' if here else ''))
        env = certificates()
        env.setdefault('UV_PYTHON_INSTALL_DIR', str(into.parent / 'pythons'))
        env.setdefault('UV_CACHE_DIR', str(into.parent / 'uv-cache'))
        r = run([uv, 'venv', '-q', '--clear', '--python', '3.13', into], env=env)
        if r.returncode == 0:
            r = run([uv, 'pip', 'install', '-q', '--python', python, *names], env=env)
        if r.returncode == 0:
            shutil.rmtree(into.parent / 'uv-cache', ignore_errors=True)     # 500 MB that nothing needs any more
    if r.returncode:
        sys.exit('The packages could not be installed. This needs pypi.org and files.pythonhosted.org' + ('' if here else ', and github.com for Python itself')
                 + f':\n{(r.stderr or r.stdout).strip()[-900:]}')
    r = run([python, '-c', IMPORTS + ('\nfrom embreex import rtcore_scene' if embree else '\nimport numba')])
    if r.returncode:
        sys.exit(f'Everything is installed, but it does not start:\n{r.stderr.strip()[-900:]}')
    ready.write_text(json.dumps(want))
    print(f'Ready after {time.time() - began:.0f} s. Run every script with this Python:', file=sys.stderr)
    print(python)


if __name__ == '__main__':
    main()
