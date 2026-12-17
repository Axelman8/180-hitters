"""Exercise the real Android transport with stalled connect/read sockets on a JVM."""
from pathlib import Path
import os,shutil,subprocess,sys,tempfile
ROOT=Path(__file__).resolve().parents[1]
source=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'android/app/src/main/java/nl/axelman8/darts/BluetoothClient.java'
package='nl.axelman8.tablethome' if 'package nl.axelman8.tablethome;' in source.read_text() else 'nl.axelman8.darts'
java=shutil.which('java');javac=shutil.which('javac')
if os.name=='nt':
 home=ROOT/'.tools/jdk17/jdk-17.0.20.1+1/bin';java=str(home/'java.exe');javac=str(home/'javac.exe')
stubs={
'android/annotation/SuppressLint.java': 'package android.annotation; public @interface SuppressLint {String[] value();}',
'android/util/Log.java': 'package android.util; public class Log {public static int w(String a,String b){return 0;} public static int i(String a,String b){return 0;}}',
'android/util/Base64.java': 'package android.util; public class Base64 {public static final int NO_WRAP=2,DEFAULT=0;public static byte[] decode(String s,int f){return java.util.Base64.getDecoder().decode(s);}public static String encodeToString(byte[] b,int f){return java.util.Base64.getEncoder().encodeToString(b);}}',
'org/json/JSONObject.java': 'package org.json; public class JSONObject {public static final Object NULL=new Object();private java.util.Map<String,Object> data=new java.util.HashMap<>();public JSONObject(){}public JSONObject(String s){data.put("status",200);data.put("body",new JSONObject());} public JSONObject put(String k,Object v){data.put(k,v);return this;}public boolean has(String k){return data.containsKey(k);}public Object opt(String k){return data.get(k);} public Object optJSONArray(String k){return null;}public Object getJSONArray(String k){return null;} public int optInt(String k,int d){Object v=data.get(k);return v instanceof Number?((Number)v).intValue():d;}public String getString(String k){return String.valueOf(data.get(k));}public String toString(){return "{}";}}',
'android/bluetooth/BluetoothAdapter.java': 'package android.bluetooth; public class BluetoothAdapter {public static BluetoothSocket next;private static final BluetoothAdapter instance=new BluetoothAdapter();public static BluetoothAdapter getDefaultAdapter(){return instance;}public boolean isEnabled(){return true;} public boolean enable(){return true;} public void cancelDiscovery(){} public BluetoothDevice getRemoteDevice(String address){return new BluetoothDevice();}public java.util.Set<BluetoothDevice> getBondedDevices(){return java.util.Collections.emptySet();}}',
'android/bluetooth/BluetoothDevice.java': 'package android.bluetooth; public class BluetoothDevice {public String getName(){return "Test NUC";}public String getAddress(){return "00:11:22:33:44:55";}public BluetoothSocket createRfcommSocket(int c){return BluetoothAdapter.next;}public BluetoothSocket createRfcommSocketToServiceRecord(java.util.UUID u){return BluetoothAdapter.next;}public BluetoothSocket createInsecureRfcommSocketToServiceRecord(java.util.UUID u){return BluetoothAdapter.next;}}',
'android/bluetooth/BluetoothSocket.java': r'''package android.bluetooth;
import java.io.*;import java.util.concurrent.*;
public class BluetoothSocket {
 public final CountDownLatch connectStarted=new CountDownLatch(1),readStarted=new CountDownLatch(1),closed=new CountDownLatch(1);
 public boolean stallConnect,stallRead;public volatile boolean connected;public final ByteArrayOutputStream writes=new ByteArrayOutputStream();
 public void connect() throws Exception {connectStarted.countDown();if(stallConnect)closed.await();if(closed.getCount()==0)throw new IOException("cancelled");connected=true;}
 public boolean isConnected(){return connected;}
 public void close(){connected=false;closed.countDown();}
 public InputStream getInputStream(){return new InputStream(){private byte[] frame="{}\n".getBytes();private int index;
  public int read() throws IOException {readStarted.countDown();if(stallRead){try{closed.await();}catch(InterruptedException e){Thread.currentThread().interrupt();}throw new IOException("disconnected");}return index<frame.length?frame[index++]:-1;}};}
 public OutputStream getOutputStream(){return writes;}
}'''
}
harness=r'''package PACKAGE;
import android.bluetooth.*;import java.util.concurrent.*;
public class LivenessProbe {
 private static ExecutorService workers=Executors.newCachedThreadPool();
 private static void check(boolean value,String text){if(!value)throw new AssertionError(text);}
 private static void ready(BluetoothClient client) throws Exception {client.select("00:11:22:33:44:55");try{client.getClass().getDeclaredMethod("setKeepConnected",boolean.class).invoke(client,true);}catch(NoSuchMethodException ignored){}}
 private static Future<?> request(BluetoothClient c,String method){return workers.submit(()->{try{return c.request(method,"/api/state",null,null);}catch(Exception e){return e;}});}
 public static void main(String[] args) throws Exception {
  BluetoothClient client=new BluetoothClient();
  try {
   for(boolean connect:new boolean[]{true,false}){
    BluetoothSocket hung=new BluetoothSocket();hung.stallConnect=connect;hung.stallRead=!connect;BluetoothAdapter.next=hung;ready(client);
    Future<?> pending=request(client,"GET");check((connect?hung.connectStarted:hung.readStarted).await(2,TimeUnit.SECONDS),"Transport must actually block");
    Future<?> info=workers.submit(()->{client.isConnected();client.isAvailable();client.isEnabled();try{client.getClass().getDeclaredMethod("selectedName").invoke(client);client.getClass().getDeclaredMethod("selectedAddress").invoke(client);}catch(NoSuchMethodException ignored){}catch(Exception e){throw new RuntimeException(e);}});
    info.get(300,TimeUnit.MILLISECONDS);
    Object queued=request(client,"POST").get(2,TimeUnit.SECONDS);check(queued instanceof Exception,"Do not queue remote mutations behind stalled Bluetooth");
    client.closeSocket();check(pending.get(2,TimeUnit.SECONDS) instanceof Exception,"Closing must cancel in-flight connect/read");check(!client.isConnected(),"Cancelled connection must not reappear");
    check(hung.writes.size()==0||!connect,"Cancelled connect cannot send data");
    BluetoothSocket good=new BluetoothSocket();BluetoothAdapter.next=good;ready(client);
    check(client.request("GET","/api/state",null,null).status==200,"A fresh connection must work after cancellation");
    check(client.isConnected(),"New socket must stay connected");client.closeSocket();
    System.out.println("PASS real Android client: stalled "+(connect?"connect":"read")+", nonblocking metadata, bounded queue, cancellation and reconnection");
   }
  } finally {BluetoothAdapter.next.close();client.shutdown();workers.shutdownNow();}
 }
}'''.replace('PACKAGE',package)
with tempfile.TemporaryDirectory() as temp:
 folder=Path(temp)
 for name,text in stubs.items():
  file=folder/name;file.parent.mkdir(parents=True,exist_ok=True);file.write_text(text,encoding='utf-8')
 target=folder/(package.replace('.','/'));target.mkdir(parents=True)
 (target/'BluetoothClient.java').write_text(source.read_text(),encoding='utf-8');(target/'LivenessProbe.java').write_text(harness,encoding='utf-8')
 subprocess.run([javac,'-encoding','UTF-8','-d',str(folder),*[str(p) for p in folder.rglob('*.java')]],check=True)
 subprocess.run([java,'-cp',str(folder),package+'.LivenessProbe'],check=True,timeout=30)
