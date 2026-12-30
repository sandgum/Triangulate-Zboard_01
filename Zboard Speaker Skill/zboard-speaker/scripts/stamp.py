"""Which version of the 3D model a result was made from.

The checks, print times, cutting plan, prices and pictures each carry the checksum of cad/assembly.glb. make_pdf.py compares them
with the model as it is now, so that no guide mixes two versions of a speaker. Building the same model again gives the same checksum.
"""
import hashlib
import json
from pathlib import Path


def short(data):
    return hashlib.sha1(data).hexdigest()[:12]


def model(cad):
    """The model in this folder, or None if there isn't one."""
    f = Path(cad) / 'assembly.glb'
    return short(f.read_bytes()) if f.exists() else None


def picture(cad, data, what):
    """A picture: the model, and for a step all that shows of it, so not its words."""
    base = model(cad)
    if not what.startswith('step-') or not base:
        return base
    i = int(what[5:]) - 1
    look = {k: v for k, v in data['steps'][i].items() if k not in ('title', 'text', 'tools')}
    before = [[s['add'], s['only']] for s in data['steps'][:i]]
    return short((base + json.dumps([look, before], sort_keys=True)).encode())
