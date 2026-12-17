"""Kiosk GUI helpers leave the service mount namespace without weakening it."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import importlib.util,os,sys
ROOT=Path(__file__).resolve().parents[1]
if os.name=='nt':sys.modules['pwd']=SimpleNamespace()
spec=importlib.util.spec_from_file_location('kiosk_broker',ROOT/'system-control.py');broker=importlib.util.module_from_spec(spec);spec.loader.exec_module(broker)
for action in ['kiosk','windowed','kiosk-open']:
 with patch.object(broker.os,'readlink',side_effect=['mnt:[service]','mnt:[host]']),patch.object(broker.Path,'is_file',return_value=True),patch.object(broker.os,'execv') as run:
  broker.kiosk_desktop_namespace(action)
  command=run.call_args.args
  assert command[0]=='/usr/bin/nsenter';assert command[1]==['/usr/bin/nsenter','--target','1','--mount','--',sys.executable,str(ROOT/'system-control.py'),action]
 with patch.object(broker.os,'readlink',return_value='mnt:[host]'),patch.object(broker.os,'execv') as run:
  broker.kiosk_desktop_namespace(action);run.assert_not_called()
for action in ['status','shutdown','bluetooth-on','autodarts-update','/bin/sh']:
 with patch.object(broker.os,'readlink') as read,patch.object(broker.os,'execv') as run:
  broker.kiosk_desktop_namespace(action);read.assert_not_called();run.assert_not_called()
with patch.object(broker.sys,'argv',['darts-system','/bin/sh']),patch.object(broker,'kiosk_desktop_namespace') as enter:
 try:broker.main();raise AssertionError('Unknown action accepted')
 except SystemExit:pass
 enter.assert_not_called()
service=(ROOT/'packaging/build-deb.py').read_text(encoding='utf-8')
for setting in ['PrivateTmp=true','ProtectHome=true','ProtectSystem=strict']:assert setting in service
print('PASS kiosk namespace: only3allowlisted GUI actions re-exec on host, host call stops recursion, other/invalid actions unchanged, HTTP service protection retained')

if os.name=='nt':sys.modules['fcntl']=SimpleNamespace()
spec=importlib.util.spec_from_file_location('kiosk_window_helper',ROOT/'dist/kiosk-control.py');window=importlib.util.module_from_spec(spec);spec.loader.exec_module(window)
import tempfile
with tempfile.TemporaryDirectory() as temp:
 window.MARKER=Path(temp)/'.windowed-mode'
 for kiosk in [False,True]:
  if kiosk:window.MARKER.unlink(missing_ok=True)
  else:window.MARKER.write_text('windowed')
  listing='0x111 0 202 host 180 Hitters - Chromium\n0x222 0 101 host 180 Hitters - Chromium\n0x333 0 101 host Other page\n'
  with patch.object(window.shutil,'which',return_value='/usr/bin/wmctrl'),patch.object(window,'browser_processes',return_value=iter([101])),patch.object(window.subprocess,'run',return_value=SimpleNamespace(stdout=listing)) as run:
   window.enforce_window_mode();calls=[c.args[0] for c in run.call_args_list]
   assert ['/usr/bin/wmctrl','-i','-r','0x222','-b','add,fullscreen' if kiosk else 'remove,fullscreen'] in calls
   assert all('0x111' not in c and '0x333' not in c for c in calls)
   assert (['/usr/bin/wmctrl','-i','-r','0x222','-b','add,maximized_vert,maximized_horz'] in calls)==(not kiosk)
assert 'wmctrl' in service.split('Depends:',1)[1].split('Recommends:',1)[0]
print('PASS kiosk windows: real WM fullscreen/maximize commands target only the dedicated browser PID/title; wmctrl included in Linux dependencies')
