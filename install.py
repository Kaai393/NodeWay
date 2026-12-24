"""Explicit first-install helper. No installers run as part of normal application startup."""

import subprocess
import sys
import venv
from pathlib import Path


def main():
    if not (3, 10) <= sys.version_info[:2] <= (3, 13):
        raise SystemExit('Run with CPython 3.10–3.13. Example: py -3.12 install.py')
    root = Path(__file__).resolve().parent
    env = root / '.venv'
    if env.is_symlink():
        raise SystemExit('Please remove the .venv link and create a local environment.')
    print('Installing the packages in requirements.txt into', env, flush=True)
    venv.EnvBuilder(with_pip=True).create(env)
    python = env / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')
    subprocess.run(
        [str(python), '-m', 'pip', 'install', '--only-binary=:all:', '-r', str(root / 'requirements.txt')],
        check=True,
    )
    subprocess.run([str(python), str(root / 'nw.py'), '--check'], check=True, cwd=root)
    print('Ready. Use NodeWay.cmd on Windows or sh nodeway.sh on macOS and Linux.')


if __name__ == '__main__':
    main()
