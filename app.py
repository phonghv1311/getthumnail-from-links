"""Thumbnail Studio — native Windows desktop entry point."""
import multiprocessing as mp
from pathlib import Path
import queue
import tempfile
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from core import Store, preflight, excel_cell, FINISHED_STATUSES, RETRYABLE_STATUSES
from settings import APP_NAME, APP_VERSION, BatchOptions, resource_path
from worker import run_batch

BG = '#F3F6FA'
INK = '#152B3C'
MUTED = '#536779'
ACCENT = '#087E80'
BORDER = '#D8E2EA'


class App:
    def __init__(self, root):
        self.root = root
        root.title(f'{APP_NAME} {APP_VERSION} • Dịch miễn phí')
        assets = resource_path('assets')
        root.iconbitmap(default=str(assets / 'app.ico'))
        root.geometry('1360x880')
        root.minsize(1040, 820)
        root.configure(bg=BG)
        self.temp = tempfile.TemporaryDirectory(prefix='thumbnail-studio-')
        self.cache_path = str(Path(self.temp.name) / 'session.db')
        self.store = Store(self.cache_path)
        self.process = None
        self.done_signal = False
        self.active_ids = []
        self.finished = 0
        self.started = 0
        self.stopping = False
        self.closing = False
        self.copy_refresh_timer = None
        self._style()
        self._layout()
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.bind('<Control-Return>', lambda e: self.start())
        self.poll_timer = root.after(100, self.poll)

    def _style(self):
        s = ttk.Style()
        s.theme_use('clam')
        s.configure('.', font=('Segoe UI', 10), background=BG, foreground=INK)
        s.configure('TButton', padding=(15, 9), background='#E7EEF3', borderwidth=0)
        s.map('TButton', background=[('active', '#D7E4ED')])
        s.configure('Primary.TButton', background=ACCENT, foreground='white', padding=(22, 11))
        s.map('Primary.TButton', background=[('disabled', '#A1B5BB'), ('active', '#066467')], foreground=[('disabled', '#FFFFFF')])
        s.configure('TCombobox', padding=6, fieldbackground='white')
        s.configure('TProgressbar', background=ACCENT, troughcolor='#E1EAF0', borderwidth=0)
        s.configure('Treeview', rowheight=34, background='white', fieldbackground='white', borderwidth=0)
        s.configure('Treeview.Heading', background='#EDF3F7', foreground=MUTED, font=('Segoe UI', 9, 'bold'), padding=8)
        s.map('Treeview', background=[('selected', '#D9F0EE')], foreground=[('selected', INK)])
        s.configure('White.TCheckbutton', background='white')

    def label(self, parent, text, size=10, color=INK, bold=False, **kw):
        return tk.Label(parent, text=text, font=('Segoe UI', size, 'bold' if bold else 'normal'),
                        bg=parent.cget('bg'), fg=color, anchor='w', **kw)

    def card(self, parent):
        return tk.Frame(parent, bg='white', highlightbackground=BORDER, highlightthickness=1)

    def text_box(self, parent, height=4, readonly=False):
        box = tk.Text(parent, width=1, height=height, wrap='word', font=('Segoe UI', 11),
                      bg='#F8FAFC', fg=INK, relief='flat', padx=12, pady=10,
                      highlightthickness=1, highlightbackground=BORDER,
                      highlightcolor=ACCENT, insertbackground=INK, undo=not readonly)
        if readonly:
            box.configure(state='disabled')
        return box

    def _layout(self):
        shell = tk.Frame(self.root, bg=BG)
        shell.pack(fill='both', expand=True, padx=24, pady=12)
        head = tk.Frame(shell, bg=BG)
        head.pack(fill='x', pady=(0, 8))
        self.label(head, 'THUMBNAIL / STUDIO', 10, ACCENT, True).pack(anchor='w')
        self.label(head, 'Từ thumbnail đến bản dịch.', 24, bold=True).pack(anchor='w', pady=(4, 2))
        self.label(head, 'Đọc chữ trên ảnh YouTube · Dịch tiếng Việt miễn phí', 11, MUTED).pack(anchor='w')

        body = tk.Frame(shell, bg=BG)
        body.pack(fill='both', expand=True)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, minsize=350)
        body.columnconfigure(1, weight=1, minsize=600)
        self.controls_panel = tk.Frame(body, bg=BG, width=350)
        self.controls_panel.grid(row=0, column=0, sticky='nsew', padx=(0, 16))
        self.controls_panel.pack_propagate(False)
        controls_footer = tk.Frame(self.controls_panel, bg=BG)
        controls_footer.pack(side='bottom', fill='x')
        input_card = self.card(self.controls_panel)
        input_card.pack(fill='both', expand=True, pady=(0, 10))
        area = tk.Frame(input_card, bg='white')
        area.pack(fill='both', expand=True, padx=18, pady=14)
        self.label(area, '01   Thêm video', 13, bold=True).pack(anchor='w')
        self.label(area, 'Dán mỗi link một dòng. Tối đa 500 link/lượt.', 9, MUTED, wraplength=300).pack(anchor='w', pady=(4, 9))
        self.links = self.text_box(area, 5)
        self.links.pack(fill='both', expand=True)
        self.links.bind('<KeyRelease>', self.schedule_validate)
        self.links.bind('<<Paste>>', self.schedule_validate)
        line = tk.Frame(area, bg='white')
        line.pack(side='bottom', fill='x', pady=(10, 0))
        ttk.Button(line, text='Dán clipboard', command=self.paste).pack(side='left')
        ttk.Button(line, text='Kiểm tra link', command=lambda: self.validate(True)).pack(side='left', padx=8)
        self.input_info = self.label(area, 'Sẵn sàng nhận link YouTube.', 9, MUTED, wraplength=300, justify='left')
        self.input_info.pack(side='bottom', anchor='w', pady=(8, 0))
        self.links.pack_forget()
        self.links.pack(fill='both', expand=True)

        settings = self.card(controls_footer)
        settings.pack(fill='x', pady=(0, 10))
        form = tk.Frame(settings, bg='white')
        form.pack(fill='both', expand=True, padx=18, pady=14)
        self.label(form, '02   Thiết lập xử lý', 13, bold=True).pack(anchor='w')
        self.label(form, 'Google Translate · miễn phí, không cần key', 10, ACCENT, True, wraplength=300, justify='left').pack(anchor='w', pady=(10, 5))
        self.label(form, 'Chữ OCR được gửi tới Google qua Internet.', 9, MUTED, wraplength=300, justify='left').pack(anchor='w')
        self.mode = tk.StringVar(value='Auto')
        self.label(form, 'Thiết bị OCR', 9, MUTED).pack(anchor='w', pady=(12, 4))
        mode_control = ttk.Combobox(form, textvariable=self.mode, values=['Auto', 'CPU'], state='readonly', width=16)
        mode_control.pack(anchor='w')
        self.setting_widgets = [mode_control]
        self.ocr_only = tk.BooleanVar(value=False)
        check = ttk.Checkbutton(form, text='Chỉ lấy chữ OCR (không gửi đi dịch)', variable=self.ocr_only,
                                style='White.TCheckbutton')
        check.pack(anchor='w', pady=(12, 0))
        self.setting_widgets.append(check)
        self.label(form, 'Dịch nền, không mở ứng dụng khác.\nDịch vụ miễn phí có thể giới hạn tốc độ.', 9, MUTED, justify='left').pack(anchor='w', pady=(6, 0))

        actions = tk.Frame(controls_footer, bg=BG)
        actions.pack(fill='x')
        self.start_btn = ttk.Button(actions, text='Bắt đầu xử lý  →', style='Primary.TButton', command=self.start)
        self.start_btn.pack(side='left', fill='x', expand=True)
        self.stop_btn = ttk.Button(actions, text='Dừng', command=self.stop, state='disabled')
        self.stop_btn.pack(side='right', padx=(8, 0))
        self.retry_btn = ttk.Button(controls_footer, text='Thử lại / dịch phần còn thiếu', command=self.retry)
        self.retry_btn.pack(fill='x', pady=(8, 0))

        progress_row = tk.Frame(controls_footer, bg=BG)
        progress_row.pack(fill='x', pady=(12, 0))
        self.status = self.label(progress_row, 'Sẵn sàng · Chưa có tác vụ', 10, bold=True, wraplength=330, justify='left')
        self.status.pack(anchor='w')
        self.device = self.label(progress_row, 'AUTO GPU / CPU   •   1 ảnh tại một thời điểm', 9, MUTED, wraplength=330, justify='left')
        self.device.pack(anchor='w', pady=(5, 0))
        self.progress = ttk.Progressbar(controls_footer, maximum=100)
        self.progress.pack(fill='x', pady=(8, 14), ipady=2)

        results = self.card(body)
        results.grid(row=0, column=1, sticky='nsew')
        self.results_panel = results
        bar = tk.Frame(results, bg='white')
        bar.pack(fill='x', padx=16, pady=(12, 8))
        self.label(bar, '03   Kết quả theo thứ tự link', 13, bold=True).pack(side='left')
        result_actions = tk.Frame(results, bg='white')
        result_actions.pack(fill='x', padx=16, pady=(0, 8))
        ttk.Button(result_actions, text='Xuất CSV', command=self.export).pack(side='right')
        self.copy_excel_btn = ttk.Button(result_actions, text='Sao chép tất cả → Excel', command=self.copy_excel)
        self.copy_excel_btn.pack(side='left')
        self.count = self.label(bar, '0 video', 9, MUTED)
        self.count.pack(side='right')
        content = tk.Frame(results, bg='white')
        content.pack(fill='both', expand=True)
        content.columnconfigure(0, weight=1)
        content.rowconfigure(0, weight=1, uniform='result_zones')
        content.rowconfigure(2, weight=2, uniform='result_zones')
        table_frame = tk.Frame(content, bg='white')
        table_frame.grid(row=0, column=0, sticky='nsew', padx=12)
        self.table_frame = table_frame
        self.table = ttk.Treeview(table_frame, columns=('number', 'video', 'source', 'vi', 'status'),
                                  show='headings', height=3, selectmode='browse')
        for name, title, width in [('number', 'STT', 52), ('video', 'YOUTUBE URL', 200),
                                   ('source', 'CHỮ THUMBNAIL', 300), ('vi', 'BẢN DỊCH TIẾNG VIỆT', 300),
                                   ('status', 'TRẠNG THÁI', 150)]:
            self.table.heading(name, text=title)
            self.table.column(name, width=width, minwidth=45 if name == 'number' else 100,
                              stretch=name in ('source', 'vi'), anchor='center' if name == 'number' else 'w')
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        self.table.grid(row=0, column=0, sticky='nsew')
        scroll = ttk.Scrollbar(table_frame, orient='vertical', command=self.table.yview)
        scroll.grid(row=0, column=1, sticky='ns')
        horizontal = ttk.Scrollbar(table_frame, orient='horizontal', command=self.table.xview)
        horizontal.grid(row=1, column=0, sticky='ew')
        self.table.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        self.table.bind('<Control-c>', lambda e: self.copy_excel())
        self.table.tag_configure('error', foreground='#B42318')
        self.table.bind('<<TreeviewSelect>>', lambda e: self.show_detail())
        detail = tk.Frame(content, bg='white')
        detail.grid(row=2, column=0, sticky='nsew', padx=16, pady=(8, 12))
        self.titles_panel = detail
        detail.columnconfigure((0, 1), weight=1)
        detail.rowconfigure(1, weight=1)
        previews = []
        for col in (0, 1):
            frame = tk.Frame(detail, bg='white')
            frame.grid(row=1, column=col, sticky='nsew', padx=(0, 8) if col == 0 else (8, 0))
            frame.columnconfigure(0, weight=1)
            frame.rowconfigure(0, weight=1)
            box = self.text_box(frame, 2, True)
            box.configure(wrap='none')
            box.grid(row=0, column=0, sticky='nsew')
            vertical = ttk.Scrollbar(frame, orient='vertical', command=box.yview)
            vertical.grid(row=0, column=1, sticky='ns')
            horizontal = ttk.Scrollbar(frame, orient='horizontal', command=box.xview)
            horizontal.grid(row=1, column=0, sticky='ew')
            box.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
            previews.append(box)
        self.source_box, self.vi_box = previews
        for col, title, box, column in [(0, 'Chữ gốc · toàn bộ', self.source_box, 'source'),
                                        (1, 'Tiếng Việt · toàn bộ', self.vi_box, 'vi')]:
            strip = tk.Frame(detail, bg='white')
            strip.grid(row=0, column=col, sticky='ew', padx=(0, 8) if col == 0 else (8, 0))
            self.label(strip, title, 9, MUTED, True).pack(side='left')
            ttk.Button(strip, text='Sao chép', command=lambda c=column: self.copy_excel((c,), False)).pack(side='right', pady=(0, 5))
        self.detail_status = self.label(content, 'Mỗi thumbnail một hàng. Sao chép tất cả rồi Ctrl+V vào Excel. Đóng app tự xóa dữ liệu phiên.', 9, MUTED, wraplength=1050)
        self.detail_status.grid(row=1, column=0, sticky='w', padx=16, pady=(5, 0))
        results.bind('<Configure>', lambda e: self.detail_status.configure(wraplength=max(300, e.width - 32)))

    def paste(self):
        try:
            text = self.root.clipboard_get()
            self.links.delete('1.0', 'end')
            self.links.insert('1.0', text)
            self.validate()
        except tk.TclError:
            self.input_info.config(text='Clipboard chưa có văn bản.', fg='#B42318')

    def schedule_validate(self, event=None):
        if getattr(self, 'validation_timer', None):
            self.root.after_cancel(self.validation_timer)
        self.validation_timer = self.root.after(200, self.validate)

    def validate(self, show=False):
        self.validation_timer = None
        try:
            result = preflight(self.links.get('1.0', 'end'))
            msg = f'{len(result.unique)} link mới  ·  {len(result.duplicates)} trùng (sẽ bỏ qua)  ·  {len(result.invalid)} không hợp lệ'
            self.input_info.config(text=msg, fg='#9A4D0A' if result.duplicates or result.invalid else ACCENT)
            if show:
                messagebox.showinfo('Kiểm tra link', msg + '\n\n' + '\n'.join((result.duplicates + result.invalid)[:12]))
            return result
        except ValueError as error:
            self.input_info.config(text=str(error), fg='#B42318')
            if show:
                messagebox.showwarning('Kiểm tra link', str(error))

    def start(self):
        if self.process:
            return
        result = self.validate()
        if result is None:
            return
        if not result.unique:
            messagebox.showinfo('Chưa có link hợp lệ', 'Dán link YouTube hợp lệ để bắt đầu lượt mới. Dữ liệu hiện tại chưa bị xóa.')
            return
        if result.duplicates or result.invalid:
            msg = f'Phát hiện {len(result.duplicates)} link trùng và {len(result.invalid)} link không hợp lệ.\nCác link này sẽ được bỏ qua trước khi tải ảnh hoặc gọi API dịch.\n\n'
            msg += '\n'.join((result.duplicates + result.invalid)[:10])
            msg += f'\n\nTiếp tục xử lý {len(result.unique)} video mới?'
            if not messagebox.askokcancel('Kiểm tra trước khi chạy', msg):
                return
        self.reset_batch(result.unique)
        for identity in result.unique:
            self.refresh_row(identity)
        self.launch([(i, '') for i in result.unique])

    def reset_batch(self, ids):
        self.store.replace_batch(ids)
        if self.copy_refresh_timer is not None:
            self.root.after_cancel(self.copy_refresh_timer)
            self.copy_refresh_timer = None
        children = self.table.get_children()
        if children:
            self.table.delete(*children)
        self.refresh_copy_panels()
        self.active_ids = []
        self.finished = 0
        self.progress['value'] = 0
        self.count.config(text=f'{self.store.count()} video trong lượt')
        self.detail_status.config(text='Lượt mới: đã xóa kết quả và cache của lượt trước.', fg=MUTED)
        self.device.config(text=f'{self.mode.get()} · Chờ xử lý')

    def retry(self):
        if self.process:
            return
        jobs = [(r[0], r[2]) for r in self.store.rows() if r[1] in RETRYABLE_STATUSES]
        if not jobs:
            messagebox.showinfo('Không có video cần thử lại', 'Các video đã hoàn tất sẽ không được xử lý lại.')
            return
        self.launch(jobs)

    def launch(self, jobs):
        self.active_ids = [i for i, _ in jobs]
        self.finished = 0
        self.started = time.monotonic()
        self.done_signal = False
        self.stopping = False
        self.events = mp.Queue(maxsize=16)
        self.cancel = mp.Event()
        options = BatchOptions(mode=self.mode.get(), ocr_only=self.ocr_only.get(), cache_path=self.cache_path)
        self.process = mp.Process(target=run_batch, args=(jobs, options, self.events, self.cancel))
        self.process.start()
        self.start_btn.configure(state='disabled')
        self.retry_btn.configure(state='disabled')
        self.stop_btn.configure(state='normal', text='Dừng')
        for widget in self.setting_widgets:
            widget.configure(state='disabled')
        for identity in self.active_ids:
            self.store.update(identity, status='Chờ xử lý', error='')
            self.refresh_row(identity)
        self.progress['value'] = 0
        self.status.config(text=f'0/{len(jobs)} video · Khởi động')

    def refresh_row(self, identity):
        row = self.store.get(identity)
        exists = self.table.exists(identity)
        number = self.table.item(identity, 'values')[0] if exists else len(self.table.get_children()) + 1
        values = (number, f'https://www.youtube.com/watch?v={row[0]}', excel_cell(row[2]), excel_cell(row[3]), row[1])
        if exists:
            self.table.item(identity, values=values, tags=('error',) if row[1] == 'Lỗi' else ())
        else:
            self.table.insert('', 'end', iid=identity, values=values)
        self.count.config(text=f'{self.store.count()} video trong lượt')
        if not self.table.selection():
            self.table.selection_set(identity)
        if identity in self.table.selection():
            self.show_detail()
        if self.copy_refresh_timer is None:
            self.copy_refresh_timer = self.root.after(100, self.refresh_copy_panels)

    def show_detail(self):
        selected = self.table.selection()
        if not selected:
            return
        row = self.store.get(selected[0])
        if row is None:
            return
        self.detail_status.config(text=row[4] or f'https://www.youtube.com/watch?v={row[0]}  ·  {row[1]}',
                                  fg='#B42318' if row[4] else MUTED)

    def refresh_copy_panels(self):
        if self.copy_refresh_timer is not None:
            self.root.after_cancel(self.copy_refresh_timer)
        self.copy_refresh_timer = None
        rows = list(self.store.rows())
        for box, index in [(self.source_box, 2), (self.vi_box, 3)]:
            yview = box.yview()[0]
            box.configure(state='normal')
            box.delete('1.0', 'end')
            box.insert('1.0', '\n'.join(excel_cell(row[index]) for row in rows))
            box.configure(state='disabled')
            box.yview_moveto(yview)

    def copy_excel(self, columns=('number', 'url', 'source', 'vi', 'status', 'error'), headers=False):
        if not self.store.count():
            self.detail_status.config(text='Chưa có video để sao chép.', fg=MUTED)
            return 'break'
        value = self.store.clipboard_text(columns, headers)
        self.root.clipboard_clear()
        self.root.clipboard_append(value)
        self.detail_status.config(text=f'Đã sao chép {self.store.count()} hàng theo thứ tự link. Ctrl+V vào Excel.', fg=ACCENT)
        return 'break'

    def stop(self):
        if not self.process:
            return
        if self.stopping:
            self.process.terminate()
            self.status.config(text='Đang kết thúc tiến trình…')
            return
        self.stopping = True
        self.cancel.set()
        self.stop_btn.configure(text='Dừng ngay')
        self.status.config(text='Đang dừng · Có thể mất tối đa 25 giây khi đang kết nối mạng.')

    def poll(self):
        if self.process:
            for _ in range(80):
                try:
                    event = self.events.get_nowait()
                except queue.Empty:
                    break
                kind = event[0]
                if kind == 'done':
                    self.done_signal = True
                elif kind == 'device':
                    self.device.config(text=event[1] + '   •   OCR batch = 1')
                elif kind == 'stage':
                    self.store.update(event[1], status=event[2])
                    self.refresh_row(event[1])
                    if not self.stopping:
                        self.status.config(text=f'{self.finished}/{len(self.active_ids)} video · {event[2]}')
                elif kind == 'source':
                    self.store.update(event[1], source=event[2])
                    self.refresh_row(event[1])
                elif kind == 'stopped':
                    self.store.update(event[1], status='Đã dừng')
                    self.refresh_row(event[1])
                elif kind == 'result':
                    _, identity, status, source, vi, error = event
                    self.store.update(identity, status=status, source=source, vi=vi, error=error)
                    self.refresh_row(identity)
                    self.finished += 1
                    self.progress['value'] = self.finished / len(self.active_ids) * 100
            if not self.process.is_alive():
                self.finish()
        if not self.closing:
            self.poll_timer = self.root.after(100, self.poll)

    def finish(self):
        self.process.join(timeout=0)
        # The child flushes its bounded queue before exiting. Drain remaining events next tick.
        if not self.done_signal and self.process.exitcode == 0 and not self.events.empty():
            return
        for identity in self.active_ids:
            row = self.store.get(identity)
            if row[1] not in FINISHED_STATUSES:
                self.store.update(identity, status='Đã dừng', error='' if self.stopping else 'Tiến trình dừng ngoài dự kiến; hãy thử lại.')
                self.refresh_row(identity)
        errors = sum(self.store.get(i)[1] == 'Lỗi' for i in self.active_ids)
        elapsed = int(time.monotonic() - self.started)
        self.status.config(text=f'{"Đã dừng" if self.stopping or not self.done_signal else "Đã xử lý"} · {self.finished}/{len(self.active_ids)} video · {errors} lỗi · {elapsed}s')
        self.process.close()
        self.process = None
        self.events.close()
        self.start_btn.configure(state='normal')
        self.retry_btn.configure(state='normal')
        self.stop_btn.configure(state='disabled', text='Dừng')
        for widget in self.setting_widgets:
            widget.configure(state='readonly' if isinstance(widget, ttk.Combobox) else 'normal')
        self.validate()

    def export(self):
        if not self.store.ids():
            messagebox.showinfo('Chưa có kết quả', 'Thêm video và chạy xử lý trước khi xuất CSV.')
            return
        path = filedialog.asksaveasfilename(defaultextension='.csv', initialfile='thumbnail-results.csv',
                                          filetypes=[('CSV UTF-8', '*.csv')])
        if path:
            try:
                self.store.export(path)
                messagebox.showinfo('Đã xuất CSV', 'Đã lưu kết quả hiện tại, gồm chữ gốc, bản dịch và trạng thái.')
            except OSError:
                messagebox.showerror('Không lưu được', 'Đóng file nếu đang mở trong Excel và kiểm tra quyền ghi thư mục.')

    def close(self):
        if self.closing:
            return
        self.closing = True
        for name in ('poll_timer', 'validation_timer', 'copy_refresh_timer'):
            timer = getattr(self, name, None)
            if timer is not None:
                self.root.after_cancel(timer)
        if self.process:
            self.cancel.set()
            self.process.terminate()
            self.process.join(timeout=2)
            if self.process.is_alive():
                self.process.kill()
                self.process.join(timeout=2)
            self.events.close()
            self.process.close()
        self.store.db.close()
        self.temp.cleanup()
        self.root.destroy()


if __name__ == '__main__':
    mp.freeze_support()
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('ThumbnailStudio.Free')
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    App(tk.Tk()).root.mainloop()
