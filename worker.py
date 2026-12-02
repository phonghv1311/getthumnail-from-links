"""One disposable worker for the queue; local OCR and free background translation."""
import gc
import urllib.error

from core import thumbnail
from ocr import OCR
from translator import GoogleTranslator


def run_batch(jobs, options, events, cancel):
    ocr = None
    translator = None
    try:
        for identity, saved_text in jobs:
            if cancel.is_set():
                break
            source = saved_text
            try:
                if not source:
                    events.put(('stage', identity, 'Tải thumbnail'))
                    with thumbnail(identity) as image:
                        if cancel.is_set():
                            break
                        if ocr is None:
                            events.put(('stage', identity, 'Nạp mô hình OCR'))
                            ocr = OCR(options.mode)
                        events.put(('stage', identity, 'Đọc chữ · OCR'))
                        source = ocr.read(image)
                        events.put(('device', ocr.device))
                    events.put(('source', identity, source))
                    gc.collect()
                if cancel.is_set():
                    events.put(('stopped', identity))
                    break
                if not source:
                    events.put(('result', identity, 'Không có chữ', '', '', ''))
                elif options.ocr_only:
                    events.put(('result', identity, 'Chỉ OCR', source, '', ''))
                else:
                    events.put(('stage', identity, 'Dịch miễn phí · Google'))
                    if translator is None:
                        translator = GoogleTranslator(options.cache_path)
                    vi = translator.translate(source, cancel)
                    events.put(('result', identity, 'Hoàn tất', source, vi, ''))
            except InterruptedError:
                events.put(('stopped', identity))
                break
            except Exception as error:
                if isinstance(error, (urllib.error.URLError, TimeoutError, OSError)):
                    message = 'Không kết nối được máy chủ. Kiểm tra mạng và thử lại.'
                elif isinstance(error, ValueError):
                    message = str(error)[:500]
                else:
                    message = 'OCR không xử lý được ảnh. Thử chọn CPU rồi chạy lại.'
                events.put(('result', identity, 'Lỗi', source, '', message))
    finally:
        try:
            if translator is not None:
                translator.close()
        finally:
            events.put(('done',))
