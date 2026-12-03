"""Reproducible Windows build without changing PowerShell execution policy."""
import argparse
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output-root', default='dist')
    parser.add_argument('--headless-tests', action='store_true',
                        help='Run data/worker tests only; do not create any app windows.')
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    output = (root / args.output_root).resolve()
    if output == root or not output.is_relative_to(root):
        parser.error('Output must be a subdirectory of the project.')
    destination = output / 'ThumbnailStudio'
    existing = destination / 'ThumbnailStudio.exe'
    if existing.exists():
        try:
            with existing.open('r+b'):
                pass
        except OSError:
            parser.error('EXE is locked. Close the app or choose a new --output-root.')
    python = root / '.venv' / 'Scripts' / 'python.exe'

    def run(*command):
        subprocess.run([str(arg) for arg in command], cwd=root, check=True)

    if not python.exists():
        run(sys.executable, '-m', 'venv', root / '.venv')
    run(python, '-m', 'pip', 'install', '--disable-pip-version-check', '-r', 'requirements-lock.txt')
    for script in ('prepare_models.py', 'create_icon.py'):
        run(python, script)
    if args.headless_tests:
        for pattern in ('test_core.py', 'test_translator.py'):
            run(python, '-m', 'unittest', 'discover', '-s', 'tests', '-p', pattern, '-v')
    else:
        run(python, '-m', 'unittest', 'discover', '-s', 'tests', '-v')
    run(python, '-m', 'PyInstaller', '--noconfirm', '--onedir', '--windowed',
        '--name', 'ThumbnailStudio', '--distpath', output, '--icon', 'assets/app.ico',
        '--add-data', 'assets;assets', '--add-data', 'models;models',
        '--collect-all', 'rapidocr', '--collect-all', 'onnxruntime', '--collect-all', 'pyclipper',
        '--hidden-import', 'PIL._tkinter_finder', 'app.py')
    (destination / 'README.md').write_bytes((root / 'README.md').read_bytes())
    run(python, 'collect_notices.py', destination)
    print(f'Ready: {destination / "ThumbnailStudio.exe"}')


if __name__ == '__main__':
    main()
