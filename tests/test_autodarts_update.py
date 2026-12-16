"""Official stable selection and failed-update recovery; no real installation."""
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import importlib.util,json,os,socket,sys,tempfile,threading,unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('autodarts_updater',ROOT/'autodarts-update.py')
worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)

def manifest(version='3.0.1',mode='headless'):
 name=('autodarts_'+version+'_linux-amd64.tar.gz' if mode=='headless' else 'autodarts-desktop_'+version+'_linux-amd64.AppImage')
 return {'track':'stable','platforms':{'linux-amd64':{'version':version,'files':[{'name':name,'size':123,'url':worker.RELEASES+'/'+mode+'/downloads/'+name}]}}}

class Updater(unittest.TestCase):
 def test_stable_manifest_and_version(self):
  self.assertEqual(worker.latest_release(manifest(),'headless','amd64'),'3.0.1')
  for change in ['url','beta','missing']:
   value=manifest()
   if change=='url':value['platforms']['linux-amd64']['files'][0]['url']='https://example.invalid/package'
   elif change=='beta':value['track']='beta'
   else:value['platforms']={}
   with self.subTest(change=change),self.assertRaises(ValueError):worker.latest_release(value,'headless','amd64')
 def scenario(self,current='2.1.1',check_only=False,fail=False,fresh=False,runtime_failure=False):
  temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);home=Path(temp.name)
  bundle=home/'.local/share/autodarts'
  if not fresh:bundle.mkdir(parents=True);(bundle/'autodarts').write_text('OLD BINARY')
  config=home/'.config/autodarts';config.mkdir(parents=True);(config/'calibration.json').write_text('original calibration');(config/'config.toml').write_text('private-account-fixture')
  status=home/'status.json';status.write_text('{}');downloads=[];commands=[];services=[]
  def download(url,target):downloads.append(url);target.write_text(json.dumps(manifest()) if url.endswith('.json') else '#!/bin/bash\n')
  def execute(command,**kwargs):
   commands.append(command)
   if command[0]=='bash':
    self.assertEqual(command[-3:],['--headless','--version','3.0.1'])
    bundle.mkdir(parents=True,exist_ok=True);(bundle/'autodarts').write_text('NEW BINARY')
    if fail:(config/'calibration.json').write_text('bad migration');raise RuntimeError('fixture installation failure')
   return SimpleNamespace(stdout='not-found',returncode=0)
  def service(action,check=True):services.append(action);return SimpleNamespace(returncode=int(fresh and action=='is-active'))
  identities=[('headless',current,bundle),('headless','3.0.1',bundle)]
  class Response:
   def __enter__(self):return self
   def __exit__(self,*args):pass
   def read(self):return b'{}' if fresh else b'{"running":true,"throws":[]}'
  with patch.object(worker.os,'geteuid',return_value=1000),patch.object(worker.Path,'home',return_value=home), \
       patch.object(worker.platform,'machine',return_value='x86_64'),patch.object(worker,'download',side_effect=download), \
       patch.object(worker,'identify',side_effect=identities),patch.object(worker.subprocess,'run',side_effect=execute), \
       patch.object(worker,'user_service',side_effect=service),patch.object(worker,'verify_headless_runtime',side_effect=[None,ValueError('wrong active binary')] if runtime_failure else None),patch.object(worker,'wait_local_port'),patch.object(worker,'urlopen',return_value=Response()), \
       patch.object(worker.time,'monotonic',side_effect=[0,50] if fresh else [0]):
   if runtime_failure:
    with self.assertRaises(ValueError):worker.perform(status)
   elif fail:
    with self.assertRaises(RuntimeError):worker.perform(status)
   elif fresh:
    with self.assertRaises(ValueError):worker.perform(status)
   else:worker.perform(status,check_only=check_only)
  return json.loads(status.read_text()),bundle,config,commands,services,downloads
 def test_current_version_never_downloads_installer_or_stops_service(self):
  value,_,_,commands,services,downloads=self.scenario(current='3.0.1')
  self.assertEqual(value['state'],'current');self.assertEqual(len(downloads),1);self.assertEqual(services,['is-active'])
  self.assertFalse(any(c[0]=='bash' for c in commands))
 def test_check_only_preserves_everything(self):
  value,bundle,config,commands,services,_=self.scenario(check_only=True)
  self.assertEqual(value['state'],'checked');self.assertTrue(value['updateAvailable']);self.assertEqual(services,['is-active'])
  self.assertEqual((bundle/'autodarts').read_text(),'OLD BINARY')
 def test_success_preserves_calibration_and_does_not_export_account(self):
  value,bundle,config,_,services,_=self.scenario()
  self.assertEqual(value['state'],'updated');self.assertEqual(value['installedVersion'],'3.0.1')
  self.assertEqual((config/'calibration.json').read_text(),'original calibration')
  self.assertNotIn('private-account-fixture',json.dumps(value));self.assertIn('start',services)
 def test_failure_restores_program_calibration_and_service(self):
  value,bundle,config,_,services,_=self.scenario(fail=True)
  self.assertEqual(value['state'],'error');self.assertTrue(value['recovered'])
  self.assertEqual((bundle/'autodarts').read_text(),'OLD BINARY');self.assertEqual((config/'calibration.json').read_text(),'original calibration')
  self.assertEqual(services[-1],'start')
 def test_new_file_but_wrong_running_engine_is_not_success(self):
  value,bundle,_,_,_,_=self.scenario(runtime_failure=True)
  self.assertEqual(value['state'],'error');self.assertTrue(value['recovered']);self.assertFalse(value['runningVerified'])
  self.assertEqual((bundle/'autodarts').read_text(),'OLD BINARY')
 def test_root_is_refused_before_any_changes(self):
  with patch.object(worker.os,'geteuid',return_value=0),self.assertRaisesRegex(RuntimeError,'aangemelde'):worker.perform()
 def test_failed_first_install_removes_its_new_service(self):
  value,bundle,config,_,services,_=self.scenario(current='',fresh=True)
  self.assertEqual(value['state'],'error');self.assertTrue(value['recovered'])
  self.assertFalse(bundle.exists());self.assertFalse((bundle.parents[2]/'.config/systemd/user/autodarts.service').exists())
  self.assertIn('disable',services);self.assertNotIn('enable',services)
 def test_busy_port_rejected_and_released_port_accepted(self):
  with socket.socket() as listener:
   listener.bind(('127.0.0.1',0));listener.listen();port=listener.getsockname()[1]
   with self.assertRaisesRegex(ValueError,'nog bezet'):worker.wait_local_port(port,timeout=0)
  worker.wait_local_port(port,timeout=0)
 def test_port_release_is_awaited_before_starting_the_new_board(self):
  listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen();port=listener.getsockname()[1]
  timer=threading.Timer(.05,listener.close);timer.start()
  try:worker.wait_local_port(port,timeout=3)
  finally:listener.close();timer.join()


class Desktop(unittest.TestCase):
 def scenario(self,current='1.0.7',check_only=False,bad_image=False,bad_launcher=False,initial_bad_launcher=False,fresh=False):
  temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);home=Path(temp.name)
  image=home/'.local/bin/autodarts-desktop.AppImage';image.parent.mkdir(parents=True)
  if not fresh:image.write_text(current)
  # A newer headless binary must not hide an older installed Desktop program.
  (image.parent/'autodarts').write_text('headless fixture')
  for folder in ('autodarts','autodarts-desktop'):
   target=home/'.config'/folder;target.mkdir(parents=True);(target/'calibration.json').write_text('private '+folder)
  launcher=home/'.local/share/applications/autodarts-desktop.desktop';launcher.parent.mkdir(parents=True)
  if not fresh:launcher.write_text('Exec='+str(image)+('.old' if initial_bad_launcher else '')+'\n')
  status=home/'status';status.write_text('{}');downloads=[];commands=[]
  def download(url,target):downloads.append(url);target.write_text(json.dumps(manifest(mode='desktop')) if url.endswith('.json') else '#!/bin/bash\n')
  def execute(command,**kwargs):
   commands.append(command)
   if command[0]=='bash':
    self.assertEqual(command[-3:],['--desktop','--version','3.0.1'])
    image.write_text(current if bad_image else '3.0.1')
    launcher.write_text('Exec='+str(image)+('.old' if bad_launcher else '')+' %u\n')
    if bad_image:(home/'.config/autodarts-desktop/calibration.json').write_text('changed')
   return SimpleNamespace(stdout='not-found',returncode=0)
  with patch.object(worker.os,'geteuid',return_value=1000),patch.object(worker.Path,'home',return_value=home), \
       patch.object(worker.platform,'machine',return_value='x86_64'),patch.object(worker,'download',side_effect=download), \
       patch.object(worker.subprocess,'run',side_effect=execute),patch.object(worker,'desktop_version',side_effect=lambda path:path.read_text() if path.is_file() else ''), \
       patch.object(worker,'user_service') as service:
   if bad_image or bad_launcher:
    with self.assertRaises(ValueError):worker.perform(status,installation='desktop')
   else:worker.perform(status,check_only=check_only,installation='desktop' if fresh else 'auto')
   service.assert_not_called()
  return json.loads(status.read_text()),image,home,downloads,commands
 def test_automatic_selection_checks_desktop_even_with_headless_installed(self):
  value,image,_,downloads,commands=self.scenario(check_only=True)
  self.assertEqual(value['mode'],'desktop');self.assertEqual(value['installedVersion'],'1.0.7');self.assertTrue(value['updateAvailable'])
  self.assertEqual(image.read_text(),'1.0.7');self.assertEqual(len(downloads),1);self.assertFalse(any(c[0]=='bash' for c in commands))
 def test_new_desktop_file_is_checked_and_requires_explicit_restart(self):
  value,image,home,_,_=self.scenario()
  self.assertEqual(value['state'],'restart-required');self.assertTrue(value['restartRequired']);self.assertFalse(value['runningVerified'])
  self.assertEqual(image.read_text(),'3.0.1');self.assertIn('Ubuntu-appmenu',value['message']);self.assertNotIn('private',json.dumps(value))
  self.assertEqual((home/'.config/autodarts-desktop/calibration.json').read_text(),'private autodarts-desktop')
 def test_installer_success_with_old_image_is_rejected_and_restored(self):
  value,image,home,_,_=self.scenario(bad_image=True)
  self.assertEqual(value['state'],'error');self.assertTrue(value['recovered']);self.assertEqual(image.read_text(),'1.0.7')
  self.assertEqual((home/'.config/autodarts-desktop/calibration.json').read_text(),'private autodarts-desktop')
 def test_launcher_still_pointing_to_another_file_is_rejected(self):
  value,image,_,_,_=self.scenario(bad_launcher=True)
  self.assertEqual(value['state'],'error');self.assertTrue(value['recovered']);self.assertEqual(image.read_text(),'1.0.7')
 def test_current_desktop_is_not_reinstalled_or_reported_as_running(self):
  value,_,_,downloads,commands=self.scenario(current='3.0.1')
  self.assertEqual(value['state'],'current');self.assertFalse(value['runningVerified']);self.assertEqual(len(downloads),1)
  self.assertFalse(any(c[0]=='bash' for c in commands))
 def test_current_image_with_wrong_shortcut_can_be_repaired(self):
  checked,_,_,_,commands=self.scenario(current='3.0.1',initial_bad_launcher=True,check_only=True)
  self.assertTrue(checked['repairRequired']);self.assertTrue(checked['updateAvailable']);self.assertFalse(any(c[0]=='bash' for c in commands))
  repaired,image,home,_,_=self.scenario(current='3.0.1',initial_bad_launcher=True)
  self.assertEqual(repaired['state'],'restart-required');self.assertFalse(repaired['repairRequired']);worker.verify_desktop_launcher(home,image)
 def test_explicit_desktop_choice_installs_when_only_old_external_program_exists(self):
  value,image,home,_,_=self.scenario(fresh=True)
  self.assertEqual(value['state'],'restart-required');self.assertEqual(image.read_text(),'3.0.1');worker.verify_desktop_launcher(home,image)
 def test_desktop_version_is_read_from_appimage_metadata_without_a_gui(self):
  with tempfile.TemporaryDirectory() as name:
   image=Path(name)/'desktop.AppImage';image.write_text('fixture')
   def extract(command,**kwargs):
    self.assertEqual(command,[str(image),'--appimage-extract','*.desktop'])
    root=Path(kwargs['cwd'])/'squashfs-root';root.mkdir();(root/'autodarts.desktop').write_text('X-AppImage-Version=1.0.7\n')
   with patch.object(worker.subprocess,'run',side_effect=extract):self.assertEqual(worker.desktop_version(image),'1.0.7')


@unittest.skipUnless(os.name=='posix','Linux runtime ownership')
class Runtime(unittest.TestCase):
 def test_running_binary_and_api_socket_must_both_match(self):
  with socket.socket() as listener:
   listener.bind(('127.0.0.1',0));listener.listen();port=listener.getsockname()[1]
   self.assertTrue(worker.process_owns_listener(os.getpid(),port))
   self.assertFalse(worker.process_owns_listener(os.getpid(),port+1 if port<65535 else port-1))
  with tempfile.TemporaryDirectory() as name:
   target=Path(name);(target/'autodarts').symlink_to(sys.executable)
   result=SimpleNamespace(stdout=str(os.getpid()),returncode=0)
   with patch.object(worker.subprocess,'run',return_value=result),patch.object(worker,'process_owns_listener',return_value=True):worker.verify_headless_runtime(target)
   with patch.object(worker.subprocess,'run',return_value=result),patch.object(worker,'process_owns_listener',return_value=False):
    with self.assertRaisesRegex(ValueError,'actieve camera-engine'):worker.verify_headless_runtime(target)
   (target/'autodarts').unlink();(target/'autodarts').write_text('wrong program')
   with patch.object(worker.subprocess,'run',return_value=result),self.assertRaisesRegex(ValueError,'actieve camera-engine'):worker.verify_headless_runtime(target)

@unittest.skipUnless(os.name=='posix','Linux privilege broker')
class Broker(unittest.TestCase):
 def test_fixed_job_runs_as_desktop_user_and_status_rejects_symlink(self):
  spec=importlib.util.spec_from_file_location('autodarts_broker',ROOT/'system-control.py')
  broker=importlib.util.module_from_spec(spec);spec.loader.exec_module(broker)
  with tempfile.TemporaryDirectory() as temp:
   home=Path(temp);script=home/'.local/share/oche-darts/autodarts-update.py';script.parent.mkdir(parents=True);script.write_text('# fixture')
   account=SimpleNamespace(pw_name='desktop-player',pw_dir=str(home),pw_uid=os.getuid(),pw_gid=os.getgid())
   status=home/'status.json'
   with patch.object(broker,'AUTODARTS_STATUS',status),patch.object(broker,'AUTODARTS_LOCK',home), \
        patch.object(broker,'desktop_session',return_value=(account,{'HOME':str(home)})), \
        patch.object(broker.subprocess,'run',return_value=SimpleNamespace(stdout='inactive',returncode=0)) as run:
    value=broker.autodarts_updater(check_only=True);self.assertTrue(value['busy'])
    command=run.call_args.args[0];self.assertIn('--uid=desktop-player',command);self.assertEqual(command[-3:],['/usr/bin/python3',str(script),'--check'])
    self.assertFalse(any('sudo' in item for item in command))
    broker.autodarts_updater(check_only=True,installation='desktop')
    self.assertEqual(run.call_args.args[0][-5:],['/usr/bin/python3',str(script),'--installation','desktop','--check'])
    status.unlink();secret=home/'private.json';secret.write_text('{"message":"private fixture"}');status.symlink_to(secret)
    self.assertNotIn('private fixture',json.dumps(broker.autodarts_updater(status_only=True)))

if __name__=='__main__':unittest.main()
