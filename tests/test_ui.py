"""Native entry-point checks; no network and no live credentials."""
import tkinter as tk
import csv
import io
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from app import App

VIDEO = 'rfscVS0vtbw'


class NativeUI(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.app = App(self.root)
        self.root.update()

    def tearDown(self):
        self.app.close()

    def test_details_stay_visible_at_supported_minimum(self):
        self.root.geometry('1040x820')
        self.root.update()
        for widget in [self.app.source_box, self.app.vi_box, self.app.start_btn, self.app.table]:
            self.assertGreater(widget.winfo_height(), 10)
            bottom = widget.winfo_rooty() - self.root.winfo_rooty() + widget.winfo_height()
            self.assertLessEqual(bottom, self.root.winfo_height(), str(widget))

    def test_titles_take_more_vertical_space_than_results_grid(self):
        self.root.geometry('1360x880')
        self.root.update()
        self.assertGreater(self.app.source_box.winfo_height(), self.app.table.winfo_height())
        self.assertGreater(self.app.vi_box.winfo_height(), self.app.table.winfo_height())

    def test_controls_left_and_results_right_at_supported_sizes(self):
        for width, height in ((1040, 820), (1360, 880)):
            self.root.geometry(f'{width}x{height}')
            self.root.update()
            left_edge = self.app.controls_panel.winfo_rootx() + self.app.controls_panel.winfo_width()
            self.assertLessEqual(left_edge, self.app.results_panel.winfo_rootx())
            for widget in (self.app.links, self.app.start_btn, self.app.stop_btn,
                           self.app.retry_btn, self.app.status, self.app.progress,
                           self.app.copy_excel_btn, self.app.table, self.app.source_box, self.app.vi_box):
                self.assertTrue(widget.winfo_ismapped(), str(widget))
                self.assertGreater(widget.winfo_height(), 5, str(widget))
                bottom = widget.winfo_rooty() - self.root.winfo_rooty() + widget.winfo_height()
                self.assertLessEqual(bottom, height, str(widget))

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

    def test_new_start_clears_old_grid_text_and_restarts_numbering(self):
        self.app.store.add(['oldvideo001'])
        self.app.store.update('oldvideo001', source='Old source', vi='Old translation')
        self.app.refresh_row('oldvideo001')
        self.app.refresh_copy_panels()
        self.app.links.insert('1.0', f'https://youtu.be/{VIDEO}')
        with patch.object(self.app, 'launch') as launch:
            self.app.start()
            launch.assert_called_once_with([(VIDEO, '')])
        self.app.refresh_copy_panels()
        self.assertEqual(list(self.app.table.get_children()), [VIDEO])
        self.assertEqual(self.app.table.item(VIDEO, 'values')[0], '1')
        self.assertNotIn('Old', self.app.source_box.get('1.0', 'end'))
        self.assertNotIn('Old', self.app.vi_box.get('1.0', 'end'))

    def test_cancel_duplicate_warning_keeps_old_results(self):
        self.app.store.add(['oldvideo001'])
        self.app.links.insert('1.0', f'https://youtu.be/{VIDEO}\nhttps://youtu.be/{VIDEO}')
        with patch('app.messagebox.askokcancel', return_value=False):
            self.app.start()
        self.assertEqual(self.app.store.ids(), {'oldvideo001'})

    def test_paste_replaces_input_but_does_not_clear_results_until_start(self):
        self.app.store.add(['oldvideo001'])
        self.app.links.insert('1.0', 'https://youtu.be/oldvideo001')
        with patch.object(self.root, 'clipboard_get', return_value=f'https://youtu.be/{VIDEO}'):
            self.app.paste()
        self.assertEqual(self.app.links.get('1.0', 'end').strip(), f'https://youtu.be/{VIDEO}')
        self.assertEqual(self.app.store.ids(), {'oldvideo001'})

    def test_copy_panels_keep_all_videos_when_selection_changes(self):
        self.app.store.add([VIDEO, 'abcdefghijk'])
        self.app.store.update(VIDEO, status='Hoàn tất', source='Python\nFull Course', vi='Python\nKhóa học đầy đủ')
        self.app.store.update('abcdefghijk', status='Hoàn tất', source='Hello', vi='Xin chào')
        self.app.refresh_row(VIDEO)
        self.app.refresh_row('abcdefghijk')
        self.app.refresh_copy_panels()
        self.app.table.selection_set('abcdefghijk')
        self.app.show_detail()
        self.assertEqual(self.app.vi_box.get('1.0', 'end').strip(), 'Python Khóa học đầy đủ\nXin chào')

    def test_excel_clipboard_and_grid_keep_paste_order_after_reverse_completion(self):
        ids = [VIDEO, 'zzzzzzzzzzz', 'abcdefghijk']
        self.app.store.add(ids)
        for identity in ids:
            self.app.refresh_row(identity)
        for identity in reversed(ids):
            self.app.store.update(identity, status='Hoàn tất', source=identity, vi='Dịch ' + identity)
            self.app.refresh_row(identity)
        self.assertEqual(list(self.app.table.get_children()), ids)
        self.app.copy_excel()
        copied = list(csv.reader(io.StringIO(self.root.clipboard_get()), delimiter='\t'))
        self.assertEqual([row[0] for row in copied], ['1', '2', '3'])
        self.assertEqual([row[2] for row in copied], ids)

    def test_close_removes_session_and_translation_cache_without_prompt(self):
        path = Path(self.app.temp.name)
        self.app.store.add([VIDEO])
        self.app.store.db.execute('CREATE TABLE translations(hash TEXT, vi TEXT)')
        self.app.store.db.commit()
        with patch('app.messagebox.askokcancel') as prompt:
            self.app.close()
            prompt.assert_not_called()
        self.assertFalse(path.exists())

    def test_close_stops_active_worker_before_removing_session(self):
        path = Path(self.app.temp.name)
        self.app.process = MagicMock()
        self.app.process.is_alive.return_value = False
        self.app.cancel = MagicMock()
        self.app.events = MagicMock()
        process, cancel, events = self.app.process, self.app.cancel, self.app.events
        self.app.close()
        cancel.set.assert_called_once()
        process.terminate.assert_called_once()
        process.close.assert_called_once()
        events.close.assert_called_once()
        self.assertFalse(path.exists())

    def test_new_app_has_no_previous_session_rows(self):
        self.app.store.add([VIDEO])
        self.app.store.update(VIDEO, source='Hello', vi='Xin chào', status='Hoàn tất')
        self.app.copy_excel()
        copied = self.root.clipboard_get()
        self.app.close()
        self.root = tk.Tk()
        self.app = App(self.root)
        self.assertEqual(self.app.store.count(), 0)
        self.assertEqual(self.root.clipboard_get(), copied)

    def test_free_translation_starts_without_credentials(self):
        self.app.links.insert('1.0', f'https://youtu.be/{VIDEO}')
        with patch.object(self.app, 'launch') as launch:
            self.app.start()
            launch.assert_called_once_with([(VIDEO, '')])
        self.assertFalse(hasattr(self.app, 'api_key'))


if __name__ == '__main__':
    unittest.main()
