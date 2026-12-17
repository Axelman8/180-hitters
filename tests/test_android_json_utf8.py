"""Use NanoHTTPD's real parser: JSON without a charset must retain Unicode."""
from pathlib import Path
import json,os,shutil,subprocess,tempfile
from urllib.request import Request,urlopen
ROOT=Path(__file__).resolve().parents[1]
jar=next((Path.home()/'.gradle/caches').glob('modules-2/files-2.1/org.nanohttpd/nanohttpd/2.3.1/*/nanohttpd-2.3.1.jar'))
java=shutil.which('java');javac=shutil.which('javac')
if os.name=='nt':
 home=ROOT/'.tools/jdk17/jdk-17.0.20.1+1/bin';java=str(home/'java.exe');javac=str(home/'javac.exe')
harness='''package nl.axelman8.darts;
import fi.iki.elonen.NanoHTTPD;import java.util.*;
public class JsonProbe extends NanoHTTPD {
 JsonProbe(){super("127.0.0.1",0);}
 public Response serve(IHTTPSession session){try{JsonRequest.prepare(session.getHeaders());Map<String,String> files=new HashMap<>();session.parseBody(files);return newFixedLengthResponse(Response.Status.OK,"application/json; charset=UTF-8",files.get("postData"));}catch(Exception e){throw new RuntimeException(e);}}
 public static void main(String[] args)throws Exception{JsonProbe server=new JsonProbe();server.start();System.out.println(server.getListeningPort());System.out.flush();System.in.read();server.stop();}
}'''
with tempfile.TemporaryDirectory() as temp:
 folder=Path(temp);source=ROOT/'android/app/src/main/java/nl/axelman8/darts'
 for name,text in [('JsonRequest.java',(source/'JsonRequest.java').read_text()),('JsonProbe.java',harness)]: (folder/name).write_text(text,encoding='utf-8')
 subprocess.run([javac,'-encoding','UTF-8','-cp',str(jar),'-d',str(folder),*[str(p) for p in folder.glob('*.java')]],check=True)
 process=subprocess.Popen([java,'-cp',str(folder)+os.pathsep+str(jar),'nl.axelman8.darts.JsonProbe'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
 try:
  port=int(process.stdout.readline());value={'name':'Jos\u00e9','members':['Zo\u00eb'],'sonnySymbol':'\u25cb','fourSymbol':'\u00d7','score':180}
  for content_type in ['application/json','application/json; charset=UTF-8','Application/JSON']:
   for _ in range(25):
    body=json.dumps(value,ensure_ascii=False).encode('utf-8')
    with urlopen(Request('http://127.0.0.1:'+str(port),data=body,headers={'Content-Type':content_type}),timeout=2) as r:received=json.load(r)
    assert received==value,(content_type,received)
    value=received
  server=(source/'LocalDartsServer.java').read_text();assert server.index('JsonRequest.prepare(session.getHeaders())')<server.index('if (bluetoothMode && path.startsWith')
  print('PASS actual NanoHTTPD: 75 Unicode JSON read/write cycles, names and symbols retained with implicit/explicit UTF-8')
 finally:process.stdin.close();process.wait(timeout=5)
