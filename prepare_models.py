"""Use only the ONNX data models distributed inside the pinned RapidOCR wheel."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil

root = Path(__file__).parent
source = Path(importlib.util.find_spec('rapidocr').origin).parent / 'models'
target = root / 'models'
target.mkdir(exist_ok=True)
manifest = {}
for original, name in [('PP-OCRv6_det_small.onnx', 'det.onnx'),
                        ('ch_ppocr_mobile_v2.0_cls_mobile.onnx', 'cls.onnx'),
                        ('PP-OCRv6_rec_small.onnx', 'rec.onnx')]:
    shutil.copyfile(source / original, target / name)
    manifest[name] = {'source': original, 'sha256': hashlib.sha256((target / name).read_bytes()).hexdigest()}
(target / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
print('Prepared 3 bundled ONNX models; no external model downloads.')
