"""Native entry-point checks; no network and no live credentials."""
import tkinter as tk
import unittest
from unittest.mock import patch

from app import App

VIDEO = 'rfscVS0vtbw'


class NativeUI(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.app = App(self.root)
        self.root.update()

    def tearDown(self):
        self.app.closing = True
        for timer in self.root.tk.call('after', 'info'):
            self.root.after_cancel(timer)
        self.app.store.db.close()
        self.app.temp.cleanup()
        self.root.destroy()

    def test_details_stay_visible_at_supported_minimum(self):
        self.root.geometry('1040x780')
        self.root.update()
        for widget in [self.app.source_box, self.app.vi_box, self.app.start_btn, self.app.table]:
            self.assertGreater(widget.winfo_height(), 10)
            bottom = widget.winfo_rooty() - self.root.winfo_rooty() + widget.winfo_height()
            self.assertLessEqual(bottom, self.root.winfo_height(), str(widget))

    def test_duplicate_prompt_precedes_job_creation(self):
        self.app.ocr_only.set(True)
        self.app.links.insert('1.0', f'https://youtu.be/{VIDEO}\nhttps://youtube.com/watch?v={VIDEO}')
        with patch('app.messagebox.askokcancel', return_value=False) as prompt, patch.object(self.app, 'launch') as launch:
            self.app.start()
            prompt.assert_called_once()
            launch.assert_not_called()
            self.assertFalse(self.app.store.ids())

    def test_accepting_duplicates_enqueues_only_unique(self):
        self.app.ocr_only.set(True)
        self.app.links.insert('1.0', f'https://youtu.be/{VIDEO}\nhttps://youtube.com/shorts/{VIDEO}')
        with patch('app.messagebox.askokcancel', return_value=True), patch.object(self.app, 'launch') as launch:
            self.app.start()
            launch.assert_called_once_with([(VIDEO, '')])
            self.assertEqual(self.app.store.ids(), {VIDEO})

    def test_retry_preserves_source_and_skips_completed(self):
        self.app.ocr_only.set(True)
        self.app.store.add([VIDEO, 'abcdefghijk'])
        self.app.store.update(VIDEO, status='Lỗi', source='Python in 4 hours', error='Synthetic quota error')
        self.app.store.update('abcdefghijk', status='Hoàn tất', source='Done', vi='Xong')
        with patch.object(self.app, 'launch') as launch:
            self.app.retry()
            launch.assert_called_once_with([(VIDEO, 'Python in 4 hours')])

    def test_result_selection_shows_full_multiline_content(self):
        self.app.store.add([VIDEO])
        self.app.store.update(VIDEO, status='Hoàn tất', source='Python\nFull Course', vi='Python\nKhóa học đầy đủ')
        self.app.refresh_row(VIDEO)
        self.app.table.selection_set(VIDEO)
        self.app.show_detail()
        self.assertEqual(self.app.vi_box.get('1.0', 'end').strip(), 'Python\nKhóa học đầy đủ')

    def test_free_translation_starts_without_credentials(self):
        self.app.links.insert('1.0', f'https://youtu.be/{VIDEO}')
        with patch.object(self.app, 'launch') as launch:
            self.app.start()
            launch.assert_called_once_with([(VIDEO, '')])
        self.assertFalse(hasattr(self.app, 'api_key'))


if __name__ == '__main__':
    unittest.main()
