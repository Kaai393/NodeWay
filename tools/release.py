"""Build a deterministic replacement tree without private data, history or dependencies."""

from __future__ import annotations

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    '.gitattributes',
    '.gitignore',
    '.editorconfig',
    'LICENSE',
    'README.md',
    'pyproject.toml',
    'requirements.txt',
    'nw.py',
    'install.py',
    'NodeWay.cmd',
    'nodeway.sh',
)
ALLOWED = {
    'assets': {'.ttf', '.txt', '.svg', '.jpg', '.wav'},
    'nodeway': {'.py'},
    'tests': {'.py'},
    'tools': {'.py'},
    'examples': {'.json', '.png'},
    'starter-banks': {'.txt'},
    'docs': {'.md', '.png'},
}


def members():
    for name in FILES:
        path = ROOT / name
        if not path.is_file() or path.is_symlink():
            raise ValueError('Missing required file: ' + name)
        yield path
    for folder, suffixes in ALLOWED.items():
        parent = ROOT / folder
        if not parent.is_dir() or parent.is_symlink():
            raise ValueError('Invalid source directory: ' + folder)
        for path in sorted(parent.rglob('*')):
            if path.is_symlink():
                raise ValueError('Refusing to package a symbolic link: ' + path.name)
            if path.is_file() and path.suffix in suffixes:
                if not any(
                    part.startswith('.') or part == '__pycache__' for part in path.relative_to(parent).parts
                ):
                    yield path


def release(destination):
    destination = Path(destination).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    paths = list(members())
    stage = destination.with_suffix('.zip.part')
    try:
        with ZipFile(stage, 'w', compression=ZIP_DEFLATED, compresslevel=9) as archive:
            for path in paths:
                name = path.relative_to(ROOT).as_posix()
                record = ZipInfo('NodeWay/' + name, date_time=(2026, 1, 1, 0, 0, 0))
                record.create_system = 3
                record.external_attr = (0o100755 if name == 'nodeway.sh' else 0o100644) << 16
                raw = path.read_bytes()
                if path.suffix == '.cmd':
                    raw = raw.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
                archive.writestr(record, raw, compress_type=ZIP_DEFLATED, compresslevel=9)
        with ZipFile(stage) as archive:
            broken = archive.testzip()
            if broken or len(archive.namelist()) != len(paths):
                raise ValueError('Archive verification failed.')
        stage.replace(destination)
    finally:
        stage.unlink(missing_ok=True)
    print(f'{destination.name} · {len(paths)} files · {destination.stat().st_size:,} bytes')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('destination', nargs='?', type=Path, default=ROOT / 'dist' / 'NodeWay.zip')
    release(parser.parse_args().destination)
