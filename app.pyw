import ctypes
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from tkinter import messagebox, ttk
import traceback
from urllib.parse import urlsplit
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
TITLE = '단축키 관리자'
DATA = ROOT / 'data'
SETTINGS = DATA / 'shortcuts.json'
LAST_GOOD = DATA / 'shortcuts.last-good.json'
DEFAULTS = json.loads((ROOT / 'defaults.json').read_text(encoding='utf-8'))
BUILTINS = {row['action']: row['code'] for row in DEFAULTS if row['action']}
KINDS = {'문자 입력': 'text', '키 조합': 'key', '키 두 번': 'double',
         'Ctrl을 누른 상태의 키 조합': 'ctrl', '자동 실행 (밀리초)': 'timer'}
TRIGGERS = {value: key for key, value in KINDS.items()}
AHK = Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'AutoHotkey/v2/AutoHotkey64.exe'
NODE = shutil.which('node.exe') or str(Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'nodejs/node.exe')
HIDDEN = subprocess.CREATE_NO_WINDOW
BG, WHITE, INK, MUTED, LINE, BLUE = '#f1f4f8', '#ffffff', '#15243b', '#52637c', '#e2e9f2', '#2259ce'


def write_atomic(path, value):
    temp = path.with_name(path.name + '.tmp')
    temp.write_text(value, encoding='utf-8', newline='\n')
    for attempt in range(4):
        try:
            temp.replace(path)
            return
        except PermissionError:
            if attempt == 3:
                raise
            time.sleep(0.025)


def checked(command):
    result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8',
                            errors='replace', creationflags=HIDDEN, timeout=10)
    if result.returncode:
        raise ValueError((result.stderr or result.stdout).strip() or f'종료 코드 {result.returncode}')


def validate(rows):
    signatures = {}
    ids = set()
    for row in rows:
        id = row['id']
        if not re.fullmatch(r'[a-zA-Z0-9_]{1,64}', id) or id in ids:
            raise ValueError('단축키 ID가 올바르지 않거나 중복되었습니다.')
        ids.add(id)
        label, trigger, kind = (row[key] for key in ('label', 'trigger', 'kind'))
        if kind not in TRIGGERS or not isinstance(row['enabled'], bool) or row['action'] not in (*BUILTINS, ''):
            raise ValueError('단축키 설정 형식이 올바르지 않습니다.')
        if not label.strip() or not row['code'].strip():
            raise ValueError('설명과 JavaScript를 입력하세요.')
        if kind == 'text':
            if not re.fullmatch(r"[a-zA-Z0-9;\[\]'.,/_-]{1,24}", trigger):
                raise ValueError('문자 단축키는 영문, 숫자 및 ; [ ] \' . , / _ - 를 사용할 수 있습니다.')
        elif kind == 'timer':
            if not trigger.isdecimal() or not 300 <= int(trigger) <= 3600000:
                raise ValueError('자동 실행 간격은 300~3600000밀리초 사이로 입력하세요.')
        elif not re.fullmatch(r'[~*$^!+#<>]*[a-zA-Z0-9]+(?: & [a-zA-Z0-9]+)?', trigger):
            raise ValueError('AutoHotkey 키 이름이나 조합을 입력하세요. 예: F6, ^!k, Delete & PgUp')
        if kind == 'double' and ' & ' in trigger:
            raise ValueError('두 번 누르기는 키 하나를 지정하세요. 예: F8')
        if kind != 'timer' and row['enabled']:
            base = trigger.lower().lstrip('~*$')
            modifiers = re.match(r'[\^!+#]+', base)
            if modifiers:
                base = ''.join(sorted(modifiers[0])) + base[modifiers.end():]
            signature = ('text' if kind == 'text' else 'key', base)
            if signature in signatures:
                raise ValueError(f'이미 켜져 있는 단축키입니다. 먼저 끄세요. ({signatures[signature]})')
            signatures[signature] = label


def ahk_string(value):
    return '"' + value.replace('`', '``').replace('"', '`"').replace('\r', '`r').replace('\n', '`n') + '"'


def site_profile():
    profile = DATA / 'sites.json'
    if not profile.exists():
        return {}, ''
    try:
        urls = json.loads(profile.read_text(encoding='utf-8-sig'))
        if not isinstance(urls, dict):
            raise ValueError('JSON 객체가 필요합니다.')
    except (OSError, ValueError) as err:
        return {}, f'sites.json: {err}'
    valid = {}
    invalid = []
    for key in ('jenkins', 'dev', 'portal', 'mobile'):
        url = urls.get(key)
        if not url:
            continue
        try:
            if not isinstance(url, str) or not re.fullmatch(r'https?://[^"\s]+', url):
                raise ValueError
            parsed = urlsplit(url)
            if not parsed.hostname or parsed.username or parsed.password or parsed.port == 0:
                raise ValueError
        except ValueError:
            invalid.append(key)
            continue
        valid[key] = url
    return valid, 'sites.json에서 잘못된 주소: ' + ', '.join(invalid) if invalid else ''


def load_rows():
    sites, site_warning = site_profile()
    errors = [site_warning] if site_warning else []
    candidates = (SETTINGS, LAST_GOOD) if SETTINGS.exists() or LAST_GOOD.exists() else ()
    for path in candidates:
        if not path.exists():
            continue
        try:
            rows = json.loads(path.read_text(encoding='utf-8'))
            validate(rows)
            return rows, '\n'.join(errors)
        except (OSError, KeyError, TypeError, ValueError) as err:
            errors.append(f'{path.name}: {err}')
    rows = [dict(row, enabled=False) if row['action'] in ('jenkins', 'dev', 'portal', 'mobile')
            and row['action'] not in sites else row.copy() for row in DEFAULTS]
    return rows, '\n'.join(errors)


def engine_source(rows):
    engine = (ROOT / 'engine.ahk').read_text(encoding='utf-8')
    native = (ROOT / 'native.ahk').read_text(encoding='utf-8')
    init = [engine, *(f'actions["{name}"] := Action_{name}' for name in BUILTINS)]
    init.extend(f'sites["{name}"] := {ahk_string(url)}' for name, url in site_profile()[0].items())
    keys = []
    delete_combos = []
    ctrl_combos = []
    for row in rows:
        id, trigger, kind, action = (row[key] for key in ('id', 'trigger', 'kind', 'action'))
        active = f'IsOn("{id}")'
        fast = action in BUILTINS and row['code'] == BUILTINS[action]
        invoke = f'Invoke("{id}", "{action if fast else ""}")'
        if kind == 'timer':
            init.append(f'SetTimer (() => {invoke}), {int(trigger)}')
            continue
        if kind == 'key' and trigger.lower().startswith('delete & '):
            delete_combos.append(active)
        if kind == 'ctrl':
            if trigger.lower().startswith('s & '):
                ctrl_combos.append(active)
            active = f'{active} && GetKeyState("Ctrl", "P")'
        if kind == 'text':
            trigger = ':*:' + trigger
        if kind == 'double':
            trigger = '$' + trigger.lstrip('$')
            invoke = f'if DoublePress("{id}")\n        {invoke}'
        keys.extend([f'#HotIf {active}', f'{trigger}::\n{{\n    {invoke}\n}}'])
    if delete_combos:
        keys.extend(['#HotIf ' + ' || '.join(delete_combos), '*Delete::Send "{Blind}{Delete}"'])
    if ctrl_combos:
        keys.extend(['#HotIf GetKeyState("Ctrl", "P") && (' + ' || '.join(ctrl_combos) + ')', '$s::Send "^s"'])
    init.append('FileAppend("ready", state "\\ready", "UTF-8-RAW")')
    return '\n'.join([*init, '', *keys, '#HotIf', '', native])


class Engine:
    def __init__(self):
        self.process = None
        self.temp = None
        self.heartbeat = None
        self.progress_at = 0

    def prepare(self, rows):
        validate(rows)
        temp = tempfile.TemporaryDirectory(prefix='ShortcutDesk-')
        directory = Path(temp.name)
        try:
            self.write_flags(directory, rows)
            for row in rows:
                (directory / (row['id'] + '.js')).write_text(row['code'], encoding='utf-8')
            script = directory / 'engine.ahk'
            script.write_text(engine_source(rows), encoding='utf-8-sig')
            checked([str(AHK), '/ErrorStdOut=UTF-8', '/Validate', str(script)])
            return temp
        except Exception:
            temp.cleanup()
            raise

    @staticmethod
    def write_flags(directory, rows):
        write_atomic(directory / 'enabled.txt', '\n'.join(row['id'] for row in rows if row['enabled']))

    def start(self, temp):
        self.temp = temp
        directory = Path(temp.name)
        with (directory / 'engine.log').open('wb') as log:
            self.process = subprocess.Popen([str(AHK), '/ErrorStdOut=UTF-8', str(directory / 'engine.ahk'),
                                             str(os.getpid()), NODE, str(ROOT / 'runner.cjs'),
                                             str(ROOT / 'find-chrome-tab.ps1')],
                                            creationflags=HIDDEN, cwd=directory, stdin=subprocess.DEVNULL,
                                            stdout=log, stderr=log)
        self.heartbeat = None
        self.progress_at = time.monotonic()

    def health(self):
        if not self.process:
            return 'stopped'
        if self.process.poll() is not None:
            return 'exited'
        directory = Path(self.temp.name)
        try:
            stamp = (directory / 'heartbeat').stat().st_mtime_ns
        except OSError:
            stamp = None
        if stamp != self.heartbeat:
            self.heartbeat = stamp
            self.progress_at = time.monotonic()
        if time.monotonic() - self.progress_at >= 18:
            return 'stalled'
        return 'ready' if (directory / 'ready').exists() and stamp else 'starting'

    def diagnostics(self):
        if not self.temp:
            return ''
        path = Path(self.temp.name) / 'engine.log'
        return path.read_text(encoding='utf-8', errors='replace').strip() if path.exists() else ''

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            self.process.wait(timeout=4)
        if self.temp:
            try:
                self.temp.cleanup()
            except OSError:
                pass
        self.process = self.temp = None


def display_trigger(row):
    key = row['trigger']
    kind = row['kind']
    if kind == 'text':
        return key
    if kind == 'timer':
        return '자동'
    prefix = 'Ctrl + ' if kind == 'ctrl' else ''
    key = key.lstrip('~*$')
    names = {'^': 'Ctrl', '!': 'Alt', '+': 'Shift', '#': 'Win'}
    while key and key[0] in names:
        prefix += names[key[0]] + ' + '
        key = key[1:]
    key = ' + '.join(part.upper() if len(part) == 1 else part for part in key.split(' & '))
    return prefix + key + (' × 2' if kind == 'double' else '')


class App:
    def __init__(self, window, rows, preview=False, warning=''):
        self.window, self.rows, self.preview = window, rows, preview
        self.engine = Engine()
        self.retry_at = 0
        self.error = ''
        self.warning = warning
        self.switches = {}
        window.title(TITLE)
        window.geometry('900x680')
        window.minsize(730, 460)
        window.configure(bg=BG)
        window.option_add('*Font', ('맑은 고딕', 10))
        window.protocol('WM_DELETE_WINDOW', window.iconify)
        menu = tk.Menu(window)
        file_menu = tk.Menu(menu, tearoff=False)
        file_menu.add_command(label='단축키 엔진 다시 시작', command=self.restart)
        file_menu.add_command(label='최근 오류 보기', command=self.show_errors)
        file_menu.add_separator()
        file_menu.add_command(label='앱 종료 (자동 복구 시 다시 켜짐)', command=self.close)
        menu.add_cascade(label='관리', menu=file_menu)
        window.config(menu=menu)

        header = tk.Frame(window, bg=BG)
        header.pack(fill='x', padx=28, pady=(19, 13))
        tk.Label(header, text=TITLE, bg=BG, fg=INK, font=('맑은 고딕', 22, 'bold')).pack(side='left')
        self.add_button(header, '+ 단축키 등록', lambda: self.edit(None), BLUE, WHITE).pack(side='right')

        toolbar = tk.Frame(window, bg=BG)
        toolbar.pack(fill='x', padx=28, pady=(0, 10))
        self.status = tk.Label(toolbar, bg=BG, fg=MUTED, anchor='w')
        self.status.pack(side='left')
        self.search = tk.StringVar()
        ttk.Entry(toolbar, textvariable=self.search, width=23).pack(side='right', padx=(8, 0), ipady=3)
        tk.Label(toolbar, text='검색', bg=BG, fg=MUTED).pack(side='right')
        self.search.trace_add('write', lambda *_: self.render(reset=True))

        card = tk.Frame(window, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill='both', expand=True, padx=28, pady=(0, 22))
        headings = tk.Frame(card, bg='#eaf0fa')
        headings.pack(fill='x')
        self.columns(headings)
        for column, title in enumerate(('단축키', '동작', '상태', '')):
            tk.Label(headings, text=title, bg='#eaf0fa', fg=MUTED, anchor='w').grid(
                row=0, column=column, sticky='ew', padx=(15, 0), pady=9)
        self.canvas = tk.Canvas(card, bg=WHITE, highlightthickness=0, yscrollincrement=22)
        scrollbar = ttk.Scrollbar(card, orient='vertical', command=self.canvas.yview)
        scrollbar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.listing = tk.Frame(self.canvas, bg=WHITE)
        self.canvas_id = self.canvas.create_window(0, 0, window=self.listing, anchor='nw')
        self.canvas.bind('<Configure>', lambda event: self.canvas.itemconfigure(self.canvas_id, width=event.width))
        self.listing.bind('<Configure>', lambda _: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        window.bind('<MouseWheel>', self.scroll)
        self.render()
        if not preview:
            self.restart()
        self.refresh_status()

    @staticmethod
    def columns(frame):
        for col, width in ((0, 172), (1, 285), (2, 93), (3, 84)):
            frame.columnconfigure(col, minsize=width, weight=int(col == 1))

    @staticmethod
    def add_button(parent, label, callback, bg=BG, fg=INK):
        return tk.Button(parent, text=label, command=callback, bg=bg, fg=fg, relief='flat',
                         activebackground=LINE, activeforeground=INK, padx=9, pady=4, cursor='hand2')

    def scroll(self, event):
        self.canvas.yview_scroll(-int(event.delta / 120) * 2, 'units')

    def render(self, reset=False):
        position = 0 if reset else self.canvas.yview()[0]
        for widget in self.listing.winfo_children():
            widget.destroy()
        self.switches.clear()
        query = self.search.get().lower().strip()
        for row in self.rows:
            key = display_trigger(row)
            if query not in f'{key} {row["trigger"]} {row["label"]} {row["source"]}'.lower():
                continue
            frame = tk.Frame(self.listing, bg=WHITE)
            frame.pack(fill='x')
            self.columns(frame)
            tk.Label(frame, text=key, bg=WHITE, fg=BLUE, anchor='w', font=('맑은 고딕', 10, 'bold')).grid(
                row=0, column=0, padx=(15, 6), pady=8, sticky='ew')
            tk.Label(frame, text=row['label'], bg=WHITE, fg=INK, anchor='w', wraplength=390, justify='left').grid(
                row=0, column=1, padx=(15, 6), pady=8, sticky='ew')
            switch = self.add_button(frame, '', lambda id=row['id']: self.toggle(id))
            switch.grid(row=0, column=2, padx=(9, 0), pady=6, sticky='w')
            self.switches[row['id']] = switch
            self.update_switch(row)
            self.add_button(frame, '편집', lambda item=row: self.edit(item)).grid(row=0, column=3, padx=(9, 0), sticky='w')
            tk.Frame(self.listing, bg=LINE, height=1).pack(fill='x')
        if not self.switches:
            tk.Label(self.listing, text='표시할 단축키가 없습니다.', bg=WHITE, fg=MUTED).pack(pady=20)
        self.listing.update_idletasks()
        self.canvas.yview_moveto(position)

    def update_switch(self, row):
        if row['id'] in self.switches:
            self.switches[row['id']].configure(text='● 켜짐' if row['enabled'] else '○ 꺼짐',
                                               bg='#def4e9' if row['enabled'] else BG,
                                               fg='#196442' if row['enabled'] else MUTED)

    def persist(self, rows):
        if not self.preview:
            write_atomic(LAST_GOOD, json.dumps(self.rows, ensure_ascii=False, indent=2) + '\n')
            write_atomic(SETTINGS, json.dumps(rows, ensure_ascii=False, indent=2) + '\n')

    def toggle(self, id):
        rows = [row.copy() for row in self.rows]
        target = next(row for row in rows if row['id'] == id)
        target['enabled'] = not target['enabled']
        if target['enabled'] and target['group']:
            for row in rows:
                if row['group'] == target['group'] and row is not target:
                    row['enabled'] = False
        try:
            validate(rows)
            if self.engine.temp:
                directory = Path(self.engine.temp.name)
                self.engine.write_flags(directory, rows)
            try:
                self.persist(rows)
            except Exception:
                if self.engine.temp:
                    self.engine.write_flags(directory, self.rows)
                raise
        except (ValueError, OSError) as err:
            messagebox.showerror(TITLE, str(err), parent=self.window)
            return
        self.rows = rows
        for row in rows:
            self.update_switch(row)

    def change_rows(self, rows, edited=None):
        previous = self.rows
        updated = self.engine.prepare(rows)
        try:
            if edited:
                checked([NODE, str(ROOT / 'runner.cjs'), str(Path(updated.name) / (edited + '.js')), 'validate'])
            self.persist(rows)
            if not self.preview:
                self.engine.stop()
                self.engine.start(updated)
                self.retry_at = time.monotonic() + 5
            else:
                updated.cleanup()
        except Exception:
            updated.cleanup()
            self.persist(previous)
            if not self.preview and self.engine.health() != 'ready':
                self.restart()
            raise
        self.rows = rows
        self.error = ''
        self.warning = ''
        self.render()

    def edit(self, original):
        if original:
            original = next(row for row in self.rows if row['id'] == original['id'])
        row = original or dict(id='user_' + uuid4().hex, label='', trigger='', kind='text', code='',
                               source='직접 등록', action='', enabled=True, group='')
        editor = tk.Toplevel(self.window, bg=WHITE)
        editor.title('단축키 편집' if original else '단축키 등록')
        editor.geometry('740x560')
        editor.minsize(590, 480)
        editor.transient(self.window)
        editor.grab_set()
        form = tk.Frame(editor, bg=WHITE)
        form.pack(fill='both', expand=True, padx=22, pady=15)
        form.columnconfigure(1, weight=1)
        form.rowconfigure(8, weight=1)
        kind = tk.StringVar(value=TRIGGERS[row['kind']])
        trigger = tk.StringVar(value=row['trigger'])
        label = tk.StringVar(value=row['label'])
        for index, caption in ((0, '입력 방식'), (1, '단축키'), (3, '설명')):
            tk.Label(form, text=caption, bg=WHITE, fg=INK).grid(row=index, column=0, padx=(0, 15), sticky='w')
        ttk.Combobox(form, textvariable=kind, values=list(KINDS), state='readonly').grid(row=0, column=1, pady=4, sticky='ew')
        first = ttk.Entry(form, textvariable=trigger)
        first.grid(row=1, column=1, pady=4, sticky='ew', ipady=3)
        tk.Label(form, text='예: jjj · F7 · ^!x (Ctrl + Alt + X) · Delete & PgUp', bg=WHITE, fg=MUTED).grid(row=2, column=1, sticky='w')
        ttk.Entry(form, textvariable=label).grid(row=3, column=1, pady=5, sticky='ew', ipady=3)
        tk.Label(form, text=row['source'], bg=WHITE, fg=MUTED).grid(row=4, column=1, sticky='w')
        tk.Label(form, text='JavaScript', bg=WHITE, fg=INK, font=('맑은 고딕', 11, 'bold')).grid(row=5, column=0, columnspan=2, sticky='w', pady=(9, 3))
        tk.Label(form, text='await shortcut.open("https://example.com");     await shortcut.notify("완료");', bg=WHITE, fg=MUTED).grid(row=6, column=0, columnspan=2, sticky='w')
        code = tk.Text(form, wrap='none', undo=True, bg='#f5f7fb', fg=INK, font=('Consolas', 11),
                       padx=10, pady=8, relief='flat', height=8)
        code.grid(row=8, column=0, columnspan=2, sticky='nsew', pady=(8, 0))
        code.insert('1.0', row['code'])
        error = tk.Label(form, text='', bg=WHITE, fg='#9f2727', wraplength=650, justify='left', anchor='w')
        error.grid(row=9, column=0, columnspan=2, sticky='ew', pady=(4, 0))

        def save():
            updated = dict(row, kind=KINDS[kind.get()], trigger=trigger.get().strip(), label=label.get().strip(),
                           code=code.get('1.0', 'end-1c').strip())
            rows = [updated if item['id'] == row['id'] else item for item in self.rows]
            if not original:
                rows.append(updated)
            try:
                self.change_rows(rows, updated['id'])
            except (ValueError, OSError, subprocess.SubprocessError) as err:
                error.configure(text=str(err)[:500])
                return
            editor.destroy()

        def remove():
            if not messagebox.askyesno(TITLE, f'“{row["label"]}” 단축키를 삭제할까요?', parent=editor):
                return
            try:
                self.change_rows([item for item in self.rows if item['id'] != row['id']])
            except (ValueError, OSError, subprocess.SubprocessError) as err:
                error.configure(text=str(err)[:500])
                return
            editor.destroy()

        buttons = tk.Frame(form, bg=WHITE)
        buttons.grid(row=10, column=0, columnspan=2, sticky='ew', pady=(10, 0))
        self.add_button(buttons, '저장', save, BLUE, WHITE).pack(side='right')
        self.add_button(buttons, '취소', editor.destroy).pack(side='right', padx=8)
        if original:
            self.add_button(buttons, '삭제', remove, BG, '#9f2727').pack(side='left')
        editor.bind('<Escape>', lambda _: editor.destroy())
        first.focus_set()

    def restart(self):
        if self.preview:
            return
        self.retry_at = time.monotonic() + 5
        try:
            temp = self.engine.prepare(self.rows)
            self.engine.stop()
            self.engine.start(temp)
            self.error = ''
        except (ValueError, OSError, subprocess.SubprocessError) as err:
            self.error = str(err)
            (DATA / 'startup-error.log').write_text(self.error, encoding='utf-8')

    def read_error(self):
        if self.error or self.warning:
            return '\n'.join(filter(None, (self.error, self.warning)))
        if self.engine.temp:
            log = Path(self.engine.temp.name) / 'errors.log'
            if log.exists():
                return '\n'.join(log.read_text(encoding='utf-8', errors='replace').splitlines()[-10:])
        return ''

    def show_errors(self):
        messagebox.showinfo(TITLE, self.read_error() or '최근 오류가 없습니다.', parent=self.window)

    def refresh_status(self):
        health = self.engine.health()
        ready = health == 'ready'
        if health in ('stopped', 'exited', 'stalled') and not self.preview and time.monotonic() >= self.retry_at:
            if health != 'stopped':
                details = self.engine.diagnostics()
                self.warning = f'단축키 엔진이 중단되어 다시 시작했습니다. ({health})'
                if details:
                    self.warning += '\n' + details
            self.restart()
        enabled = sum(row['enabled'] for row in self.rows)
        state = '미리보기' if self.preview else '실행 중' if ready else '시작 실패' if self.error else '시작 중'
        issue = '  ·  최근 오류 있음' if self.read_error() else ''
        self.status.configure(text=f'● {state}  ·  {len(self.rows)}개 중 {enabled}개 켜짐{issue}',
                              fg='#196442' if ready else MUTED)
        self.window.after(600, self.refresh_status)

    def close(self):
        self.engine.stop()
        self.window.destroy()


def main():
    if '--check' in sys.argv:
        rows, warning = load_rows()
        temp = Engine().prepare(rows)
        temp.cleanup()
        if warning:
            print(warning)
        print(f'{len(rows)} shortcuts validated')
        return
    preview = '--preview' in sys.argv
    if not preview:
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateMutexW.restype = ctypes.c_void_p
        mutex = kernel.CreateMutexW(None, False, 'Local\\ShortcutDesk.Manager')
        if mutex and ctypes.get_last_error() == 183:
            existing = ctypes.windll.user32.FindWindowW(None, TITLE)
            if existing and '--startup' not in sys.argv:
                ctypes.windll.user32.ShowWindow(existing, 9)
                ctypes.windll.user32.SetForegroundWindow(existing)
            return
    DATA.mkdir(exist_ok=True)
    rows, warning = load_rows()
    window = tk.Tk()
    App(window, rows, preview, warning)
    if '--startup' in sys.argv:
        window.after_idle(window.iconify)
    window.mainloop()


if __name__ == '__main__':
    try:
        main()
    except Exception:
        if sys.stderr is None:
            DATA.mkdir(exist_ok=True)
            (DATA / 'startup-error.log').write_text(traceback.format_exc(), encoding='utf-8')
        else:
            raise
