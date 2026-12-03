"""Network boundaries, URL identity and disk-backed job storage."""
import csv
import io
import re
import sqlite3
import urllib.error
import urllib.parse
from dataclasses import dataclass

from network import get_bytes as request_bytes

MAX_LINKS = 500
ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
FINISHED_STATUSES = {'Hoàn tất', 'Không có chữ', 'Chỉ OCR', 'Lỗi'}
RETRYABLE_STATUSES = {'Lỗi', 'Đã dừng', 'Chờ xử lý', 'Chỉ OCR'}


def video_id(value):
    value = value.strip()
    if not value.startswith(('https://', 'http://')):
        value = 'https://' + value
    try:
        url = urllib.parse.urlsplit(value)
        host = (url.hostname or '').lower()
        if url.username or url.password or url.port not in (None, 80, 443):
            raise ValueError()
        parts = url.path.strip('/').split('/')
        if host in ('youtu.be', 'www.youtu.be') and len(parts) == 1:
            result = parts[0]
        elif host in ('youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com'):
            if url.path == '/watch':
                result = urllib.parse.parse_qs(url.query).get('v', [''])[0]
            elif len(parts) == 2 and parts[0] in ('shorts', 'embed', 'live'):
                result = parts[1]
            else:
                raise ValueError()
        else:
            raise ValueError()
        if not ID.fullmatch(result):
            raise ValueError()
        return result
    except (ValueError, IndexError):
        raise ValueError('Link YouTube không hợp lệ.') from None


@dataclass
class Preflight:
    unique: list
    duplicates: list
    invalid: list


def preflight(text, existing=()):
    tokens = text.split()
    if len(tokens) > MAX_LINKS:
        raise ValueError(f'Mỗi lượt tối đa {MAX_LINKS} link. Hãy chia thành các đợt nhỏ.')
    seen = set(existing)
    result = Preflight([], [], [])
    for token in tokens:
        try:
            identity = video_id(token)
            if identity in seen:
                result.duplicates.append(token)
            else:
                result.unique.append(identity)
                seen.add(identity)
        except ValueError:
            result.invalid.append(token)
    return result



def thumbnail(identity):
    from PIL import Image
    if not ID.fullmatch(identity):
        raise ValueError('Video ID không hợp lệ.')
    for quality in ('maxresdefault', 'sddefault', 'hqdefault'):
        try:
            data = request_bytes(f'https://i.ytimg.com/vi/{identity}/{quality}.jpg')
            with Image.open(io.BytesIO(data)) as image:
                if image.width * image.height > 4_000_000:
                    raise ValueError('Thumbnail quá lớn.')
                if image.width <= 120:
                    continue
                image = image.convert('RGB')
                image.thumbnail((1280, 720))
                return image
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
    raise ValueError('Không có thumbnail khả dụng. Video có thể riêng tư hoặc đã xóa.')

class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute('''CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY, status TEXT, source TEXT DEFAULT '',
            vi TEXT DEFAULT '', error TEXT DEFAULT '')''')

    def add(self, ids):
        self.db.executemany("INSERT OR IGNORE INTO jobs(id,status) VALUES (?, 'Chờ xử lý')", [(i,) for i in ids])
        self.db.commit()

    def replace_batch(self, ids):
        """Atomically discard the previous queue/results/cache and insert a new batch."""
        with self.db:
            self.db.execute('DELETE FROM jobs')
            if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='translations'").fetchone():
                self.db.execute('DELETE FROM translations')
            self.db.executemany("INSERT OR IGNORE INTO jobs(id,status) VALUES (?, 'Chờ xử lý')", [(i,) for i in ids])

    def ids(self):
        return {r[0] for r in self.db.execute('SELECT id FROM jobs')}

    def count(self):
        return self.db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0]

    def update(self, identity, **fields):
        if not fields.keys() <= {'status', 'source', 'vi', 'error'}:
            raise ValueError('Invalid fields')
        self.db.execute('UPDATE jobs SET ' + ','.join(k + '=?' for k in fields) + ' WHERE id=?',
                        [*fields.values(), identity])
        self.db.commit()

    def get(self, identity):
        return self.db.execute('SELECT * FROM jobs WHERE id=?', (identity,)).fetchone()

    def rows(self):
        return self.db.execute('SELECT * FROM jobs ORDER BY rowid')

    def clipboard_text(self, columns=('number', 'url', 'source', 'vi', 'status', 'error'), headers=False):
        """TSV for Excel: one physical line per video, always in pasted order."""
        titles = {'number': 'STT', 'url': 'YouTube URL', 'source': 'Chữ thumbnail',
                  'vi': 'Tiếng Việt', 'status': 'Trạng thái', 'error': 'Lỗi'}
        if not set(columns) <= titles.keys():
            raise ValueError('Invalid clipboard columns')
        output = io.StringIO(newline='')
        # Tk converts LF to the Windows clipboard line ending. Supplying CRLF
        # here can become CRCRLF, which Excel interprets as an extra blank row.
        writer = csv.writer(output, delimiter='\t', lineterminator='\n')
        if headers:
            writer.writerow([titles[column] for column in columns])
        for number, (identity, status, source, vi, error) in enumerate(self.rows(), 1):
            fields = {'number': str(number), 'url': f'https://www.youtube.com/watch?v={identity}',
                      'source': source, 'vi': vi, 'status': status, 'error': error}
            writer.writerow([excel_cell(fields[column]) for column in columns])
        return output.getvalue().removesuffix('\n')

    def export(self, path):
        with open(path, 'w', encoding='utf-8-sig', newline='') as file:
            writer = csv.writer(file)
            writer.writerow(['YouTube URL', 'Trạng thái', 'Chữ thumbnail', 'Tiếng Việt', 'Lỗi'])
            for identity, status, source, vi, error in self.rows():
                # Avoid spreadsheet formula execution on opening exported OCR text.
                writer.writerow([f'https://www.youtube.com/watch?v={identity}', status,
                                 csv_safe(source), csv_safe(vi), csv_safe(error)])


def csv_safe(value):
    return "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) else value


def excel_cell(value):
    # In-cell OCR line breaks/tabs must never split a thumbnail into extra rows/cells.
    return csv_safe(' '.join(value.split()))
