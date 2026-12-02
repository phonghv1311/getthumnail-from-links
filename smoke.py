"""Explicit developer smoke run; uses public thumbnail only when --network is passed."""
import argparse
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import time
from PIL import Image, ImageDraw, ImageFont
from ocr import make_engine
from core import thumbnail


def rss_mb():
    class Counters(ctypes.Structure):
        _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in ('PeakWorkingSetSize', 'WorkingSetSize',
                'QuotaPeakPagedPoolUsage', 'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
                'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage')]
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    fn = ctypes.windll.psapi.GetProcessMemoryInfo
    fn.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
    if not fn(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
        raise ctypes.WinError()
    return round(counters.WorkingSetSize / 1024**2, 1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--network', action='store_true')
    parser.add_argument('--cpu', action='store_true')
    args = parser.parse_args()
    engine, device = make_engine('CPU' if args.cpu else 'Auto')
    image = Image.new('RGB', (960, 540), 'white')
    ImageDraw.Draw(image).text((50, 150), 'BUILD YOUR FUTURE', font=ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 64), fill='black')
    samples = []
    for index in range(8):
        started = time.monotonic()
        output = engine(image)
        assert 'BUILD YOUR FUTURE' in '\n'.join(output.txts or [])
        samples.append({'seconds': round(time.monotonic() - started, 2), 'rss_mb': rss_mb()})
    result = {'device': device, 'fixture': output.txts, 'samples': samples}
    if args.network:
        public = thumbnail('rfscVS0vtbw')
        output = engine(public)
        result['public_thumbnail_ocr'] = output.txts
        public.close()
    print(json.dumps(result, ensure_ascii=True))
    Path('qa').mkdir(exist_ok=True)
    Path('qa/' + ('smoke-cpu.json' if args.cpu else 'smoke-auto.json')).write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
