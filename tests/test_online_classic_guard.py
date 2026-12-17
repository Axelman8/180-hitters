"""Bluetooth controllers cannot change an opponent turn; relay imports stay valid."""
from pathlib import Path
from urllib.request import Request,urlopen
import json,subprocess,sys,tempfile,time
ROOT=Path(__file__).resolve().parents[1];URL='http://127.0.0.1:8867'
with tempfile.TemporaryDirectory() as temp:
 path=Path(temp)/'match.json';process=None
 def start():
  global process
  process=subprocess.Popen([sys.executable,str(ROOT/'server.py'),'--host','127.0.0.1','--port','8867','--data-file',str(path)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  for attempt in range(50):
   try:urlopen(URL+'/api/state',timeout=1).close();return
   except OSError:time.sleep(.1)
  raise RuntimeError('Server did not start')
 def get():return json.load(urlopen(URL+'/api/online/local',timeout=3))
 try:
  start()
  import importlib.util
  spec=importlib.util.spec_from_file_location('darts_server',ROOT/'server.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
  from urllib.error import HTTPError
  def post(route,body,status=200):
   try:r=urlopen(Request(URL+route,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'}));assert r.status==status;return json.load(r)
   except HTTPError as e:assert e.code==status,(e.code,e.read());return json.load(e)
  saved={'active':True,'ready':True,'role':1,'code':'ABC234','key':'local-fixture-key-1234567890','base':'https://180-hitters-online.180-hitters-online.workers.dev','remoteRevision':9}
  for game in ['x01','cricket','tactics']:
   initial={'version':2,'game':game,'startedAt':12,'active':0,'phase':'playing','players':[{'name':'A'},{'name':'B'}],'history':[]}
   post('/api/online/local',{'active':False})
   current=json.load(urlopen(URL+'/api/state'));current=post('/api/state',{'revision':current['revision'],'match':{'state':initial,'undo':[]}})
   post('/api/online/local',saved)
   draft={'revision':current['revision'],'owner':'controller','seq':1,'hits':[{'number':20,'mult':1}],'entry':''}
   post('/api/draft',draft,403)
   marker={'code':saved['code'],'key':saved['key'],'revision':10}
   post('/api/draft',{**draft,'onlineSync':marker})
   altered={**initial,'active':1,'history':[{'name':'A','score':60}]}
   post('/api/state',{'revision':current['revision'],'match':{'state':altered,'undo':[]}},403)
   current=post('/api/state',{'revision':current['revision'],'match':{'state':altered,'undo':[]},'onlineSync':marker})
   post('/api/draft',{**draft,'revision':current['revision'],'seq':2})
   own={**altered,'active':0,'history':[*altered['history'],{'name':'B','score':45}]}
   current=post('/api/state',{'revision':current['revision'],'match':{'state':own,'undo':[]}})
   assert not module.online_classic_write_allowed(initial,altered,saved)
   assert not module.online_import_valid({'onlineSync':{**marker,'key':'wrong'}},saved)
   assert not module.online_import_valid({'onlineSync':{**marker,'revision':8}},saved)
  post('/api/online/relay',{'path':'https://attacker.invalid','method':'GET'},400)
  post('/api/online/relay',{'path':'/club/admin/action','method':'POST','body':{}},400)
  print('PASS classic NUC/paired-controller guards: wrong-role draft/state blocked, authorised relay import accepted, own turn permitted, stale/wrong imports and arbitrary relay paths rejected')

 finally:
  if process:process.terminate();process.wait()
