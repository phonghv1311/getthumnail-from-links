"""Free Google Translate web endpoint. Unofficial; no account, key or browser.

Respect rate limits, never change identities/proxies to bypass restrictions,
and report errors without falling back to another data destination.
"""
import hashlib
import json
import sqlite3
import time
import urllib.error
import urllib.parse

from network import get_bytes


class TranslationError(ValueError):
    pass


def text_chunks(text, max_bytes=1200):
    """Keep UTF-8 intact and URLs small; prefer paragraph/word boundaries."""
    remaining = text.strip()
    while len(remaining.encode('utf-8')) > max_bytes:
        prefix = remaining.encode('utf-8')[:max_bytes].decode('utf-8', errors='ignore')
        boundary = max(prefix.rfind('\n'), prefix.rfind(' '))
        if boundary > len(prefix) // 2:
            prefix = prefix[:boundary]
        yield prefix
        remaining = remaining[len(prefix):].lstrip()
    if remaining:
        yield remaining


class GoogleTranslator:
    def __init__(self, cache_path=None):
        self.cache = sqlite3.connect(cache_path) if cache_path else None
        self.next_request = 0.0
        if self.cache:
            self.cache.execute('CREATE TABLE IF NOT EXISTS translations (hash TEXT PRIMARY KEY, vi TEXT NOT NULL)')
            self.cache.commit()

    def close(self):
        if self.cache:
            self.cache.close()
            self.cache = None

    def translate(self, text, cancel):
        if cancel.is_set():
            raise InterruptedError('Đã dừng.')
        if not text.strip():
            return ''
        if len(text) > 20_000:
            raise TranslationError('Nội dung OCR quá dài; giới hạn 20.000 ký tự mỗi thumbnail.')
        identity = hashlib.sha256(('GoogleWeb/VI/v1\0' + text).encode('utf-8')).hexdigest()
        if self.cache:
            row = self.cache.execute('SELECT vi FROM translations WHERE hash=?', (identity,)).fetchone()
            if row:
                return row[0]
        results = [self._translate_chunk(chunk, cancel) for chunk in text_chunks(text)]
        if cancel.is_set():
            raise InterruptedError('Đã dừng.')
        result = '\n'.join(results)
        if self.cache:
            self.cache.execute('INSERT OR REPLACE INTO translations VALUES (?,?)', (identity, result))
            self.cache.commit()
        return result

    def _translate_chunk(self, text, cancel):
        query = urllib.parse.urlencode({'client': 'gtx', 'sl': 'auto', 'tl': 'vi', 'dt': 't', 'q': text})
        url = 'https://translate.googleapis.com/translate_a/single?' + query
        for attempt in range(3):
            if cancel.wait(max(0, self.next_request - time.monotonic())):
                raise InterruptedError('Đã dừng.')
            self.next_request = time.monotonic() + 0.6
            try:
                raw = get_bytes(url, limit=256_000, timeout=20)
                data = json.loads(raw)
                segments = data[0]
                if not isinstance(segments, list):
                    raise ValueError()
                result = ''.join(segment[0] for segment in segments
                                 if isinstance(segment, list) and segment and isinstance(segment[0], str))
                if not result.strip():
                    raise ValueError()
                return result
            except urllib.error.HTTPError as error:
                code = error.code
                retry_after = error.headers.get('Retry-After', '') if error.headers else ''
                error.close()
                if (code == 429 or 500 <= code <= 599) and attempt < 2:
                    try:
                        delay = min(15, max(1, float(retry_after)))
                    except ValueError:
                        delay = 2 ** (attempt + 1)
                    self.next_request = time.monotonic() + delay
                    continue
                messages = {
                    403: 'Google Translate tạm chặn yêu cầu miễn phí. Hãy thử lại sau.',
                    429: 'Google Translate đang giới hạn tốc độ. Hãy chờ rồi thử lại.'}
                raise TranslationError(messages.get(code, f'Dịch miễn phí báo lỗi HTTP {code}.')) from None
            except (urllib.error.URLError, TimeoutError, OSError):
                raise TranslationError('Không kết nối được dịch vụ dịch. Kiểm tra Internet rồi thử lại.') from None
            except (KeyError, IndexError, TypeError, ValueError, UnicodeError):
                raise TranslationError('Dịch vụ miễn phí trả dữ liệu không hợp lệ hoặc đã thay đổi. Chữ OCR vẫn được giữ lại.') from None
