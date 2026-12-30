"""Keeps what the libraries remember, such as a list of the computer's fonts, in the folder for temporary files.

They would put it into the home folder, and a sandbox may lock or hide that. Import this before them.
"""
import os
import tempfile
from pathlib import Path

for _name in ('XDG_CACHE_HOME', 'XDG_CONFIG_HOME', 'NUMBA_CACHE_DIR'):
    os.environ.setdefault(_name, str(Path(tempfile.gettempdir()) / 'zboard-cache'))
