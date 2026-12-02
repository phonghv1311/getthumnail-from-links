"""Bundle installed dependency metadata/licenses without importing dependencies."""
from importlib.metadata import distributions
from pathlib import Path
import shutil
import sys

target = (Path(sys.argv[1]) if len(sys.argv) > 1 else Path('dist/ThumbnailStudio')) / 'THIRD_PARTY_NOTICES'
target.mkdir(parents=True, exist_ok=True)
for dist in distributions():
    name = dist.metadata.get('Name', 'unknown')
    out = target / name
    out.mkdir(exist_ok=True)
    metadata = dist.read_text('METADATA')
    if metadata:
        (out / 'METADATA.txt').write_text(metadata, encoding='utf-8')
    for file in dist.files or []:
        if any(s in file.name.lower() for s in ('license', 'copying', 'notice')):
            source = Path(dist.locate_file(file))
            if source.is_file():
                shutil.copyfile(source, out / file.name)
print('Collected dependency license notices.')
