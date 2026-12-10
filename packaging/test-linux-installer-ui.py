"""Real Tk window with a fake pkexec worker; never install or prompt for a key."""
from pathlib import Path
from unittest.mock import patch
import importlib.util
import io
import tkinter as tk
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location('installer_ui', Path(__file__).with_name('linux-installer.py'))
installer = importlib.util.module_from_spec(spec); spec.loader.exec_module(installer)
root = tk.Tk(); errors = []
def descendants(widget):
    for child in widget.winfo_children():
        yield child; yield from descendants(child)
def start():
    try:
        widgets = list(descendants(root))
        button = next(w for w in widgets if isinstance(w, tk.Button) and w.cget('text') == 'Installeren / bijwerken / herstellen')
        button.invoke()
        def finish():
            try:
                assert button.cget('state') == 'normal'
                text = next(w for w in descendants(root) if isinstance(w, tk.Text)).get('1.0', 'end')
                assert 'Gereed: 180 Hitters 1.9.63' in text, text
            except Exception as error: errors.append(str(error))
            finally: root.destroy()
        root.after(500, finish)
    except Exception as error: errors.append(str(error)); root.destroy()
process = SimpleNamespace(stdout=io.StringIO('{"message":"Gereed: 180 Hitters 1.9.63"}\n'), stderr=io.StringIO(''), wait=lambda:0)
with patch.object(installer.os, 'geteuid', return_value=1000, create=True), patch.object(installer.tk if hasattr(installer, 'tk') else tk, 'Tk', return_value=root), \
     patch.object(installer, 'installed_version', return_value='1.9.26'), patch.object(installer, 'running_version', return_value='1.9.26'), \
     patch.object(installer.subprocess, 'Popen', return_value=process) as run:
    root.after(200, start); installer.gui()
    assert run.call_args.args[0] == ['pkexec', str(installer.HERE / 'linux-install-system')]
assert not errors, errors
print('PASS graphical Linux installer shows real version and completion without App Center or a terminal')
