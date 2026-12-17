const DEVICE_KEY='180hitters.device.v1';
const newDeviceId=()=>crypto.randomUUID?.()||Array.from(crypto.getRandomValues(new Uint8Array(16)),value=>value.toString(16).padStart(2,'0')).join('');
const kinds={mobiel:'Mobiel',tablet:'Tablet',nuc:'NUC',computer:'Computer'};

export function setupClubDevices({getAccount,setAccount,api,openProfile}){
 const $=id=>document.getElementById(id),dialog=$('club-dialog');
 let settings={},registering=null;
 try{settings=JSON.parse(localStorage.getItem(DEVICE_KEY)||'{}');}catch{}
 const account=getAccount(),kind=window.DartsAndroid?.isTabletShell?'tablet':window.DartsAndroid?'mobiel':['127.0.0.1','localhost','::1'].includes(location.hostname)?'nuc':'computer';
 settings={id:account.device?.id||settings.id||newDeviceId(),kind:account.device?.kind||settings.kind||kind,name:account.device?.name||settings.name||kinds[kind]};
 const store=()=>localStorage.setItem(DEVICE_KEY,JSON.stringify(settings));store();
 const style=document.createElement('link');style.rel='stylesheet';style.href='club-profile.css';document.head.append(style);
 const open=document.createElement('button');open.id='club-profile-open';open.type='button';open.textContent='Mijn profiel & apparaten';open.onclick=openProfile;document.getElementById('top-actions').append(open);
 dialog.querySelector('h2').textContent='Mijn profiel & apparaten';
 const sections=document.createElement('div');sections.id='club-profile-sections';sections.innerHTML=`
 <section id="club-device-settings"><h3>Dit apparaat</h3><div class="club-fields"><label>Soort<select id="club-device-kind">${Object.entries(kinds).map(([id,name])=>`<option value="${id}">${name}</option>`).join('')}</select></label><label>Herkenbare apparaatnaam<input id="club-device-name" maxlength="32" autocomplete="off"></label></div><button id="club-device-save" class="wide" hidden>Apparaat opslaan</button></section>
 <details id="club-pair-claim"><summary>Ik heb al een spelersprofiel</summary><p>Open op je gekoppelde apparaat Mijn profiel & apparaten en kies Ander apparaat koppelen. Vul die code hier in.</p><label>Koppelcode<input id="club-pair-input" maxlength="12" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="ABCD 2345"></label><button id="club-pair-join" class="primary wide">Dit apparaat aan mijn profiel koppelen</button><small>Je gebruikt hierna op dit apparaat het profiel van de koppelcode.</small></details>
 <section id="club-devices" hidden><div class="club-admin-head"><h3>Gekoppelde apparaten</h3><button id="club-devices-refresh">Vernieuwen</button></div><p>Een uitnodiging kan naar één apparaat of naar al je apparaten worden gestuurd. Internet en online toegang zijn nodig.</p><div id="club-device-list"></div><button id="club-pair-create" class="primary wide">Ander apparaat koppelen</button><div id="club-pair-code-box" hidden><strong id="club-pair-code"></strong><p id="club-pair-expires"></p><small>Voer deze code alleen op je eigen andere apparaat in. De code werkt één keer.</small></div></section>`;
 sections.append(sections.querySelector('#club-devices'),sections.querySelector('#club-pair-claim'));
 dialog.insertBefore(sections,$('club-register'));
 $('club-device-kind').value=settings.kind;$('club-device-name').value=settings.name;
 const configure=()=>{const token=getAccount().accessToken;if(token)window.DartsAndroid?.configureClubPlayerNotifications?.(token);};
 function accept(data,replace=false){
  const old=getAccount();const next={...(replace?{}:old),member:data.member,accessToken:data.accessToken,device:data.device};delete next.requestToken;
  settings={id:data.device.id,kind:data.device.kind,name:data.device.name};store();setAccount(next);configure();
 }
 async function ensure(force=false){
  const account=getAccount();if(!account.accessToken||account.member?.status!=='approved'||(!force&&account.device))return;
  if(registering)return registering;
  const token=account.accessToken,request=(async()=>{const data=await api('/club/devices/register',{accessToken:token,deviceId:settings.id,kind:settings.kind,name:settings.name});if(getAccount().accessToken===token)accept(data);})();
  registering=request;try{await request;}finally{if(registering===request)registering=null;}
 }
 function render(){
  const approved=getAccount().member?.status==='approved';$('club-devices').hidden=!approved;$('club-device-save').hidden=!approved;
  $('club-pair-claim').open=!approved;$('club-pair-claim').querySelector('summary').textContent=approved?'Een ander spelersprofiel op dit apparaat gebruiken':'Ik heb al een spelersprofiel';
 }
 async function load(){
  if(!getAccount().accessToken||getAccount().member?.status!=='approved')return;
  await ensure();const token=getAccount().accessToken,data=await api('/club/devices/list',{accessToken:token});if(token!==getAccount().accessToken)return;
  const list=$('club-device-list');list.replaceChildren();
  for(const device of data.devices||[]){
   const row=document.createElement('div');row.className='club-device-row';const text=document.createElement('span'),name=document.createElement('strong'),meta=document.createElement('small');
   name.textContent=`${device.name}${device.id===data.currentDeviceId?' (dit apparaat)':''}`;
   meta.textContent=`${kinds[device.kind]||device.kind} · ${device.online?'App actief':'App niet recent gezien'}${!device.online&&device.lastSeen?' · '+new Date(device.lastSeen).toLocaleString('nl-NL'):''}`;text.append(name,meta);
   const remove=document.createElement('button');remove.type='button';remove.textContent='Ontkoppelen';
   remove.onclick=()=>{remove.textContent='Bevestig ontkoppelen';remove.onclick=()=>void action(remove,async()=>{if(device.id===data.currentDeviceId&&document.body.classList.contains('online-session'))throw Error('Verlaat eerst je online dartbaan voordat je dit apparaat ontkoppelt.');await api('/club/devices/revoke',{accessToken:getAccount().accessToken,deviceId:device.id});if(device.id===data.currentDeviceId){setAccount({});window.DartsAndroid?.clearClubProfileNotifications?.();list.replaceChildren();$('club-status').textContent='Dit apparaat is ontkoppeld. Je kunt later opnieuw koppelen.';}else{await load();$('club-status').textContent='Apparaat ontkoppeld.';}});};
   row.append(text,remove);list.append(row);
  }
 }
 async function action(button,operation){button.disabled=true;$('club-status').textContent='';try{await operation();}catch(error){$('club-status').textContent=error.message;}finally{button.disabled=false;}}
 $('club-devices-refresh').onclick=()=>void action($('club-devices-refresh'),load);
 $('club-device-save').onclick=()=>void action($('club-device-save'),async()=>{settings={...settings,kind:$('club-device-kind').value,name:$('club-device-name').value.trim()};store();await ensure(true);await load();$('club-status').textContent='Apparaat opgeslagen.';});
 $('club-pair-create').onclick=()=>void action($('club-pair-create'),async()=>{await ensure();const data=await api('/club/devices/code',{accessToken:getAccount().accessToken});$('club-pair-code').textContent=data.code.slice(0,4)+' '+data.code.slice(4);$('club-pair-expires').textContent='Geldig tot '+new Date(data.expiresAt).toLocaleTimeString('nl-NL',{hour:'2-digit',minute:'2-digit'})+' (maximaal tien minuten).';$('club-pair-code-box').hidden=false;});
 $('club-pair-join').onclick=()=>void action($('club-pair-join'),async()=>{
  if(document.body.classList.contains('online-session'))throw Error('Verlaat eerst je online dartbaan voordat je van spelersprofiel wisselt.');
  const data=await api('/club/devices/claim',{code:$('club-pair-input').value,deviceId:settings.id,kind:$('club-device-kind').value,name:$('club-device-name').value.trim()});
  window.DartsAndroid?.clearClubProfileNotifications?.();accept(data,true);$('club-pair-input').value='';$('club-pair-code-box').hidden=true;await load();$('club-status').textContent=`Dit apparaat is gekoppeld aan ${data.member.name}. Uitnodigingen voor dit apparaat komen hier binnen.`;
 });
 document.addEventListener('club-account-updated',render);render();
 return {ensure,load};
}
