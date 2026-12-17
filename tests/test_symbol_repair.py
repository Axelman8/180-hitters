"""A damaged decorative marker must not block opening or undoing a match."""
from pathlib import Path
import copy,json,sys,tempfile,subprocess,time
from urllib.request import urlopen
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import repair_match_symbols
state={'version':2,'game':'lastorders','phase':'playing','startedAt':123,'players':[{'name':'Jos\u00e9','sonnySymbol':'\ufffd'*59049,'points':180},{'name':'B','sonnySymbol':'\ufffd'*39366,'points':40}],'history':[{'player':1,'score':60}]}
match={'state':state,'undo':[copy.deepcopy(state) for _ in range(18)],'future':[{'state':copy.deepcopy(state)}]}
original=copy.deepcopy(match);assert len(json.dumps(match))>10000000
assert repair_match_symbols(match);assert not repair_match_symbols(match)
for current in [match['state'],*match['undo'],match['future'][0]['state']]:
 assert [p['sonnySymbol'] for p in current['players']]==['\u25cb','\u00d7']
 expected=copy.deepcopy(original['state'])
 for i,p in enumerate(expected['players']):p['sonnySymbol']=['\u25cb','\u00d7'][i]
 assert current==expected,'Only decorative markers may change'
assert len(json.dumps(match))<10000
four={'state':{'players':[{'name':'A','fourSymbol':'\ufffd'},{'name':'B','fourSymbol':'\u25cb'}]}}
four['state']['fourSymbols']=['\ufffd','\u25cb']
assert repair_match_symbols(four);assert [p['fourSymbol'] for p in four['state']['players']]==['\u00d7','\u25cb']
assert four['state']['fourSymbols']==['\u00d7','\u25cb']
with tempfile.TemporaryDirectory() as temp:
 path=Path(temp)/'match.json';saved={'revision':9,'match':original,'cameraDraft':{'owner':'camera','revision':9,'hits':[{'number':20,'mult':1}]}};path.write_text(json.dumps(saved),encoding='utf-8')
 root=Path(__file__).resolve().parents[1]
 server=subprocess.Popen([sys.executable,str(root/'server.py'),'--host','127.0.0.1','--port','8897','--data-file',str(path)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  for _ in range(50):
   try:
    with urlopen('http://127.0.0.1:8897/api/state',timeout=1) as r:received=json.load(r)
    break
   except OSError:time.sleep(.1)
  assert received['revision']==10 and received['match']==match
  assert json.loads(path.with_name('match-before-symbol-repair.json').read_text(encoding='utf-8'))==saved
  assert received['draft']['hits']==saved['cameraDraft']['hits'] and received['draft']['revision']==10
  assert json.loads(path.read_text(encoding='utf-8'))['match']==match
 finally:server.terminate();server.wait()
print('PASS >10MB saved match repaired, full original backed up, scores/history/names/undo/future and pending camera darts preserved')
