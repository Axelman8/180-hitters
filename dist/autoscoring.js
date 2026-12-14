import {canControl,takeControl} from './controller.js';
import {calibrationControls} from './camera-calibration.js';

export function cameraControls(consume){
 if(window.DartsAndroid?.isLocalMode?.()===true)return;
 const tabletShell=window.DartsAndroid?.isTabletShell===true;
 const requestTimeout=tabletShell?20000:4000;
 const note=document.createElement('p');note.id='autoscoring-note';note.setAttribute('role','status');note.style.cssText='margin:2px 12px;font-size:13px;color:#82d7e6';
 document.getElementById('connection-status').after(note);note.hidden=true;
 const quick=document.createElement('div');quick.id='camera-game-controls';
 quick.setAttribute('role','group');quick.setAttribute('aria-label','Camera-invoer');
 quick.innerHTML='<button type="button" id="camera-game-toggle" aria-label="Camera aanzetten" aria-pressed="false" disabled>Camera uit</button>';
 document.getElementById('top-actions').append(quick);
 const setup=document.createElement('button');setup.id='camera-setup-open';setup.type='button';setup.textContent='Camera’s instellen / AutoDarts openen';
 document.getElementById('top-actions').append(setup);
 const bind=(element,handler)=>{
  if(window.DartsAndroid?.isTabletShell&&typeof window.DartsAndroid.bindAction==='function')window.DartsAndroid.bindAction(element,handler);
  else element.onclick=handler;
 };
 let latest=null,running=false,changing=false,unreachable=true,actionError='',calibrationUI=null;
 const toggle=quick.querySelector('#camera-game-toggle');
 const starting=()=>latest?.startup?.stage==='starting';
 const cameraOn=()=>!unreachable&&!starting()&&!!latest?.enabled&&!!latest?.connected&&latest.calibration?.running!==false;
 const calibrating=()=>['starting','calibrating'].includes(latest?.calibration?.stage);
 bind(toggle,()=>{if(!toggle.disabled)action(!cameraOn());});
 bind(setup,async()=>{
  if(setup.disabled)return;setup.disabled=true;
  try{
   if(!canControl()&&!await takeControl())throw Error('Neem eerst de NUC-bediening over.');
   const response=await fetch('/api/system/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'camera-setup'}),signal:AbortSignal.timeout(requestTimeout)});
   const data=await response.json();if(!response.ok)throw Error(data.error||'Camera-instellingen konden niet worden geopend.');
   actionError='';note.hidden=false;note.textContent=data.message;
  }catch(error){actionError=error.message;note.hidden=false;note.textContent=actionError;}
  finally{setup.disabled=false;}
 });
 async function configure(enabled){
  const r=await fetch('/api/autoscoring',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled,recording:latest?.recording||false}),signal:AbortSignal.timeout(requestTimeout)});
  const data=await r.json();if(!r.ok)throw Error(data.error||'Camera-instelling niet opgeslagen');paint(data);
 }
 async function action(enabled,restart=false){
  if(changing)return;changing=true;actionError='';
  for(const button of quick.querySelectorAll('button'))button.disabled=true;
  try{
   if(!canControl()){
    note.textContent='Bediening overnemen en huidige NUC-stand ophalen...';
    if(!await takeControl())throw Error('Bediening kon niet worden overgenomen. Probeer het nogmaals.');
   }
   if(restart){
    if(!confirm("Alle nog niet verwerkte cameradarts worden gewist. Zorg dat het bord leeg is. Camera's nu herstarten?"))return;
    const r=await fetch('/api/autoscoring/reset',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}',signal:AbortSignal.timeout(requestTimeout)});
    const data=await r.json();if(!r.ok)throw Error(data.error||"Camera's herstarten is mislukt");paint(data);
   }else await configure(enabled);
  }catch(e){actionError=e.message;note.textContent=actionError;}
  finally{changing=false;if(latest)paint(latest);}
 }
 function paint(data){
  latest=data;
  const active=cameraOn();
  toggle.disabled=changing||unreachable||starting()||calibrating();
  toggle.setAttribute('aria-pressed',String(active));toggle.setAttribute('aria-busy',String(starting()));
  const label=starting()?'Camera starten…':active?'Camera aan':'Camera uit';
  if(toggle.textContent!==label)toggle.textContent=label;
  toggle.setAttribute('aria-label',active?'Camera uitzetten':'Camera aanzetten');
  note.hidden=!data.available&&!data.enabled&&!actionError;note.textContent=actionError||'Camera: '+data.message;
  calibrationUI?.update(data);
 }
 async function poll(){
  if(running)return;running=true;
  try{
   const r=await fetch('/api/autoscoring',{signal:AbortSignal.timeout(requestTimeout)});if(!r.ok)throw Error('Camera-status niet beschikbaar');
   const data=await r.json();unreachable=false;paint(data);
   if(data.enabled&&data.pending&&canControl())await consume(data.pending);
  }catch{unreachable=true;if(latest)paint(latest);if(latest?.available){note.hidden=false;note.textContent='Camera: verbinding controleren…';}}
  finally{running=false;}
 }
 calibrationUI=calibrationControls({container:quick,bind,getStatus:()=>unreachable&&latest?{...latest,connected:false}:latest,cameraOn,changing:()=>changing||starting()||calibrating(),onStatus:paint,pause:()=>action(false),resume:()=>action(true),restart:()=>action(true,true),timeout:requestTimeout});
 if(!window.DartsAndroid&&['127.0.0.1','localhost','::1','[::1]'].includes(location.hostname)){
  const localCalibration=document.createElement('button');localCalibration.id='camera-calibration-nuc';localCalibration.type='button';localCalibration.textContent='Camera’s kalibreren op deze NUC';
  bind(localCalibration,()=>void calibrationUI.open());document.getElementById('top-actions').append(localCalibration);
 }
 poll();setInterval(poll,tabletShell?3000:350);
}
