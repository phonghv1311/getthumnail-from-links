import csv
import io
from pathlib import Path
import queue
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error

from core import preflight, video_id, Store, thumbnail, request_bytes
from worker import run_batch
from settings import BatchOptions

VIDEO = 'dQw4w9WgXcQ'


class Links(unittest.TestCase):
    def test_all_supported_formats_have_same_identity(self):
        for url in [f'https://www.youtube.com/watch?v={VIDEO}&t=3', f'https://youtu.be/{VIDEO}?si=x',
                    f'youtube.com/shorts/{VIDEO}', f'https://m.youtube.com/live/{VIDEO}',
                    f'https://www.youtube.com/embed/{VIDEO}']:
            self.assertEqual(video_id(url), VIDEO)

    def test_reject_spoofed_hosts_and_bad_ids(self):
        for url in [f'https://youtube.com.evil.org/watch?v={VIDEO}', f'https://evil.org/{VIDEO}',
                    f'https://youtube.com@evil.org/watch?v={VIDEO}', 'https://youtube.com/watch?v=short',
                    f'https://youtube.com:999/watch?v={VIDEO}', 'https://youtube.com/playlist?list=abc']:
            with self.assertRaises(ValueError, msg=url):
                video_id(url)

    def test_duplicate_variants_and_existing(self):
        text = f'https://youtu.be/{VIDEO}\nhttps://youtube.com/watch?v={VIDEO}&t=4\ninvalid'
        result = preflight(text)
        self.assertEqual(result.unique, [VIDEO])
        self.assertEqual(len(result.duplicates), 1)
        self.assertEqual(result.invalid, ['invalid'])
        self.assertEqual(len(preflight(text, [VIDEO]).duplicates), 2)

    def test_empty_and_batch_limit(self):
        self.assertFalse(preflight('').unique)
        with self.assertRaises(ValueError):
            preflight('link\n' * 501)


class Storage(unittest.TestCase):
    def test_new_batch_removes_old_results_and_cache_and_preserves_new_order(self):
        store = Store(':memory:')
        store.add([VIDEO, 'oldvideo001'])
        store.update(VIDEO, status='Hoàn tất', source='Old source', vi='Old translation', error='Old error')
        store.db.execute('CREATE TABLE translations(hash TEXT PRIMARY KEY, vi TEXT)')
        store.db.execute("INSERT INTO translations VALUES ('old-hash','Old translation')")
        store.db.commit()
        ids = ['zzzzzzzzzzz', VIDEO, 'abcdefghijk']
        store.replace_batch(ids)
        rows = list(store.rows())
        self.assertEqual([row[0] for row in rows], ids)
        self.assertTrue(all(row[1:] == ('Chờ xử lý', '', '', '') for row in rows))
        self.assertEqual(store.db.execute('SELECT COUNT(*) FROM translations').fetchone()[0], 0)
        copied = list(csv.reader(io.StringIO(store.clipboard_text()), delimiter='\t'))
        self.assertEqual([row[0] for row in copied], ['1', '2', '3'])
        self.assertNotIn('Old', store.clipboard_text())
        store.db.close()

    def test_reset_works_before_any_translation_and_accepts_previous_video_again(self):
        store = Store(':memory:')
        store.replace_batch([VIDEO])
        store.update(VIDEO, source='Previous run')
        store.replace_batch([VIDEO, VIDEO])
        self.assertEqual(store.count(), 1)
        self.assertEqual(store.get(VIDEO)[2:], ('', '', ''))
        store.db.close()

    def test_ten_titles_copy_as_exactly_ten_contiguous_excel_rows(self):
        store = Store(':memory:')
        ids = [f'{number:011d}' for number in range(10)]
        store.add(ids)
        for number, identity in enumerate(ids, 1):
            store.update(identity, source=f'Title {number}\r\nSecond line\n\n',
                         vi=f'Tít {number}\r\nDòng tiếp\t')
        for column in ('source', 'vi'):
            text = store.clipboard_text((column,), False)
            self.assertNotIn('\r', text)
            self.assertEqual(text.count('\n'), 9)
            self.assertFalse(text.endswith('\n'))
            self.assertNotIn('\n\n', text)
            # Simulate Windows/Tk newline conversion once before Excel splits rows.
            windows_clipboard = text.replace('\n', '\r\n')
            rows = list(csv.reader(io.StringIO(windows_clipboard), delimiter='\t'))
            self.assertEqual(len(rows), 10)
            self.assertEqual([row[0].split()[1] for row in rows], [str(n) for n in range(1, 11)])
        all_rows = list(csv.reader(io.StringIO(store.clipboard_text()), delimiter='\t'))
        self.assertEqual(len(all_rows), 10)
        self.assertEqual([row[0] for row in all_rows], [str(n) for n in range(1, 11)])
        store.db.close()

    def test_excel_paste_has_one_row_per_video_in_first_input_order(self):
        store = Store(':memory:')
        ids = [VIDEO, 'zzzzzzzzzzz', 'abcdefghijk']
        store.add(ids + [VIDEO])
        store.update(ids[2], status='Lỗi', error='Retry\nLater')
        store.update(ids[0], status='Hoàn tất', source='Hello\nWorld\t"quoted"', vi='Xin\r\nchào')
        text = store.clipboard_text(headers=True)
        self.assertEqual(len(text.splitlines()), 4)
        rows = list(csv.reader(io.StringIO(text), delimiter='\t'))
        self.assertTrue(all(len(row) == 6 for row in rows))
        self.assertEqual([row[1].split('=')[-1] for row in rows[1:]], ids)
        self.assertEqual(rows[1][2], 'Hello World "quoted"')
        self.assertEqual(rows[1][3], 'Xin chào')
        self.assertEqual(rows[2][2:4], ['', ''])
        self.assertEqual(rows[3][-1], 'Retry Later')
        store.db.close()

    def test_copy_column_keeps_blank_rows_and_prevents_excel_formulas(self):
        store = Store(':memory:')
        store.add([VIDEO, 'abcdefghijk'])
        store.update(VIDEO, source='\t=HYPERLINK("bad")')
        rows = list(csv.reader(io.StringIO(store.clipboard_text(('source',), False)), delimiter='\t'))
        self.assertTrue(rows[0][0].startswith("'="))
        self.assertEqual(rows[1], [''])
        store.db.close()

    def test_unique_storage_and_safe_export(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / 'data.db')
            store.add([VIDEO, VIDEO])
            self.assertEqual(len(store.ids()), 1)
            store.update(VIDEO, status='Hoàn tất', source='=HYPERLINK("bad")', vi='Xin chào\nViệt Nam')
            dest = Path(directory) / 'result.csv'
            store.export(dest)
            with dest.open(encoding='utf-8-sig', newline='') as file:
                rows = list(csv.reader(file))
            self.assertTrue(rows[1][2].startswith("'="))
            self.assertEqual(rows[1][3], 'Xin chào\nViệt Nam')
            store.db.close()


class Pipeline(unittest.TestCase):
    def test_retry_reuses_ocr_without_loading_engine(self):
        events = queue.Queue()
        with patch('worker.thumbnail') as download, patch('worker.OCR') as engine, patch('worker.GoogleTranslator.translate', return_value='Xin chào'):
            run_batch([(VIDEO, 'Hello')], BatchOptions(), events, threading.Event())
            download.assert_not_called()
            engine.assert_not_called()
            messages = list(events.queue)
            self.assertIn(('result', VIDEO, 'Hoàn tất', 'Hello', 'Xin chào', ''), messages)
            self.assertEqual(messages[-1], ('done',))

    def test_one_error_does_not_stop_batch(self):
        events = queue.Queue()
        with patch('worker.GoogleTranslator.translate', side_effect=[ValueError('Quota'), 'ok']):
            run_batch([(VIDEO, 'a'), ('abcdefghijk', 'b')], BatchOptions(mode='CPU'), events, threading.Event())
        results = [m for m in events.queue if m[0] == 'result']
        self.assertEqual([r[2] for r in results], ['Lỗi', 'Hoàn tất'])

    def test_ocr_only_does_not_call_translator(self):
        with patch('worker.GoogleTranslator.translate') as translator:
            run_batch([(VIDEO, 'Hello')], BatchOptions(mode='CPU', ocr_only=True), queue.Queue(), threading.Event())
            translator.assert_not_called()

    def test_cancel_prevents_network(self):
        cancel = threading.Event()
        cancel.set()
        with patch('worker.thumbnail') as download:
            run_batch([(VIDEO, '')], BatchOptions(ocr_only=True), queue.Queue(), cancel)
            download.assert_not_called()

    def test_thumbnail_fallback(self):
        from PIL import Image
        data = io.BytesIO()
        Image.new('RGB', (480, 360), 'white').save(data, format='JPEG')
        with patch('core.request_bytes', side_effect=[urllib.error.HTTPError('url', 404, 'missing', {}, None), data.getvalue()]):
            image = thumbnail(VIDEO)
            self.assertEqual(image.size, (480, 360))
            image.close()


if __name__ == '__main__':
    unittest.main()
