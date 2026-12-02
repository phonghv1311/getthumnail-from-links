import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
import urllib.error
import urllib.parse

from settings import BatchOptions
from translator import GoogleTranslator, TranslationError, text_chunks
from worker import run_batch
from ocr import OCR


def payload(text='Xin chào'):
    return json.dumps([[[text, 'Hello', None, None]], None, 'en']).encode()


class FreeTranslation(unittest.TestCase):
    def test_vietnamese_autodetect_and_encoded_text_without_key(self):
        with patch('translator.get_bytes', return_value=payload()) as call:
            self.assertEqual(GoogleTranslator().translate('Hello & 日本語?', threading.Event()), 'Xin chào')
            url = urllib.parse.urlsplit(call.call_args.args[0])
            self.assertEqual(url.hostname, 'translate.googleapis.com')
            query = urllib.parse.parse_qs(url.query)
            self.assertEqual(query['sl'], ['auto'])
            self.assertEqual(query['tl'], ['vi'])
            self.assertEqual(query['q'], ['Hello & 日本語?'])
            self.assertNotIn('key', query)

    def test_multisegment_translation_keeps_all_text(self):
        data = json.dumps([[['Xin ', 'Hello '], ['chào', 'world']], None, 'en']).encode()
        with patch('translator.get_bytes', return_value=data):
            self.assertEqual(GoogleTranslator().translate('Hello world', threading.Event()), 'Xin chào')

    def test_utf8_chunks_are_small_and_preserve_characters(self):
        text = '日本語の文字列 ' * 600
        chunks = list(text_chunks(text))
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk.encode('utf-8')) <= 1200 for chunk in chunks))
        self.assertEqual(''.join(''.join(chunks).split()), ''.join(text.split()))

    def test_rate_limit_retries_and_honors_retry_after(self):
        cancel = MagicMock()
        cancel.is_set.return_value = False
        cancel.wait.return_value = False
        error = urllib.error.HTTPError('url', 429, 'limited', {'Retry-After': '2'}, None)
        with patch('translator.get_bytes', side_effect=[error, payload()]) as call:
            self.assertEqual(GoogleTranslator().translate('Hello', cancel), 'Xin chào')
            self.assertEqual(call.call_count, 2)
        self.assertGreater(cancel.wait.call_args_list[1].args[0], 1)

    def test_blocked_service_does_not_retry_or_expose_source(self):
        error = urllib.error.HTTPError('url?q=private-text', 403, 'blocked', {}, None)
        with patch('translator.get_bytes', side_effect=error) as call:
            with self.assertRaises(TranslationError) as caught:
                GoogleTranslator().translate('private-text', threading.Event())
            self.assertNotIn('private-text', str(caught.exception))
            self.assertEqual(call.call_count, 1)

    def test_cancel_during_backoff_stops_requests(self):
        cancel = MagicMock()
        cancel.is_set.return_value = False
        cancel.wait.side_effect = [False, True]
        error = urllib.error.HTTPError('url', 429, 'limited', {}, None)
        with patch('translator.get_bytes', side_effect=error) as call:
            with self.assertRaises(InterruptedError):
                GoogleTranslator().translate('Hello', cancel)
            self.assertEqual(call.call_count, 1)

    def test_invalid_response_and_network_failure_keep_error_typed(self):
        for data in (b'not json', b'{}', b'[]', b'[null]', b'[[[]]]'):
            with patch('translator.get_bytes', return_value=data):
                with self.assertRaises(TranslationError):
                    GoogleTranslator().translate('Hello', threading.Event())
        with patch('translator.get_bytes', side_effect=TimeoutError()):
            with self.assertRaises(TranslationError):
                GoogleTranslator().translate('Hello', threading.Event())

    def test_cache_survives_new_worker_and_deduplicates_by_text(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'session.db')
            with patch('translator.get_bytes', return_value=payload()) as call:
                first = GoogleTranslator(path)
                first.translate('Hello', threading.Event())
                first.close()
                second = GoogleTranslator(path)
                self.assertEqual(second.translate('Hello', threading.Event()), 'Xin chào')
                second.close()
                self.assertEqual(call.call_count, 1)

    def test_cancel_and_empty_input_never_send_text(self):
        event = threading.Event()
        with patch('translator.get_bytes') as call:
            self.assertEqual(GoogleTranslator().translate('  ', event), '')
            event.set()
            with self.assertRaises(InterruptedError):
                GoogleTranslator().translate('Hello', event)
            call.assert_not_called()


class RefactoredPipeline(unittest.TestCase):
    def test_ocr_failure_retries_cpu_and_reports_actual_device(self):
        failing = MagicMock(side_effect=RuntimeError('GPU failure'))
        fallback = MagicMock(return_value=SimpleNamespace(txts=['Hello']))
        with patch('ocr.make_engine', side_effect=[(failing, 'GPU'), (fallback, 'CPU')]) as factory:
            ocr = OCR()
            self.assertEqual(ocr.read(object()), 'Hello')
            factory.assert_called_with('CPU')
            self.assertEqual(ocr.device, 'CPU · fallback')

    def test_image_is_closed_when_engine_initialization_fails(self):
        image = MagicMock()
        with patch('worker.thumbnail', return_value=image), patch('worker.OCR', side_effect=ValueError('Missing model')):
            events = MagicMock()
            run_batch([('abcdefghijk', '')], BatchOptions(), events, threading.Event())
            image.__exit__.assert_called_once()
            self.assertEqual(events.put.call_args.args[0], ('done',))
