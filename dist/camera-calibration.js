import {canControl,takeControl} from './controller.js';

export function calibrationControls({container,bind,getStatus,cameraOn,changing,onStatus,pause,resume,restart,timeout}){
 const open=document.createElement('button');open.id='camera-calibration-open';open.type='button';open.textContent='Kalibreren';open.setAttribute('aria-label','Camera’s kalibreren');open.disabled=true;
 container.append(open);
 const style=document.createElement('link');style.rel='stylesheet';style.href='camera-calibration.css';document.head.append(style);
 const dialog=document.createElement('dialog');dialog.id='camera-calibration-dialog';dialog.className='app-dialog';dialog.setAttribute('aria-labelledby','camera-calibration-title');
 dialog.innerHTML=`<h2 id="camera-calibration-title">Camera’s kalibreren</h2>
 <p>Camera aan gebruikt de opgeslagen kalibratie. Kalibreer opnieuw als de camera’s of het dartbord zijn verplaatst, of de detectie niet klopt.</p>
 <p id="camera-calibration-local-help">Deze stappen kun je volledig op het NUC-scherm uitvoeren met een muis of touchscreen. Een mobiel is niet nodig.</p>
 <p id="camera-calibration-current" role="status">Huidige kalibratie ophalen...</p>
 <button id="camera-calibration-power" class="primary wide" type="button" hidden>Camera’s aanzetten</button>
 <button id="camera-calibration-restart" class="wide" type="button">Detectie herstarten</button><p>Herstarten gebruikt de bestaande bordkalibratie.</p>
 <section class="app-settings-card"><h3>1. Bord voorbereiden</h3><p>Haal alle darts uit het bord. Zet de bordverlichting aan en laat camera’s en bord stilstaan. Rond eventuele beurtinvoer of correcties eerst af.</p>
 <label class="camera-calibration-check"><input id="camera-calibration-empty" type="checkbox"> Het bord is leeg en de bordverlichting staat aan.</label>
 <button id="camera-calibration-start" class="primary wide" type="button" disabled>Automatisch kalibreren</button></section>
 <p id="camera-calibration-status" role="status" aria-live="polite"></p>
 <section id="camera-calibration-native" class="app-settings-card" hidden><h3>Kalibreren via AutoDarts</h3><p>AutoDarts weigert de rechtstreekse kalibratietoegang. Gebruik hieronder de eigen AutoDarts-interface op deze NUC. Bevestig hierboven eerst dat het bord leeg is. De camera-invoer van 180 Hitters wordt gepauzeerd.</p><button id="camera-calibration-native-open" class="primary wide" type="button" disabled>AutoDarts-kalibratie openen</button><div id="camera-calibration-native-finish" hidden><p>Kalibreer in AutoDarts en controleer daar drie proefworpen. Ga daarna terug en haal de darts uit het bord.</p><label class="camera-calibration-check"><input id="camera-calibration-native-verified" type="checkbox"> De proefworpen kloppen en het bord is leeg.</label><button id="camera-calibration-native-resume" class="primary wide" type="button" disabled>Camera-invoer hervatten</button></div></section>
 <section id="camera-calibration-test" class="app-settings-card" hidden><h3>2. Proefworpen controleren</h3><p>Wacht tot AutoDarts klaar is. Gooi daarna drie bekende getallen en vergelijk ze met de metingen hieronder. Proefworpen tellen niet mee voor je partij.</p>
 <div id="camera-calibration-darts" aria-label="Gedetecteerde proefworpen"></div><p id="camera-calibration-test-status" role="status"></p>
 <label class="camera-calibration-check"><input id="camera-calibration-verified" type="checkbox"> Ik heb de proefworpen gecontroleerd; de metingen kloppen.</label>
 <button id="camera-calibration-resume" class="primary wide" type="button" disabled>Controle afronden en camera aan</button><p>Haal de proefworpen uit het bord. De score-invoer hervat pas wanneer het bord leeg is.</p></section>
 <p>Je partij en spelers blijven bewaard. Na het starten van de kalibratie blijft de score-invoer bij sluiten uit totdat je zelf Camera aan kiest. De USB- en frequentie-instellingen blijven zoals ze zijn ingesteld.</p>
 <button id="camera-calibration-close" class="wide" type="button">Sluiten</button>`;
 document.body.append(dialog);
 const nativeDialog=document.createElement('dialog');nativeDialog.id='camera-native-dialog';nativeDialog.className='app-dialog';nativeDialog.setAttribute('aria-labelledby','camera-native-title');nativeDialog.innerHTML='<h2 id="camera-native-title">Kalibreren in AutoDarts</h2><p>Meld je in AutoDarts aan als daarom wordt gevraagd. Gebruik Kalibreren / Calibrate en controleer daarna drie proefworpen. De score-invoer van 180 Hitters blijft uit totdat je teruggaat en die zelf hervat.</p><div id="camera-native-viewport"><iframe title="AutoDarts op deze NUC" id="camera-native-frame"></iframe></div><button type="button" id="camera-native-close">Terug naar 180 Hitters</button>';document.body.append(nativeDialog);
 const nativeFrame=nativeDialog.querySelector('iframe');nativeDialog.querySelector('button').onclick=()=>nativeDialog.close();nativeDialog.addEventListener('close',()=>nativeFrame.removeAttribute('src'));
 const nativeViewport=nativeDialog.querySelector('#camera-native-viewport');
 function fitNative(){const {width,height}=nativeViewport.getBoundingClientRect();if(!nativeDialog.open||width<=0||height<=0)return;const scale=Math.min(1,width/960,height/640);Object.assign(nativeFrame.style,{width:width/scale+'px',height:height/scale+'px',transform:`scale(${scale})`});}
 if(window.ResizeObserver)new ResizeObserver(fitNative).observe(nativeViewport);else window.addEventListener('resize',fitNative);
 const q=id=>dialog.querySelector('#camera-calibration-'+id);
 q('local-help').hidden=!!window.DartsAndroid;
 const localNuc=['127.0.0.1','localhost','::1'].includes(location.hostname)&&!window.DartsAndroid;
 let busy=false,supported=false,stage=null,lastStage='',errorText='',nativeUsed=false;
 async function request(path,options={}){
  const response=await fetch(path,{...options,cache:'no-store',signal:AbortSignal.timeout(timeout)});
  if(response.status===404)throw Error('Werk eerst de NUC bij om vanuit de app te kunnen kalibreren.');
  const data=await response.json();if(!response.ok)throw Error(data.error||'De NUC kon de kalibratie niet uitvoeren.');return data;
 }
 function update(data){
  const value=data?.calibration;if(value)stage=value;
  const running=['starting','calibrating'].includes(stage?.stage);
  open.disabled=busy||changing()||!cameraOn();
  open.title=cameraOn()?'Bordkalibratie en proefworpen controleren':'Zet eerst de camera aan om te kalibreren';
  q('restart').disabled=busy||changing()||!cameraOn();
  q('power').hidden=cameraOn()||running||stage?.stage==='testing'||nativeUsed;
  q('power').disabled=busy||changing();
  if(lastStage!==stage?.stage){if(stage?.stage==='testing'){q('verified').checked=false;q('empty').checked=false;}lastStage=stage?.stage;}
  q('start').disabled=busy||running||!supported||!cameraOn()||!q('empty').checked;
  q('empty').disabled=busy||running;
  q('native').hidden=!localNuc||!(/HTTP(?:\s+Error)?\s*(401|403)/i.test(errorText||stage?.message||''))&&!nativeUsed;
  q('native-open').disabled=busy||running||changing()||!q('empty').checked;
  q('native-finish').hidden=!nativeUsed;
  q('native-resume').disabled=busy||running||!q('native-verified').checked||!getStatus()?.connected;
  q('test').hidden=stage?.stage!=='testing';
  q('resume').disabled=busy||running||!q('verified').checked||stage?.calibrated===false||!!stage?.testError||!stage?.running||!getStatus()?.connected;
  if(stage){q('status').textContent=errorText||stage.message;q('current').textContent=!stage.running?'AutoDarts staat uit. Zet de camera eerst aan; de bestaande kalibratie blijft bewaard.':stage.calibrated===true?`Opgeslagen bordkalibratie${stage.cameras?' · '+stage.cameras+' camera’s':''}`:stage.calibrated===false?'AutoDarts meldt dat het bord nog niet is gekalibreerd.':'Bordkalibratie nog niet bevestigd.';}else if(errorText)q('status').textContent=errorText;
  const hits=stage?.testHits||[],label=hit=>hit.number===0?'MIS':hit.number===25?(hit.mult===2?'BB':'sB'):(hit.mult===3?'T':hit.mult===2?'D':'')+hit.number;
  const darts=q('darts');for(let i=0;i<3;i++){let item=darts.children[i];if(!item){item=document.createElement('span');darts.append(item);}item.textContent=hits[i]?label(hits[i]):'Pijl '+(i+1);}
  q('test-status').textContent=stage?.testError||(!stage?.running?'AutoDarts is nog niet actief; houd het bord leeg.':hits.length?'Vergelijk deze metingen met de darts in het bord.':'Houd het bord leeg totdat de kalibratie klaar is.');
 }
 async function show(){
  errorText='';q('empty').checked=false;q('verified').checked=false;update();
  if(!dialog.open)dialog.showModal();dialog.scrollTop=0;
  try{const value=await request('/api/autoscoring/calibration');supported=true;update({calibration:value});}
  catch(error){supported=false;errorText=error.message;update();q('current').textContent=error.message;}
 }
 bind(open,()=>{if(!open.disabled)void show();});
 bind(q('power'),async()=>{
  if(q('power').disabled||q('power').hidden)return;busy=true;errorText='';update();
  try{
   await resume();const deadline=Date.now()+30000;
   while(!cameraOn()&&getStatus()?.startup?.stage==='starting'&&Date.now()<deadline)await new Promise(resolve=>setTimeout(resolve,250));
   if(!cameraOn())throw Error(getStatus()?.startup?.message||'Camera’s zijn nog niet gereed. Controleer de camera-aansluitingen en probeer opnieuw.');
   const value=await request('/api/autoscoring/calibration');supported=true;update({calibration:value});
  }
  catch(error){errorText=error.message;}
  finally{busy=false;update();}
 });
 bind(q('restart'),async()=>{if(q('restart').disabled)return;busy=true;update();try{await restart();}finally{busy=false;update();}});
 bind(q('close'),()=>dialog.close());
 bind(q('native-open'),async()=>{
  if(q('native-open').disabled||!localNuc)return;busy=true;update();
  try{
   if(!canControl()&&!await takeControl())throw Error('Neem eerst de NUC-bediening over.');
   const current=await request('/api/state');
   if(current.draft?.hits?.length||current.draft?.entry||getStatus()?.pending)throw Error('Verwerk eerst de huidige worp voordat je kalibreert.');
   await pause();
   if(getStatus()?.enabled!==false)throw Error('Camera-invoer is nog niet gepauzeerd. Probeer opnieuw.');
   nativeUsed=true;q('empty').checked=false;q('native-verified').checked=false;nativeDialog.showModal();fitNative();nativeFrame.src='http://127.0.0.1:3180/';
  }catch(error){errorText=error.message;}
  finally{busy=false;update();}
 });
 q('native-verified').onchange=()=>update();
 bind(q('native-resume'),async()=>{
  if(q('native-resume').disabled)return;busy=true;update();
  try{await resume();if(getStatus()?.enabled)dialog.close();else throw Error('Camera-invoer is nog uit. Controleer de NUC-verbinding.');}
  catch(error){errorText=error.message;}
  finally{busy=false;update();}
 });
 q('empty').onchange=()=>update();q('verified').onchange=()=>update();
 bind(q('start'),async()=>{
  if(q('start').disabled)return;busy=true;errorText='';update();
  try{
   if(!canControl()&&!await takeControl())throw Error('Neem eerst de NUC-bediening over.');
   const state=await request('/api/state');
   const data=await request('/api/autoscoring/calibrate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({revision:state.revision,emptyBoardConfirmed:true})});onStatus(data);
  }catch(error){errorText=error.message;}
  finally{busy=false;update();}
 });
 bind(q('resume'),async()=>{
  if(busy||!q('verified').checked)return;busy=true;update();
  try{await resume();if(getStatus()?.enabled)dialog.close();else errorText='Camera-invoer is nog uit. Controleer de NUC-verbinding en probeer opnieuw.';}
  catch(error){errorText=error.message;}
  finally{busy=false;update();}
 });
 return {update,open:show};
}
