"""Packs the skill twice, with the same files: zboard-speaker.skill for Claude, and zboard-speaker.zip for everyone.

    python3 pack.py

Before that it checks what the agents are strict about, and stops if something would be refused or cut off.
evals/ stays out. The packages only change if the skill does.
"""
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
SKILL = HERE / 'zboard-speaker'
LEFT_OUT = re.compile(r'^(evals|__pycache__|\..*|.*\.pyc)$')            # .DS_Store, ._ and .smbdelete files from a Mac or a NAS too
FIELDS = {'name', 'description', 'license', 'allowed-tools', 'metadata'}        # what Claude, Codex and the open format all accept


def fields(text):
    """The few forms of YAML that this skill's own files use: `key: value`, and one level below a key."""
    out, under = {}, None
    for line in text.splitlines():
        inner, key, value = re.fullmatch(r'( *)([\w-]+): ?(.*)', line).groups()
        value = value.strip('"')
        if inner:
            out[under][key] = value
        elif value:
            out[key] = value
        else:
            out[key], under = {}, key
    return out


def wrong():
    text = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
    head = fields(re.match(r'---\n(.*?)\n---\n', text, re.S)[1])
    name, about = head['name'], head['description']
    if set(head) - FIELDS:
        yield f"SKILL.md: {', '.join(set(head) - FIELDS)} is refused by some agents. They all take {', '.join(sorted(FIELDS))}"
    if name != SKILL.name or not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', name) or len(name) > 64:
        yield 'SKILL.md: the name has to be the folder\'s, in small letters, digits and single hyphens'
    if len(about) > 1024 or re.search('[<>]', about):
        yield f'SKILL.md: the description has {len(about)} characters. 1024 are allowed, and no < or >'
    if len(text.splitlines()) > 500 or len(text.encode()) > 24000:
        yield 'SKILL.md: too long. 500 lines and 24,000 bytes are read at once everywhere'
    for page in (SKILL / 'references').glob('*.md'):
        page_text = page.read_text(encoding='utf-8')
        if len(page_text.splitlines()) > 800 or len(page_text.encode()) > 46080:
            yield f'{page.name}: too long. Antigravity reads 800 lines and 46,080 bytes at once'
    for place in set(re.findall(r'`((?:references|scripts|assets)/[\w./-]+\w)`', text)):
        if not (SKILL / place).exists():
            yield f'SKILL.md names {place}, which isn\'t there'
    look = fields((SKILL / 'agents' / 'openai.yaml').read_text(encoding='utf-8'))['interface']
    if not 25 <= len(look['short_description']) <= 64:
        yield 'openai.yaml: short_description has to have 25 to 64 characters'
    if f'${name}' not in look['default_prompt']:
        yield f'openai.yaml: default_prompt has to name ${name}'
    for icon in (look['icon_small'], look['icon_large']):
        if not (SKILL / icon).is_file():
            yield f'openai.yaml: {icon} isn\'t there'


def main():
    if found := list(wrong()):
        sys.exit('\n'.join(['Not packed:', *found]))
    files = sorted(p for p in SKILL.rglob('*') if p.is_file() and not any(LEFT_OUT.match(part) for part in p.relative_to(SKILL).parts))
    for ending in ('.skill', '.zip'):
        with zipfile.ZipFile(HERE / (SKILL.name + ending), 'w') as pack:
            for path in files:
                entry = zipfile.ZipInfo(path.relative_to(HERE).as_posix(), (2026, 1, 1, 0, 0, 0))
                entry.external_attr, entry.compress_type = 0o100644 << 16, zipfile.ZIP_DEFLATED
                pack.writestr(entry, path.read_bytes(), compresslevel=9)
        print(f'{SKILL.name}{ending}: {len(files)} files, {(HERE / (SKILL.name + ending)).stat().st_size / 1e6:.2f} MB')


if __name__ == '__main__':
    main()
