"""Build a fresh, reproducible distribution from the public project files only."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from shutil import copyfileobj
import subprocess
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
NAME = 'Outfit-Atelier'
# Exact relative paths are deliberate. Never archive the working directory.
FILES = [
    '.gitattributes', '.gitignore', 'AGENTS.md', 'CLAUDE.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'README.md', 'README.en.md', 'atelier.mjs',
    'studio/blender.mjs', 'studio/body.py', 'studio/morphs.py', 'studio/check.mjs', 'studio/files.mjs',
    'studio/http.mjs', 'studio/library.mjs', 'studio/bundle.mjs', 'studio/portable.mjs', 'bodies/README.md',
    'bodies/female/README.md', 'bodies/male/README.md',
    'studio/web/preview.html', 'studio/web/preview.css', 'studio/web/preview.js', 'studio/web/sliders.mjs',
    'studio/web/references.mjs', 'studio/web/body-drawings.mjs',
    'studio/web/app.js', 'studio/web/icons.js', 'studio/web/index.html',
    'studio/web/mark.svg', 'studio/web/style.css', 'studio/web/viewer.js', 'studio/web/morphs.mjs',
    'skills/outfit-atelier/SKILL.md', 'skills/outfit-atelier/agents/openai.yaml',
    'skills/outfit-atelier/references/run.md', 'skills/outfit-atelier/references/tailoring.md',
    'skills/outfit-atelier/references/retopology.md',
    'skills/outfit-atelier/scripts/atelier.py', 'skills/outfit-atelier/scripts/demo.py',
    'skills/outfit-atelier/scripts/lookbook.py', 'skills/outfit-atelier/scripts/outfit.py',
    'skills/outfit-atelier/scripts/pattern.py', 'skills/outfit-atelier/scripts/sew.py',
    'skills/outfit-atelier/scripts/garments.py', 'skills/outfit-atelier/scripts/cloths.py',
    'skills/outfit-atelier/scripts/compare.py', 'skills/outfit-atelier/scripts/bend.py', 'skills/outfit-atelier/scripts/rig.py',
    'showcase/demo.webp', 'showcase/studio-kit.png',
    'showcase/guide/1a-bundled.en.webp', 'showcase/guide/1a-bundled.webp', 'showcase/guide/1b-own.en.webp',
    'showcase/guide/1b-own.webp', 'showcase/guide/2-body.en.webp',
    'showcase/guide/2-body.webp', 'showcase/guide/3-describe.en.webp', 'showcase/guide/3-describe.webp',
    'showcase/guide/4-codex.en.webp', 'showcase/guide/4-codex.webp', 'showcase/guide/5-review.en.webp',
    'showcase/guide/5-review.webp', 'showcase/guide/body-live.webp', 'showcase/guide/flow.en.webp',
    'showcase/guide/flow.webp',
    'tests/avatar.py', 'tests/relief.py', 'tests/tailoring.py', 'tests/stance.py', 'tests/units.py', 'tests/garments.py', 'tests/smoke.py', 'tests/workflow.mjs', 'tests/drivers.py', 'tests/drivers.mjs',
    'tests/release.py', 'tools/make-release.py',
]


def source(name):
    file = ROOT / name
    if file.resolve(strict=True) != file or not file.is_file():
        raise ValueError(f'Use a regular release file at {name}')
    data = file.read_bytes()
    if not data:
        raise ValueError(f'Empty release file at {name}')
    if file.suffix not in {'.jpg', '.webp', '.png'}:
        text = data.decode('utf-8-sig').replace('\r\n', '\n')
        # Reject workstation-specific paths accidentally added to an example or log.
        if re.search(r'(?i)(?:[A-Z]:[\\/]+(?:Users|Projects|Temp)[\\/]|/(?:Users|home)/[^/\s]+/)', text):
            raise ValueError(f'Check local paths in {name}')
        if file.suffix == '.md':
            for target in re.findall(r'\]\(([^)\s]+)\)', text):
                target = target.split('#')[0]
                if target and '://' not in target:
                    ref = (file.parent / target).resolve().relative_to(ROOT).as_posix()
                    if ref not in FILES:
                        raise ValueError(f'Unpackaged reference {target!r} in {name}')
        data = text.encode('utf-8')
    return data


def entry(name):
    info = ZipInfo(NAME + '/' + name, (2026, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    info.compress_type = ZIP_DEFLATED
    return info


def digest(stream):
    h = sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
        h.update(chunk)
    return h.hexdigest()


def file_digest(file):
    with file.open('rb') as stream:
        return digest(stream)


def bundled_files():
    # Only validated slots and their exact companion terms are allowed.
    check = subprocess.run(['node', 'studio/bundle.mjs', '--all'], cwd=ROOT, check=True,
                           stdout=subprocess.PIPE, encoding='utf-8')
    state = json.loads(check.stdout)
    models = state['bundledBodies']
    if not models:
        error = (state['bundledBody'] or {}).get('error')
        raise ValueError(error or 'Add a body to bodies/female/ or bodies/male/ before using --with-body.')
    items = {}
    labels = {}

    def include(file, rel):
        if (file.resolve(strict=True) != file or not file.is_file()
                or file.stat().st_nlink != 1 or file.stat().st_size == 0):
            raise ValueError(f'Check the regular file at {rel} before distributing it.')
        if rel in items:
            raise ValueError(f'Duplicate body file {rel}')
        items[rel] = file

    def add_terms(folder):
        terms = ROOT / folder / 'LICENSE.txt'
        if terms.exists() or terms.is_symlink():
            include(terms, folder + '/LICENSE.txt')

    for model in models:
        slot = model['id']
        if slot not in ('female', 'male', 'default'):
            raise ValueError('Unknown body slot')
        folder = 'bodies' if slot == 'default' else 'bodies/' + slot
        path = ROOT / folder / model['name']
        stem = 'BaseBody'
        if slot != 'default':
            stem += '_' + slot
        rel = folder + '/' + stem + path.suffix.lower()
        include(path, rel)
        if model['version']:
            labels[rel] = model['version']
        if slot != 'default':
            add_terms(folder)
    add_terms('bodies')
    return items, labels


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out-dir', type=Path, required=True, help='New release directory')
    p.add_argument('--extract', action='store_true', help='Also extract the verified ZIP alongside it')
    p.add_argument('--with-body', action='store_true',
                   help='Include the available body slots and their optional LICENSE.txt files')
    args = p.parse_args()
    folder = args.out_dir.resolve()
    if folder.exists():
        p.error('Choose a new output directory. Existing releases stay intact.')
    files = {name: source(name) for name in sorted(FILES)}
    if len(files) != len(FILES):
        raise ValueError('Duplicate file in the release list')
    try:
        extras, labels = bundled_files() if args.with_body else ({}, {})
        checksums = {rel: file_digest(file) for rel, file in extras.items()}
        for rel, version in labels.items():
            slot_dir = rel.rsplit('/', 1)[0]
            meta = {'version': version, 'sha256': checksums[rel]}
            if json.loads((ROOT / slot_dir / 'metadata.json').read_text(encoding='utf-8-sig')) != meta:
                raise ValueError(f'Body or metadata changed in {slot_dir}')
            files[slot_dir + '/metadata.json'] = (json.dumps(meta, indent=2) + '\n').encode('utf-8')
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        p.error(str(error))
    folder.mkdir(parents=True, exist_ok=False)
    out = folder / (NAME + '.zip')
    with ZipFile(out, 'x', compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for rel, data in files.items():
            archive.writestr(entry(rel), data, compresslevel=9)
        for rel, file in extras.items():
            with file.open('rb') as src, archive.open(entry(rel), 'w') as dst:
                copyfileobj(src, dst, 1024 * 1024)
    with ZipFile(out) as archive:
        if archive.namelist() != [NAME + '/' + rel for rel in [*files, *extras]]:
            raise ValueError('Unexpected archive content')
        for rel, data in files.items():
            if archive.read(NAME + '/' + rel) != data:
                raise ValueError(f'File verification failed for {rel}')
        for rel, expected in checksums.items():
            with archive.open(NAME + '/' + rel) as member:
                if digest(member) != expected:
                    raise ValueError(f'Bundled file changed at {rel}')
        if args.extract:
            archive.extractall(folder)
            for rel, data in files.items():
                if (folder / NAME / rel).read_bytes() != data:
                    raise ValueError(f'Extracted content changed at {rel}')
            for rel, expected in checksums.items():
                if file_digest(folder / NAME / rel) != expected:
                    raise ValueError(f'Extracted content changed at {rel}')
    checksum = file_digest(out)
    (folder / (out.name + '.sha256')).write_bytes(f'{checksum}  {out.name}\n'.encode('ascii'))
    print(out)
    print(f'{len(files)+len(extras)} files, {out.stat().st_size} bytes, SHA-256 {checksum}')
    print('Bundled files:', ', '.join(extras) if extras else 'none')


if __name__ == '__main__':
    main()
