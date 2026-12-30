import {replaceViewChildren} from './render-view.js';
import {applyGameAppearance} from './appearance-game.js';
import {renderVisualGame} from './visual-games.js';
import {updateControl,controllerRefreshed,canControl,takeControl} from './controller.js';
import './dialog-navigation.js';
import {renderDartSlots} from './dart-editor.js';
import {startBots,paintBot} from './bot-runner.js';
import {cameraControls} from './autoscoring.js';
import {applyCameraEvent} from './autoscoring-rules.js';
import './match-transfer.js';
import './desktop-update.js';
import {onlineSessionForNewMatch,leaveOnlineForNewMatch,prepareOnlineDart,replayOnlineMatch,onlineTurnAllowed,advanceOnlineLeg} from './online.js';
import {newRematch} from './rematch.js';
import {vaultDeadline,vaultRemaining,rebaseVaultClock,vaultNow} from './vault-rules.js';
import {clockText} from './vault-view.js';
import {rematchPrompt} from './rematch-dialog.js';
import {renderLives,renderLivesSummary} from './ten-lives.js';
import {matchSummary,renderLegTable} from './match-summary.js';
import {renderGameReport} from './game-reports.js';
import {renderScreenOverview,ensureScreenInputShortcut} from './screen-overview.js';
import {replayTurns} from './replay.js';
import {celebrateScore,celebrateDraft,clearEffect} from './celebration.js';
import {paintGameFeedback} from './game-feedback.js';
import {showWinner} from './winner.js';
import {renderFourInRow,fourCellLabel,fourSymbols as fourPlayerSymbols} from './four-in-row.js';
import {renderSonnyGame,sonnyAutoCommit,sonnyGameIds,sonnyGameNames} from './sonny-games.js';
import {newMatch,applyTurn,nextLeg,validX01Total,checkout,setupShot,possibleTotal,makeDart,previewTurn,previewCricket,previewGotcha,previewBobs27,playerStats} from './engine.js';
const phoneLayout=matchMedia('(max-width:600px)');
function mobileLayout(){document.body.classList.toggle('remote-control',!!window.DartsAndroid||new URLSearchParams(location.search).has('android')||new URLSearchParams(location.search).get('remote')==='1'||phoneLayout.matches);}
phoneLayout.addEventListener('change',mobileLayout);mobileLayout();
const $=id=>document.getElementById(id),key='oche.match.v1';
ensureScreenInputShortcut();
// Gotcha resetknoppen horen bij de hele beurt en blijven daardoor zichtbaar
// in zowel Beurttotaal als Per pijl.
$('total-input').before($('gotcha-total-options'));
const androidLocal=window.DartsAndroid?.isLocalMode?.()===true;
const tabletShell=window.DartsAndroid?.isTabletShell===true;
const connectedLabel=androidLocal?`Lokaal op deze ${tabletShell?'tablet':'telefoon'}`:'Verbonden met NUC';
const savedLabel=androidLocal?'Lokaal opgeslagen':'Opgeslagen op NUC';
if(window.DartsAndroid){
 document.documentElement.classList.add('android-shell');
 const modeStatus=document.createElement('p');modeStatus.id='mode-status';
 modeStatus.className=androidLocal?'local':'nuc controller-inactive';
 modeStatus.textContent=androidLocal?'LOKAAL':'NUC';
 modeStatus.setAttribute('role','status');
 modeStatus.setAttribute('aria-label',androidLocal?`Lokale modus op deze ${tabletShell?'tablet':'telefoon'}`:'Bedieningsstatus van de NUC controleren');
 document.querySelector('header').prepend(modeStatus);
}
let historyOpen=false;
try{historyOpen=localStorage.getItem('axelman8.historyOpen')==='true';}catch{}
function renderHistoryMenu(){
 document.body.classList.toggle('history-open',historyOpen);
 $('toggle-history').setAttribute('aria-expanded',String(historyOpen));
 $('toggle-history').textContent=historyOpen?'Beurtbediening inklappen':'Beurtbediening uitklappen';
}
$('toggle-history').onclick=()=>{historyOpen=!historyOpen;try{localStorage.setItem('axelman8.historyOpen',String(historyOpen));}catch{}renderHistoryMenu();};
renderHistoryMenu();
let state=null,undo=[],future=[],pendingTurns=[],pendingReason='',editingPending=false,historyNavigation=false,entry='',dartList=[],multiplier=1,mode='total',preferredMode='total',modeOverride=null,editTurn=null,gotchaRule='end',editingCurrentMatch=false,selectedDart=null,livesCorrection=[];
const cricket=()=>state&&['cricket','tactics'].includes(state.game);
const totalAllowed=()=>!!state&&!['bobs27','tenlives','fourinarow',...sonnyGameIds].includes(state.game);
function renderLivesGame(){renderLives(state,{dart:hit=>{if(editTurn){if(selectedDart===null){message('Selecteer eerst de pijl die je wilt aanpassen.');return;}livesCorrection[selectedDart]=hit;renderLivesGame();}else commit({trainingHit:hit});},misses:count=>commit({trainingMisses:count}),undo:()=>$('undo').click(),redo:()=>goForward(),canUndo:undo.length>0,canRedo:future.length>0,toggle:()=>$('toggle-input').click(),correction:editTurn?livesCorrection:null,selectedDart,select:index=>{selectedDart=index;renderLivesGame();},remove:()=>{livesCorrection.pop();selectedDart=null;renderLivesGame();},confirm:()=>commit({trainingResults:[...livesCorrection]})});}
const correctingDarts=()=>Array.isArray(editTurn?.hits);
function selectCorrectionDart(index){selectedDart=index;multiplier=dartList[index]?.mult||1;renderInput();message(`Pijl ${index+1} geselecteerd. Kies de juiste treffer en bevestig daarna de beurt.`);}
function replaceCorrectionDart(dart){
 if(!correctingDarts())return false;
 if(selectedDart===null){message('Selecteer eerst de pijl die je wilt aanpassen.');return true;}
 dartList[selectedDart]=dart;multiplier=1;renderInput();publishDraft();return true;
}

const namesOfRules={single:'Straight',double:'Double',master:'Master'};
const scoringNames={standard:'Standard','cut-throat':'Cut Throat','no-score':'No Score'};
function migrate(s){
 if(s.version===2)return s;
 const base=newMatch(s.players.map(p=>p.name),s.start,s.out,s.target,{maxRounds:0});
 return {...base,...s,version:2,players:s.players.map((p,i)=>({...base.players[i],...p,setLegs:p.legs})),turns:s.history.filter(h=>h.leg===s.leg).length,round:Math.floor(s.history.filter(h=>h.leg===s.leg).length/s.players.length)+1};
}
try{const saved=JSON.parse(localStorage.getItem(key));if([1,2].includes(saved?.state?.version)&&saved.state.players?.length){state=migrate(saved.state);undo=(saved.undo||[]).map(s=>migrate(s.historyLength===undefined?s:{...s,history:state.history.slice(0,s.historyLength)}));}}catch{}
let revision=-1, ready=false, syncing=false, busy=false, confirmed=null,resultDismissedOffline=false;
let lastRemoteScreenActivity=null;
let botTicket=null;
const draftOwner=Date.now().toString(36)+Math.random().toString(36).slice(2);
let sharedDraft=null,draftSequence=0,draftWrites=0;
async function publishDraft(){
 if(!state||state.phase!=='playing'||!ready||busy||!onlineTurnAllowed(state))return;
 const payload={revision,owner:draftOwner,seq:++draftSequence,hits:dartList.map(({number,mult,cell,label,needsBullCorner,seaShips})=>({number,mult,cell,label,...(needsBullCorner?{needsBullCorner:true}:{}),...(seaShips?{seaShips}:{})})),entry:mode==='total'&&!cricket()?entry:'',...(botTicket?{_bot:botTicket}:{})};
 document.dispatchEvent(new CustomEvent('dart-draft-changed',{detail:payload}));
 draftWrites++;
 try{const res=await fetch('/api/draft',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal:AbortSignal.timeout(4000)});if(!res.ok&&payload.revision===revision)message('Pijlen niet gesynchroniseerd. Controleer de stand.');return res.ok;}catch{if(payload.revision===revision)message('Pijlen niet gesynchroniseerd. Controleer je verbinding.');return false;}
 finally{draftWrites--;}

}
const localScreen=['127.0.0.1','localhost','::1'].includes(location.hostname)&&!window.DartsAndroid&&new URLSearchParams(location.search).get('remote')!=='1';
function packState(s){const {history,...rest}=s;return {...rest,historyLength:history.length};}
function snapshot(){
 const history= [state,...future.map(item=>item.state)].filter(Boolean).reduce((all,s)=>s.history.length>all.length?s.history:all,[]);
 return {state,gotchaRule,inputPreferenceVersion:1,preferredMode,modeOverride,editTurn,historyNavigation,pendingTurns,pendingReason,editingPending,undo:undo.map(packState),future:future.map(item=>({...item,state:packState(item.state)})),timelineHistory:future.length?history:undefined};
}
function restore(match){
 state=match?.state||null;editTurn=match?.editTurn||null;gotchaRule=match?.gotchaRule==='manual'?'manual':'end';
 preferredMode=match?.inputPreferenceVersion===1&&match?.preferredMode==='dart'?'dart':'total';
 modeOverride=(match?.inputPreferenceVersion===1||editTurn)&&['total','dart'].includes(match?.modeOverride)?match.modeOverride:null;
 const history=match?.timelineHistory||state?.history||[];
 const unpack=s=>{if(s.historyLength===undefined)return s;const {historyLength,...rest}=s;return {...rest,history:history.slice(0,historyLength)};};
 undo=(match?.undo||[]).map(unpack);
 future=(match?.future||[]).map(item=>({...item,state:unpack(item.state)}));
 pendingTurns=match?.pendingTurns||[];pendingReason=match?.pendingReason||'';editingPending=!!match?.editingPending;
 historyNavigation=!!match?.historyNavigation;
}
function cache(){
 const value=JSON.stringify(snapshot());
 try{localStorage.setItem(key,value);}catch{}
 try{window.DartsAndroid?.saveSnapshot?.(value);}catch{}
}
function connection(ok,text){
 const recovered=ok&&!ready;
 ready=ok;$('saved').textContent=text;$('connection-status').textContent=text;$('connection-status').classList.toggle('offline',!ok);
 document.dispatchEvent(new CustomEvent('nuc-connection-status',{detail:{ready:ok}}));
 $('result-later').hidden=ok;
 if(recovered&&resultDismissedOffline){resultDismissedOffline=false;render();message('Verbinding hersteld. Kies hoe je verder wilt.');}
}
function receive(data){
 if(!data.match?.historyNavigation)celebrateScore(confirmed,data.match);
 revision=data.revision;confirmed=data.match;sharedDraft=null;
 restore(data.match);cache();
 // A game change from the phone must be visible on the NUC, even when its
 // local navigation menu was opened before the remote controller took over.
 if(localScreen&&data.control?.owner)document.dispatchEvent(new Event('close-navigation'));
 for(const d of document.querySelectorAll('dialog[open]'))if(!d.classList.contains('app-dialog')&&!d.classList.contains('online-dialog')&&!['new-match-dialog','connection-health-dialog','matches-dialog','matches-report-dialog','header-menu','autoscoring-dialog','players-dialog','network-dialog','layout-dialog','transfer-dialog','desktop-update-dialog'].includes(d.id))d.close();
 resetInput();restoreTurnInput();render();
 document.dispatchEvent(new CustomEvent('match-synchronized',{detail:confirmed}));
}
// The online relay already knows the final state before the regular local
// polling cycle sees its new revision. Show the shared winner screen directly
// on both devices, while the saved local state remains the source of truth.
document.addEventListener('online-match-finished',event=>{
 const match=event.detail;
 if(!match?.state||!['won','leg'].includes(match.state.phase))return;
 celebrateScore(confirmed,match);
 restore(match);confirmed=match;cache();resetInput();render();
});
async function persist(keepModeOverride=false,restoredTurn=null){
 editTurn=restoredTurn;
 // Only restored historical input temporarily overrides the saved preference.
 if(!keepModeOverride)modeOverride=null;
 busy=true;
 try{
  const res=await fetch('/api/state',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({revision,match:snapshot(),...(botTicket?{_bot:botTicket}:{})}),signal:AbortSignal.timeout(5000)});
  const data=await res.json();
  if(res.status===423){restore(confirmed);resetInput();render();message('Een ander apparaat bedient de partij. Kies Bediening overnemen onder NUC & verbinding.');return false;}
  if(res.status===409){receive(data);connection(true,connectedLabel);message('Een ander apparaat heeft de partij gewijzigd. Controleer de stand en voer je beurt opnieuw in.');return false;}
  if(!res.ok)throw Error(data.error||'Opslaan mislukt');
  if(!data.match?.historyNavigation)celebrateScore(confirmed,data.match);
  revision=data.revision;confirmed=data.match;sharedDraft=null;cache();connection(true,savedLabel);document.dispatchEvent(new CustomEvent('match-persisted',{detail:confirmed}));return true;
 }catch(e){restore(confirmed);resetInput();render();connection(false,'Geen bevestiging van NUC - wacht op verbinding');message('Controleer de stand zodra de verbinding terug is voordat je opnieuw invoert.');return false;}
 finally{busy=false;}
}
async function synchronize(){
 if(syncing||busy||draftWrites)return;syncing=true;const requestedRevision=revision,requestedDraftSequence=draftSequence;
 try{
  const res=await fetch('/api/state',{cache:'no-store',headers:{'X-Darts-Revision':String(revision)},signal:AbortSignal.timeout(4000)});if(!res.ok)throw Error();
  const data=await res.json();
  updateControl(data.control);
  if(localScreen){
   const activity=data.control?.owner?JSON.stringify([data.control.owner,data.control.epoch,data.revision,data.draft?.hits,data.draft?.entry]):null;
   if(activity&&activity!==lastRemoteScreenActivity)document.dispatchEvent(new Event('close-navigation'));
   lastRemoteScreenActivity=activity;
  }
  if(busy||revision!==requestedRevision)return;
  // An explicitly cleared server state wins over a browser's old cached game.
  if(data.match===null&&data.revision===0&&revision===-1&&localScreen&&state){revision=data.revision;if(!await persist())return;}
  else if(data.revision!==revision)receive(data);
  if(!draftWrites&&requestedDraftSequence===draftSequence){
   const draft=data.draft?.revision===revision?data.draft:null;
   document.dispatchEvent(new CustomEvent('dart-draft-observed',{detail:draft}));
   const hits=draft?draft.hits||[]:editTurn?.hits||[];
   const nextEntry=draft?draft.entry||'':editTurn&&!editTurn.hits?String(editTurn.score??0):'';
   if(nextEntry&&mode!=='total'&&state?.game==='x01')setMode('total');if(entry!==nextEntry){entry=nextEntry;renderInput();}
   const next=['fourinarow','seabattle'].includes(state?.game)?structuredClone(hits):hits.map(d=>makeDart(d.number,d.mult));
   if(JSON.stringify(next)!==JSON.stringify(dartList)){
    sharedDraft=null;dartList=next;multiplier=1;
    if(next.length&&!(cricket()&&mode==='total'))setMode('dart');
    message();renderInput();
   }
  }
  connection(true,data.storageWarning||connectedLabel);
  controllerRefreshed();
 }catch{connection(false,'Geen verbinding met NUC - invoer tijdelijk geblokkeerd');}
 finally{syncing=false;}
}
document.addEventListener('controller-refresh',()=>{revision=-1;void synchronize();});
document.addEventListener('prepare-phone-transfer',async()=>{
 if(busy||!ready||!state)return;
 busy=true;
 try{
  const end=Date.now()+6000;
  while(draftWrites&&Date.now()<end)await new Promise(resolve=>setTimeout(resolve,80));
  if(draftWrites){message('Wacht tot de invoer is opgeslagen en probeer opnieuw.');return;}
  window.DartsAndroid?.prepareNucTransfer?.();
 }finally{busy=false;}
});
for(const type of ['click','submit','keydown'])document.addEventListener(type,e=>{
 if(e.target.closest('.dialog-back'))return;
 if(e.target.closest('#bluetooth-open,#bluetooth-dialog'))return;
 if(e.target.closest('#autodarts-updater-open,#autodarts-updater-dialog,#camera-calibration-open,#camera-calibration-dialog,#appearance-open,#appearance-dialog,#camera-game-controls,#new-match-dialog,#rematch-dialog,#nuc-recovery'))return;
 if((!ready||busy)&&!e.target.closest('.orders-rules-open,#orders-rules-dialog,#result-later, .result-local-continue, .lives-summary-share, .game-report-share, #matches-dialog,#matches-report-dialog,#archive-report-dialog, #connection-health, #connection-health-dialog, #mouse-control-open, #mouse-control-dialog, #team-manager-dialog, #team-manager, #edit-match, #tablet-mode-overlay, #desktop-update-action, #desktop-update-dialog, #transfer-dialog, #take-control, #header-menu, #layout-open, #layout-dialog, #toggle-toolbar, #mobile-dock, #fullscreen, #open-kiosk, #network-open, #network-dialog, #players-list, #players-dialog, #android-app-action, #android-update-action, #android-download-dialog, .wizard-video-link, #game-video-dialog, #online-video-dialog, #club-open, #club-profile-open, #club-dialog, #online-host-open, #online-new-open, #online-join-open, #online-leave-open, #online-invitations-open,#online-invite-notice, #online-club-invite-dialog, #online-invitations-dialog, #online-dialog, #online-starter')){e.preventDefault();e.stopImmediatePropagation();}
},true);
function message(text=''){$('message').textContent=text;}
function button(text,handler){const b=document.createElement('button');b.type='button';b.textContent=text;b.onclick=handler;return b;}
function resetInput(){entry='';dartList=[];multiplier=1;selectedDart=null;livesCorrection=[];message();renderInput();}
function paintMoment(){if(historyNavigation||editTurn)clearEffect();else celebrateDraft(state,dartList,applyTurn);}
function renderInput(){try{return renderInputContent();}finally{paintGameFeedback(state,dartList);applyGameAppearance(state);paintMoment();}}
function renderInputContent(){
 paintBot(state,dartList,!!editTurn);
 renderVisualGame(state,dartList,{refresh:renderInput,hit:number=>{setMode('dart');addDart(number,multiplier);},multiplier,setMultiplier:value=>{multiplier=value;renderInput();},editing:correctingDarts(),selectedDart,select:selectCorrectionDart,reset:resetGotchaOpponent,memberIndex:index=>teamMemberIndex(state,state.players[index])});
 if(state?.game==='tenlives'){renderLivesGame();return;}
 if(state?.game==='fourinarow'){renderFourGame();return;}
 if(sonnyGameIds.includes(state?.game)){renderSonny();return;}
 $('training-status').hidden=!state?.training121&&state?.game!=='bobs27';
 if(state?.training121){
  const live=previewTurn(state,dartList),used=state.trainingDarts+(live.bust?3:dartList.length);
  const attempt=state.players[state.active].trainingAttempt||1;
  $('training-status').textContent=`${state.players[state.active].name} | Poging ${attempt} | Start ${state.start} | ${Math.max(0,9-used)} van 9 darts over`;
 }
 if(state?.game==='bobs27'){
  const live=previewBobs27(state,dartList),target=live.target===25?'Bull':'D'+live.target;
  $('training-status').textContent=`${state.players[state.active].name} | Ronde ${state.round} van 21 | Doel ${target} | Score ${live.score} | ${live.hits} raak`;
 }
 $('entry').textContent=entry||'0';
 // Gotcha reset actions live on the opponent cards, also with input collapsed.
 $('gotcha-total-options').hidden=true;
 $('gotcha-reset').hidden=true;
 $('gotcha-targets').replaceChildren();
 $('gotcha-reset-summary').hidden=true;
 const opening=state?.game==='x01'&&!state.players[state.active].opened;
 $('total-rule-note').hidden=!opening&&state?.game!=='gotcha';
 $('total-rule-note').textContent=opening?`${state.inMode==='double'?'Dubbel-in':'Master-in'}: tel alleen punten vanaf de eerste geldige ${state.inMode==='double'?'dubbel':'dubbel of triple'}. Nog niet in? Vul 0 in.`:state?.game==='gotcha'?'Gelijke eindscore zet een tegenstander automatisch op nul. Gebruik de aparte spelersknoppen voor tussentijdse treffers.':'';
 const displayedDarts=state?.game==='bobs27'?dartList.map(dart=>({...dart,label:dart.number===state.bobsTarget&&dart.mult===2?'RAAK':'MIS'})):dartList;
 renderDartSlots($('dart-slots'),displayedDarts,{editing:correctingDarts(),selected:selectedDart,select:selectCorrectionDart});
 document.querySelectorAll('[data-multiplier]').forEach(b=>b.classList.toggle('selected',Number(b.dataset.multiplier)===multiplier));
 renderCheckout();if(cricket())renderBoard();
 renderScreenOverview(state,mode,entry,dartList);
}
function renderCheckout(){
 if(!state||cricket())return;
 if(state.game==='gotcha'){renderGotcha();return;}
 if(state.game==='bobs27'){renderBobs27();return;}
 $('points-preview').hidden=true;
 const live=mode==='dart',preview=previewTurn(state,live?dartList:[]),p=state.players[state.active];
 document.querySelectorAll('#players .remaining').forEach((el,i)=>{
 if(!state.players[i])return;
 const pending=i===state.active&&live&&state.phase==='playing';
 el.textContent=pending?preview.remaining:state.players[i].remaining;
 el.classList.toggle('pending-points',pending&&dartList.length>0&&preview.remaining!==p.remaining);
 });
 const opening=$('players').children[state.active]?.querySelector('.player-statistics span:last-child b');
 if(opening)opening.textContent=preview.opened?p.best:'NOG IN';
 let title, note;
 if(preview.bust){title='Bust - '+p.remaining+' blijft staan';note='De beurt wordt automatisch opgeslagen.';}
 else if(preview.finished){title='Uitgegooid!';note='De uitgooi wordt automatisch opgeslagen.';}
 else if(!preview.dartsLeft){title=preview.remaining+' over';note='Drie pijlen ingevoerd. De beurt wordt automatisch opgeslagen.';}
 else if(!preview.opened){title=namesOfRules[state.inMode]+'-in nodig';note=preview.dartsLeft+' pijlen over. Pijlen tellen pas vanaf een geldige opening.';}
 else {title=preview.remaining+' over - '+preview.dartsLeft+(preview.dartsLeft===1?' pijl':' pijlen');
  note=preview.route?'Mogelijke uitgooi met de resterende pijlen.':'Geen uitgooi mogelijk met de resterende pijlen.';
  note+=live?' Na de laatste pijl gaat de beurt automatisch door.':' Tik op Per pijl om het advies na iedere worp bij te werken.';
 }
 const setup=state.phase==='playing'&&preview.opened&&!preview.bust&&!preview.finished&&!preview.route?setupShot(preview.remaining,state.out,preview.dartsLeft,state.bull):null;
 if(setup)note=`Advies laatste pijl: ${setup.label}. Dan blijft ${setup.remaining} over voor ${setup.next.join(' ? ')} in je volgende beurt.`;
 $('checkout-title').textContent=title;$('checkout-note').textContent=note;
 replaceViewChildren($('checkout'),...(preview.route||(setup?[setup.label]:['-'])).map(t=>{const b=document.createElement('b');b.textContent=t;return b;}));
 const ended=live&&(preview.bust||preview.finished||dartList.length===3);
 $('board-keys').querySelectorAll('button').forEach(b=>b.disabled=(!correctingDarts()&&ended)||state.phase!=='playing');
}
function renderBobs27(){
 const pending=state.phase==='playing'?dartList:[],v=previewBobs27(state,pending),p=state.players[state.active],target=v.target===25?'Bull':'D'+v.target;
 document.querySelectorAll('#players .remaining').forEach((score,i)=>{if(!state.players[i])return;const active=i===state.active;score.textContent=active?v.score:state.players[i].remaining;score.classList.toggle('pending-points',active&&v.score!==p.remaining);});
 $('points-preview').hidden=!pending.length;$('points-preview').textContent=pending.length?`${v.hits} van ${pending.length} pijlen raak op ${target}`:'';
 $('checkout-title').textContent=`Doel: ${target}`;
 $('checkout-note').textContent=`Drie pijlen. Iedere treffer is +${v.value}; bij nul treffers gaat ${v.value} van je score af. Bij 0 of lager stopt de training.`;
 replaceViewChildren($('checkout'),...[target,`${v.hits} raak`].map(t=>{const b=document.createElement('b');b.textContent=t;return b;}));
 $('board-keys').querySelectorAll('button').forEach(b=>b.disabled=(!correctingDarts()&&pending.length===3)||state.phase!=='playing');
}
function fourDart(cell){
 const id=state.fourBoard[cell],mult=id==='bb'?2:id.startsWith('sb')?1:multiplier,prefix=mult===2?'D':mult===3?'T':'';
 return {cell,mult,number:id==='bb'||id.startsWith('sb')?25:Number(id.slice(1)),label:id==='bb'?'BB':prefix+fourCellLabel(id)};
}
function addFourDart(cell=null){
 if(replaceCorrectionDart(cell===null?{cell:null,mult:1,number:0,label:'Mis'}:fourDart(cell)))return;
 const unresolved=dartList.findIndex(hit=>hit.needsBullCorner);
 if(unresolved>=0){
  if(cell===null||!state.fourBoard[cell]?.startsWith('sb')||state.fourOwners[cell]!==null||dartList.some((hit,index)=>index!==unresolved&&hit.cell===cell)){message('Kies één van de vrije sB-hoekvakken.');return;}
  void chooseFourBullCorner(unresolved,cell);
  return;
 }
 if(dartList.length>=3)return;
 dartList.push(cell===null?{cell:null,mult:1,number:0,label:'Mis'}:fourDart(cell));
 completeFourInput();
}
async function chooseFourBullCorner(index,cell){
 if(busy)return;busy=true;let selected=false;
 try{
  const choice={index,cell,startedAt:state.startedAt,turns:state.turns,active:state.active},body=JSON.stringify({revision,owner:draftOwner,seq:++draftSequence,hits:dartList,entry:'',bullChoice:choice});
  const send=()=>fetch('/api/draft',{method:'POST',headers:{'Content-Type':'application/json'},body,signal:AbortSignal.timeout(5000)});
  let response;try{response=await send();}catch(error){if(!['TimeoutError','TypeError'].includes(error.name))throw error;response=await send();}
  const data=await response.json();
  if(!response.ok&&response.status!==409)throw Error(data.error||'sB-keuze niet opgeslagen. Probeer opnieuw.');
  if(!data.match)throw Error('Werk de NUC bij om single-bullvakken met de camera te kiezen.');
  const saved=data.draft?.hits?.[index],sameVisit=['startedAt','turns','active'].every(key=>data.match.state[key]===choice[key]);
  selected=response.ok||(sameVisit&&saved?.number===25&&saved.mult===1&&saved.cell===cell&&!saved.needsBullCorner);
  receive(data);dartList=structuredClone(data.draft?.hits||[]);renderFourGame();
  if(!selected)message('De worpen zijn bijgewerkt. Kies opnieuw een oplichtend sB-vak.');
 }catch(error){message(error.message||'sB-keuze niet opgeslagen. Probeer opnieuw.');}
 finally{busy=false;}
 if(selected)completeFourInput(false);
}
function completeFourInput(publish=true){
 // Resolving an earlier bull may reveal a winning dart before later physical
 // throws. End on that winning dart, exactly as with ordinary live input.
 for(let count=1;count<=dartList.length;count++){
  if(dartList[count-1].needsBullCorner)break;
  try{const hits=dartList.slice(0,count);if(applyTurn(state,{hits}).phase!=='playing'){void commit({hits});return;}}catch{}
 }
 if(dartList.length===3&&!dartList.some(hit=>hit.needsBullCorner))void commit({hits:[...dartList]});
 else{renderFourGame();if(publish)publishDraft();}
}
function renderFourGame(){
 if(!state||state.game!=='fourinarow')return;
 $('setup').hidden=true;$('game').hidden=false;$('players').hidden=true;$('fourinarow-root').hidden=false;
 document.body.classList.remove('cricket-game','training-game');mode='dart';
 const current=state.players[state.active];$('match-label').textContent=`4 OP EEN RIJ / RONDE ${state.round}`;
 $('turn-label').hidden=false;$('turn-label').textContent=state.phase==='playing'?`${current.name} is aan de beurt`:state.winner===null?'Gelijkspel':`${state.players[state.winner].name} heeft 4 op een rij!`;
 $('undo').disabled=!undo.length;$('redo').disabled=!future.length;
 renderFourInRow($('fourinarow-root'),state,dartList,{multiplier,editing:correctingDarts(),selectedDart,select:selectCorrectionDart,hit:addFourDart,miss:()=>addFourDart(null),remove:()=>{dartList.pop();selectedDart=null;renderFourGame();publishDraft();},confirm:()=>commit({hits:[...dartList]}),setMultiplier:value=>{multiplier=value;renderFourGame();}});paintGameFeedback(state,dartList);applyGameAppearance(state);paintMoment();
}
function sonnyDart(number){const mult=number===0?1:number===25?(multiplier===1?1:2):multiplier;return makeDart(number,mult);}
let seaInputQueue=Promise.resolve();
function addSonnyDart(number=0){
 if(state?.game==='seabattle'){const startedAt=state.startedAt,turns=state.turns,hit=sonnyDart(number);seaInputQueue=seaInputQueue.then(async()=>{if(state?.startedAt!==startedAt||state.turns!==turns)return;const dart=await prepareOnlineDart(state,hit,selectedDart??dartList.length);if(state?.startedAt!==startedAt||state.turns!==turns)return;if(replaceCorrectionDart(dart))return;if(dartList.length>=3)return;dartList.push(dart);if(sonnyAutoCommit(state,dartList))await commit({hits:[...dartList]});else{renderSonny();await publishDraft();}}).catch(error=>message(error.message));return;}
 if(replaceCorrectionDart(sonnyDart(number)))return;
 if(dartList.length>=3)return;dartList.push(sonnyDart(number));
 if(sonnyAutoCommit(state,dartList))void commit({hits:[...dartList]});else{renderSonny();publishDraft();}
}
function renderSonny(){
 if(!state||!sonnyGameIds.includes(state.game))return;
 $('setup').hidden=true;$('game').hidden=false;$('players').hidden=true;$('fourinarow-root').hidden=true;$('sonny-root').hidden=false;document.body.classList.remove('cricket-game','training-game');mode='dart';
 const current=state.players[state.active];$('match-label').textContent=sonnyGameNames[state.game].toUpperCase();$('turn-label').hidden=false;$('turn-label').textContent=`${current.name} is aan de beurt`;
 $('undo').disabled=!undo.length;$('redo').disabled=!future.length;
 renderSonnyGame($('sonny-root'),state,dartList,{refresh:renderInput,multiplier,editing:correctingDarts(),selectedDart,select:selectCorrectionDart,hit:addSonnyDart,miss:()=>addSonnyDart(0),remove:()=>{dartList.pop();selectedDart=null;renderSonny();publishDraft();},confirm:()=>commit({hits:[...dartList]}),setMultiplier:value=>{multiplier=value;renderSonny();}});paintGameFeedback(state,dartList);applyGameAppearance(state);paintMoment();
}
function renderGotcha(){
 const pending=state.phase==='playing'?dartList:[],v=previewGotcha(state,pending),p=v.players[state.active];
 document.querySelectorAll('#players .gotcha-player-reset').forEach(reset=>{const score=v.players[Number(reset.dataset.playerIndex)]?.remaining||0;reset.disabled=state.phase!=='playing'||!!state.players[state.active].bot||score<=0;reset.title=`Huidige score: ${score}`;});
 document.querySelectorAll('#players .remaining').forEach((el,i)=>{if(!v.players[i])return;el.textContent=v.players[i].remaining;el.classList.toggle('pending-points',v.players[i].remaining!==state.players[i].remaining);});
 $('points-preview').hidden=!v.resets.length;$('points-preview').textContent='GOTCHA! '+v.resets.map(i=>state.players[i].name+' naar 0').join(' / ');
 $('checkout-title').textContent=v.bust?'Bust - terug naar '+p.remaining:v.finished?state.start+' bereikt!':(state.start-p.remaining)+' nodig om te winnen';
 $('checkout-note').textContent=v.bust?'Je eigen beurt vervalt. Eerdere Gotcha-treffers blijven staan. De beurt gaat automatisch door.':v.finished?'De partij wordt automatisch afgesloten.':`Doel: ${state.start} / ${namesOfRules[state.out]}-out. Raak de score van een tegenstander om die terug te zetten op 0.`;
 const route=!v.bust&&!v.finished?checkout(state.start-p.remaining,state.out,3-v.used):null;
 replaceViewChildren($('checkout'),...(route||['-']).map(t=>{const b=document.createElement('b');b.textContent=t;return b;}));
 $('board-keys').querySelectorAll('button').forEach(b=>b.disabled=(!correctingDarts()&&(v.bust||v.finished||pending.length===3))||state.phase!=='playing');
}
function setMode(m){
 mode=totalAllowed()?m:'dart';
 $('submit').hidden=(mode==='total'&&!cricket())||(mode==='dart'&&!editTurn);
 $('total-input').hidden=mode!=='total'||cricket();
 $('dart-input').hidden=mode!=='dart'&&!cricket();
 $('mode-total').hidden=!totalAllowed();
 $('mode-total').classList.toggle('selected',mode==='total');$('mode-dart').classList.toggle('selected',mode==='dart');
 $('visit-mode-note').hidden=!(cricket()&&mode==='total');
}

function setupCopy(editing){
 document.body.classList.toggle('editing-current-match',editing);
 const title=$('setup').querySelector('h1'),submit=$('setup-form').querySelector('button[type="submit"]');
 title.textContent=editing?'Partij-instellingen aanpassen':'Tijd voor een potje darts.';
 submit.textContent=editing?'Wijzigingen toepassen':'Start partij';
 let note=$('edit-match-note');
 if(!note){note=document.createElement('p');note.id='edit-match-note';note.className='muted';$('setup-form').prepend(note);}
 note.hidden=!editing;
 note.textContent='Alle instellingen zijn aanpasbaar. Compatibele wijzigingen behouden de stand. Bij een ander speltype, een andere beginscore, een ander spelersaantal of een andere starter vraagt de app eerst toestemming om de scorestand opnieuw te beginnen.';
}
function showSetup(){editingCurrentMatch=false;setupCopy(false);document.querySelector('main').scrollTop=0;window.scrollTo(0,0);$('setup').hidden=false;$('game').hidden=true;$('cancel').hidden=!state;$('setup-form').hidden=true;$('category-cancel').hidden=!state;for(const id of ['category-match','category-training'])$(id).setAttribute('aria-pressed','false');}
function chooseCategory(training){
 $('game-type').value=training?'training':$('game-type').value==='training'?'x01':$('game-type').value;
 $('setup-form').hidden=false;$('category-cancel').hidden=true;
 $('category-match').setAttribute('aria-pressed',String(!training));$('category-training').setAttribute('aria-pressed',String(training));
 settings();
 document.dispatchEvent(new CustomEvent('tablet-edit-match-open',{detail:{selected:training?(state?.training121?'121':state?.game||'x01'):state?.game||'x01'}}));
}
$('category-match').onclick=()=>chooseCategory(false);$('category-training').onclick=()=>chooseCategory(true);$('category-cancel').onclick=()=>render();
function buildKeys(){
 if(state.game==='bobs27'){
  const miss=button('MIS',()=>addDart(0,1));miss.id='miss-dart';
  const hit=button('RAAK',()=>addDart(state.bobsTarget,2));hit.id='bobs-hit';hit.className='primary';
  $('board-keys').replaceChildren(miss,hit);return;
 }
 const numbers=cricket()?state.numbers.filter(n=>n!==25):Array.from({length:20},(_,i)=>i+1);
 $('board-keys').replaceChildren(...numbers.map(n=>button(n,()=>addDart(n,multiplier))));
 const miss=button('Mis',()=>addDart(0,1));miss.id='miss-dart';
 $('board-keys').append(miss,button(state?.game==='x01'&&state.bull==='50/50'?'Buitenbull 50':'25',()=>addDart(25,1)),button('Bull',()=>addDart(25,2)));
 if(state.game==='tactics'){
  const remove=button('Laatste pijl wissen',()=>$('remove-dart').click());remove.id='tactics-remove';remove.dataset.action='remove';
  const confirm=button('Beurt bevestigen',()=>$('submit').click());confirm.id='tactics-confirm';confirm.dataset.action='confirm';
  $('board-keys').append(remove,confirm);
 }

}
function renderBoard(){
 const pending=state.phase==='playing'?(dartList.length?dartList:sharedDraft?.hits||[]):[];
 const preview=previewCricket(state,pending);
 const gains=preview.players.map((p,i)=>({name:p.name,points:p.cricketPoints-state.players[i].cricketPoints})).filter(p=>p.points>0);
 document.querySelectorAll('#players .remaining').forEach((el,i)=>{
  if(!preview.players[i])return;
  el.textContent=preview.players[i].cricketPoints;
  el.classList.toggle('pending-points',preview.players[i].cricketPoints!==state.players[i].cricketPoints);
 });
 $('points-preview').textContent=gains.length?'Voorlopig: '+gains.map(p=>`${p.name} +${p.points}`).join(' / '):'';
 $('points-preview').hidden=!gains.length;
 const pendingMarks=target=>pending.filter(d=>d.number===target).reduce((sum,d)=>sum+d.mult,0);
 $('cricket-live').textContent=pending.length?'Nog bevestigen: '+pending.map(d=>makeDart(d.number,d.mult).label).join(' / '):state.players.length===1?(state.scoring==='no-score'?'Solo: alleen marks, puntentelling staat uit':'Solo: extra treffers na sluiten tellen als punten'):'Blauw = geraakt | Groen = gesloten';
 $('cricket-live').classList.toggle('pending',pending.length>0);
 const table=document.createElement('table');table.className='marks-table';const head=table.createTHead().insertRow();
 for(const name of ['Doel',...state.players.map(p=>p.name)]){const th=document.createElement('th');th.textContent=name;head.append(th);}
 const body=table.createTBody();
 for(const target of state.numbers){const row=body.insertRow();const name=document.createElement('th');name.textContent=target===25?'Bull':target;row.append(name);
  const extra=pendingMarks(target);row.classList.toggle('pending-row',extra>0);
  state.players.forEach((p,i)=>{
   const cell=row.insertCell(),saved=p.marks[target]||0,live=i===state.active&&extra>0,marks=preview.players[i].marks[target]||0;
   cell.textContent=['\u2014','/','\u00d7','\u2297'][marks];
   cell.setAttribute('aria-label',`${p.name}: ${marks} van 3 treffers op ${target===25?'bull':target}${live?' (nog bevestigen)':''}`);
   cell.className=(marks===3?'open-score':marks>0?'hit-mark':'')+(i===state.active?' current':'')+(live?' pending-mark':'');
  });
 }
 replaceViewChildren($('cricket-board'),table);
 $('board-keys').querySelectorAll('button:not([data-action])').forEach(b=>b.disabled=(!correctingDarts()&&(preview.finished||pending.length===3))||state.phase!=='playing');
 if(state.game==='tactics'&&$('tactics-remove')){
  $('tactics-remove').disabled=state.phase!=='playing'||pending.length===0;
  $('tactics-confirm').disabled=state.phase!=='playing'||pending.length===0;
 }
 $('cricket-note').textContent=state.scoring==='no-score'?'Sluit elk doel met drie treffers. / = 1 · × = 2 · ⊗ = gesloten.':state.scoring==='cut-throat'?'Extra treffers geven punten aan tegenstanders die dit doel nog open hebben. Sluit alles met de laagste score.':'Extra treffers scoren zolang een tegenstander het doel nog open heeft. Sluit alles met de hoogste score.';
}
function teamMemberIndex(matchState,player){
 if(!player?.members?.length)return -1;
 return matchState.history.filter(turn=>turn.name===player.name).length%player.members.length;
}
function render(){try{return renderGameContent();}finally{paintGameFeedback(state,dartList);applyGameAppearance(state);paintMoment();}}
function renderGameContent(){
 paintBot(state,dartList,!!editTurn);
 renderVisualGame(state,dartList,{refresh:renderInput,hit:number=>{setMode('dart');addDart(number,multiplier);},multiplier,setMultiplier:value=>{multiplier=value;renderInput();},editing:correctingDarts(),selectedDart,select:selectCorrectionDart,reset:resetGotchaOpponent,memberIndex:index=>teamMemberIndex(state,state.players[index])});
 document.body.dataset.game=state?.game||'';
 if((state?.game==='fourinarow'||sonnyGameIds.includes(state?.game))&&document.body.classList.contains('remote-control'))document.dispatchEvent(new Event('four-in-row-menu-compact'));
 $('edit-match').hidden=!state||state.phase==='won';
 $('team-manager').hidden=!state||state.phase==='won'||!state.teamMode;
 if(!state){showSetup();return;}
 if(state.game==='fourinarow'){
  renderFourGame();if(state.phase!=='playing')showResult();return;
 }
 if(sonnyGameIds.includes(state.game)){renderSonny();if(state.phase!=='playing')showResult();return;}
 $('players').hidden=false;$('fourinarow-root').hidden=true;$('sonny-root').hidden=true;
 if(state.game==='tenlives'){
  mode='dart';
  $('setup').hidden=true;$('game').hidden=false;document.body.classList.remove('cricket-game');document.body.classList.add('training-game');
  $('undo').disabled=!undo.length;$('redo').disabled=!future.length;
  renderLivesGame();if(state.phase!=='playing')showResult();return;
 }
 $('setup').hidden=true;$('game').hidden=false;document.body.classList.toggle('cricket-game',cricket());document.body.classList.toggle('training-game',!!state.training121||state.game==='bobs27');setMode(state.players[state.active]?.bot?'dart':modeOverride||preferredMode);buildKeys();
 const current=state.players[state.active],format=state.matchMode==='off'?'VRIJ SPELEN':`EERSTE TOT ${state.target} ${state.matchMode==='sets'?'SETS':'LEGS'}`;
 const currentMemberIndex=teamMemberIndex(state,current);
 const currentMember=currentMemberIndex>=0?current.members[currentMemberIndex]:null;
 $('match-label').textContent=cricket()?`${state.game.toUpperCase()} / ${state.players.length===1&&state.scoring!=='no-score'?'SOLO PUNTENTRAINING':scoringNames[state.scoring]} / ${format}`:`${state.start} / ${namesOfRules[state.inMode]}-IN / ${namesOfRules[state.out]}-OUT / ${format}`;
 $('match-label').textContent+=` / RONDE ${state.round}${state.tiebreak?' (VERLENGING)':''}`;
 if(state.game==='gotcha')$('match-label').textContent=`TRAINING / GOTCHA / PRECIES ${state.start} / ${namesOfRules[state.out]}-OUT`;
 if(state.game==='bobs27')$('match-label').textContent="TRAINING / BOB'S 27 / D1 T/M D20 + BULL";
 if(state.training121)$('match-label').textContent='TRAINING / 121 / NEGEN DARTS / DUBBEL-UIT';
 $('turn-label').hidden=state.phase==='playing'&&state.game!=='bobs27';
 $('turn-label').textContent=state.phase==='playing'?(state.game==='bobs27'?`${current.name}: richt op ${state.bobsTarget===25?'Bull':'D'+state.bobsTarget}`:currentMember?`${currentMember} is aan de beurt voor ${current.name}`:`${current.name} is aan de beurt`):(state.training121||state.game==='bobs27')?'Training afgerond':'Leg afgelopen';
 const legSummary=matchSummary(state);
 replaceViewChildren($('players'),...state.players.map((p,i)=>{
  const card=document.createElement('article');card.className='player'+(state.active===i?' active':'')+(p.bobsEliminated?' bobs-eliminated':'');
  card.innerHTML='<div class="player-top"><strong></strong><span class="badge"></span><div class="match-score"></div></div><div class="remaining"></div><div class="stats player-statistics"></div>';
  card.querySelector('strong').textContent=p.name;card.querySelector('.badge').textContent=p.bobsEliminated?'AFGEVALLEN':state.active===i?'● AAN DE BEURT':'';
  if(p.members?.length){
   card.classList.add('team');
   const members=document.createElement('div');members.className='team-members';
   const activeMember=teamMemberIndex(state,p);
   members.replaceChildren(...p.members.map((name,memberIndex)=>{const member=document.createElement('span');member.textContent=name;if(state.active===i&&memberIndex===activeMember)member.className='current';return member;}));
   card.querySelector('.player-top').after(members);
  }
  const matchScores=state.game==='bobs27'?[]:state.training121?[[p.trainingLevel||state.start,'NIVEAU'],[p.trainingBest||state.trainingBest,'BESTE']]:state.matchMode==='sets'?[[p.sets,'SETS'],[p.setLegs,'LEGS (SET)']]:[[p.legs,'LEGS']];
  card.querySelector('.match-score').dataset.scoreKind=state.training121?'training':'legs';
  card.querySelector('.match-score').replaceChildren(...matchScores.map(([value,label])=>{
   const item=document.createElement('span'),number=document.createElement('b'),caption=document.createElement('small');
   number.textContent=value;caption.textContent=label;item.append(number,caption);item.setAttribute('aria-label',`${value} ${label.toLowerCase()}`);return item;
  }));
  card.querySelector('.remaining').textContent=cricket()?p.cricketPoints:p.remaining;
  const stats=playerStats(state,i),average=v=>v===null?'-':v.toFixed(1);
  const items=state.game==='bobs27'?[]:[
   [stats.legDarts,state.training121?'DARTS POGING':'DARTS LEG'],[stats.gameDarts,'DARTS SPEL'],
   [average(stats.legAverage),cricket()?'LEG MPR':state.training121?'POGING GEM.':'LEG GEM.'],
   [average(stats.gameAverage),cricket()?'SPEL MPR':'SPEL GEM.'],
   [!cricket()&&!p.opened?'NOG IN':p.best,cricket()?'BESTE MARKS':'BESTE BEURT']
  ];
  card.querySelector('.stats').replaceChildren(...items.map(([value,label])=>{const cell=document.createElement('span'),b=document.createElement('b'),small=document.createElement('small');b.textContent=value;small.textContent=label;cell.append(b,small);return cell;}));
  if(state.game!=='bobs27'){
   const legs=document.createElement('div');legs.className='player-leg-results';
   legs.append(renderLegTable(legSummary.rows[i].perLeg,legSummary.marks));card.append(legs);
  }
  if(state.game==='gotcha'&&i!==state.active){
   const reset=button(`${p.name} op 0`,()=>resetGotchaOpponent(i));reset.className='gotcha-player-reset';reset.dataset.playerIndex=String(i);card.querySelector('.remaining').after(reset);
  }
  return card;
 }));
 $('cricket-panel').hidden=!cricket();$('finish-panel').hidden=cricket();
 if(cricket())renderBoard();else renderCheckout();
 $('leg-label').textContent=state.game==='bobs27'?`Ronde ${Math.min(state.round,21)} van 21`:state.training121?`Poging ${state.players[state.active].trainingAttempt||1}`:`${state.matchMode==='sets'?`Set ${state.set} · `:''}Leg ${state.leg} · Ronde ${state.round}${state.tiebreak?' · Verlenging':''}`;
 replaceViewChildren($('history'),...state.history.slice(-12).reverse().map(h=>{const li=document.createElement('li'),label=document.createElement('span'),sub=document.createElement('small'),score=document.createElement('b');label.textContent=h.name;sub.textContent=state.game==='bobs27'?`${h.target===25?'Bull':'D'+h.target} · ${h.hits} raak · score ${h.remaining}`:`${state.training121?'Poging':'Leg'} ${state.training121?(h.trainingAttempt||h.leg):h.leg} · ${h.labels||`${h.remaining} over`}`;label.append(sub);score.textContent=h.bust?'BUST':state.game==='bobs27'?(h.score>0?'+':'')+h.score:cricket()?`${h.marks} M`:h.score;li.append(label,score);return li;}));
 if(!state.history.length){const li=document.createElement('li');li.className='empty';li.textContent='Het bord is klaar. Voer je eerste beurt in.';$('history').append(li);}
 $('undo').disabled=!undo.length;$('redo').disabled=!future.length;$('history-latest').disabled=!future.length;const latest=future.reduce((n,item)=>Math.max(n,item.state.history.length),state.history.length);$('history-position').textContent=future.length?`Terug in de partij: ${state.history.length} van ${latest} beurten. Latere beurten blijven bewaard en worden bij een correctie opnieuw berekend.`:`${state.history.length} beurten gespeeld`;$('submit').disabled=state.phase!=='playing';$('confirm-total').disabled=state.phase!=='playing';$('keypad-bust').disabled=state.phase!=='playing';$('bust').disabled=state.phase!=='playing';$('bust').textContent=cricket()||state.game==='bobs27'?'Drie missers':'Bust / geen score';
 renderPendingTurns();renderInput();if(state.phase!=='playing')showResult();
}
function sameTurn(a,b){
 const training=t=>typeof t?.trainingHit==='boolean'?[t.trainingHit]:t?.trainingResults|| (t?.trainingMisses?Array(t.trainingMisses).fill(false):null);
 if(training(a)||training(b))return JSON.stringify(training(a))===JSON.stringify(training(b));
 const normal=t=>t?.hits?{hits:t.hits.map(({number,mult,cell})=>({number,mult,cell}))}:{score:t?.score,darts:t?.darts??3,forceBust:!!t?.forceBust};
 return JSON.stringify(normal(a))===JSON.stringify(normal(b));
}
function laterTurns(){
 const states=[state,...undo,...future.map(item=>item.state)];
 const latest=states.reduce((a,b)=>b.history.length>a.history.length?b:a,state);
 return latest.history.slice(state.history.length+1).map((record,offset)=>{
  const index=state.history.length+1+offset;
  const before=states.find(s=>s.history.length===index&&s.leg===record.leg&&s.phase==='playing');
  const matches=latest.players.map((p,i)=>p.name===record.name?i:-1).filter(i=>i>=0);
  return {input:recoverTurn(record),player:before?.active??(matches.length===1?matches[0]:-1),leg:record.leg,name:record.name,description:record.labels||String(record.score)};
 });
}
async function commit(turn){if(!onlineTurnAllowed(state)){message('De tegenstander is aan de beurt.');return;}try{
 if(future.length&&editTurn&&sameTurn(turn,editTurn)){await goForward();return;}
 if(state.game==='vaultcracker'&&(historyNavigation||editTurn))turn={...turn,clockAt:editTurn?.clockAt??state.vaultTurnStartedAt};
 let updated=applyTurn(state,turn);
 if(state.game==='vaultcracker'&&(historyNavigation||editTurn))updated=rebaseVaultClock(updated);
 if(botTicket&&updated.training121&&updated.phase==='leg')updated=nextLeg(updated);
 const latest=future[0]?.state;
 const browsing=state.game==='x01'&&future.length>0;
 const queued=state.game==='x01'?[...(future.length?laterTurns():[]),...pendingTurns.slice(editingPending?1:0)]:[];
 undo.push(state);future=[];historyNavigation=false;editingPending=false;
 const replay=replayTurns(updated,queued);
 undo.push(...replay.undo);state=replay.state;pendingTurns=replay.pending;pendingReason=replay.reason;
 if(state.phase==='won'&&!state.completedAt)state.completedAt=Date.now();
 if(!pendingTurns.length&&latest?.leg===state.leg+1&&state.phase==='leg')state=nextLeg(state);
 let restored=null;
 if(browsing&&replay.undo.length){
  const end=state;
  const steps=[...replay.undo.slice(1),end];
  future=steps.map(s=>{
   const input=recoverTurn(end.history[s.history.length]);
   return {state:s,editTurn:input,modeOverride:input?(input.hits?'dart':'total'):null,preferredMode};
  }).reverse();
  undo.splice(undo.length-replay.undo.length,replay.undo.length);
  state=replay.undo[0];
  restored=recoverTurn(end.history[state.history.length]);
  modeOverride=restored?(restored.hits?'dart':'total'):null;
  historyNavigation=true;
 }
 if(!await persist(!!restored,restored))return;
 resetInput();restoreTurnInput();render();
 if(browsing&&future.length)message('Correctie opgeslagen. Ga zelf verder met Volgende beurt of Naar laatste stand.');
}catch(e){message(e.message);}}
function renderPendingTurns(){
 $('pending-turns').hidden=!pendingTurns.length;
 $('pending-reason').textContent=pendingReason;
 $('pending-list').replaceChildren(...pendingTurns.map(item=>{const li=document.createElement('li');li.textContent=`Leg ${item.leg} / ${item.name}: ${item.description}`;return li;}));
 const first=pendingTurns[0];
 $('pending-load').disabled=!first?.input||state.phase!=='playing'||state.active!==first.player||state.leg!==first.leg||!!future.length;
}
$('pending-load').onclick=async()=>{
 const first=pendingTurns[0];if(!first?.input||state.phase!=='playing'||state.active!==first.player||state.leg!==first.leg||future.length)return;
 editingPending=true;modeOverride=first.input.hits?'dart':'total';
 if(!await persist(true,first.input))return;
 resetInput();restoreTurnInput();render();
 message('Bewaarde beurt geladen. Corrigeer deze en bevestig; daarna worden de overige beurten opnieuw verwerkt.');
};
function totalTurn(score,extra={}){
 return {score,...extra};
}
async function resetGotchaOpponent(index){
 if(busy||!ready||state?.game!=='gotcha'||state.phase!=='playing'||state.players[state.active].bot||index===state.active||!state.players[index]?.remaining)return;
 const name=state.players[index].name;
 undo.push(state);
 state=structuredClone(state);
 state.players[index].remaining=0;
 future=[];historyNavigation=false;
 if(!await persist(true,editTurn))return;
 render();
 if(dartList.length||entry)await publishDraft();
 message(`${name} staat op nul. Je kunt nu je score invoeren. Herstellen kan met Vorige beurt herstellen.`);
}
function canFinishTotal(score,n){return state.game==='gotcha'?!!checkout(score,state.out,n):validX01Total(state,score,n,true);}
function totalSubmit(){
 if(!entry){message('Voer een score in, ook bij een beurt van 0.');return;}
 const score=Number(entry);if(!possibleTotal(score)){message('Deze score is niet mogelijk met drie pijlen.');return;}
 const left=state.game==='gotcha'?state.start-state.players[state.active].remaining:state.players[state.active].remaining;
 if(score===left&&canFinishTotal(score,3)){
  document.querySelectorAll('[data-darts]').forEach(b=>b.disabled=!canFinishTotal(score,Number(b.dataset.darts)));
  $('finish-dialog').querySelector('p').textContent=`Met hoeveel pijlen uitgegooid? ${state.out==='double'?'Bevestig alleen als de laatste pijl een dubbel was.':state.out==='master'?'Bevestig alleen als de laatste pijl een dubbel of triple was.':''}`;
  $('finish-dialog').showModal();return;
 }
 commit(totalTurn(score));
}
function addDigit(d){if(!onlineTurnAllowed(state))return;if(entry.length>=3)return;entry=(entry==='0'?'':entry)+d;message();renderInput();publishDraft();}
function addDart(n,m){if(!onlineTurnAllowed(state))return;const dart=makeDart(n,m);if(n===25&&m===1&&state?.game==='x01'&&state.bull==='50/50')dart.label='Buitenbull 50';if(replaceCorrectionDart(dart))return;if(dartList.length===3){message('Drie pijlen ingevuld. Bevestig je beurt.');return;}dartList.push(dart);multiplier=1;message();renderInput();
 const preview=state.game==='bobs27'?previewBobs27(state,dartList):state.game==='gotcha'?previewGotcha(state,dartList):cricket()?previewCricket(state,dartList):previewTurn(state,dartList);
 if(mode==='dart'&&(dartList.length===3||preview.bust||preview.finished)){void commit({hits:[...dartList]});}else publishDraft();
}
for(const n of ['1','2','3','4','5','6','7','8','9','bust','0']){
 const key=button(n==='bust'?'BUST':n,()=>{if(n==='bust')$('bust').click();else addDigit(n);});
 if(n==='bust'){key.id='keypad-bust';key.setAttribute('aria-label','Bust / geen score');}
 $('keypad').append(key);
}
const confirmTotal=button('Bevestigen',totalSubmit);confirmTotal.id='confirm-total';confirmTotal.className='primary';confirmTotal.setAttribute('aria-label','Beurt bevestigen');$('keypad').append(confirmTotal);
for(const [n,label] of [[1,'Single'],[2,'Double'],[3,'Triple']]){const b=button(label,()=>{multiplier=n;renderInput();});b.dataset.multiplier=n;$('multipliers').append(b);}
$('remove-dart').onclick=()=>{dartList.pop();selectedDart=null;message();renderInput();publishDraft();};$('backspace').onclick=()=>{entry=entry.slice(0,-1);message();renderInput();publishDraft();};
for(const m of ['total','dart'])$('mode-'+m).onclick=async()=>{
 if(m===mode||!totalAllowed())return;
 preferredMode=m;modeOverride=m;
 if(!await persist(true))return;
 resetInput();render();
};
$('submit').onclick=()=>mode==='total'&&!cricket()?totalSubmit():commit({hits:dartList});
$('bust').onclick=()=>commit(cricket()||state?.game==='bobs27'?{hits:[makeDart(0),makeDart(0),makeDart(0)]}:totalTurn(0,{forceBust:true}));
function restoreTurnInput(){
 if(!editTurn)return;
 entry=editTurn.hits?'':String(editTurn.score??0);
 dartList=['fourinarow','seabattle'].includes(state?.game)?structuredClone(editTurn.hits||[]):(editTurn.hits||[]).map(d=>makeDart(d.number,d.mult));
 livesCorrection=editTurn.trainingResults?[...editTurn.trainingResults]:typeof editTurn.trainingHit==='boolean'?[editTurn.trainingHit]:Array(editTurn.trainingMisses||0).fill(false);
}
function recoverTurn(history){
 if(history?.input)return structuredClone(history.input);
 if(history?.labels){
  const labels=history.labels.match(/Buitenbull 50|Bull|Mis|[DT]?\d+/g)||[];
  const hits=labels.map(label=>label==='Mis'?makeDart(0):label==='Bull'?makeDart(25,2):label==='Buitenbull 50'?makeDart(25):makeDart(Number(label.replace(/^[DT]/,'')),label[0]==='D'?2:label[0]==='T'?3:1));
  if(hits.length)return {hits,...(Number.isSafeInteger(history?.input?.clockAt)?{clockAt:history.input.clockAt}:{})};
 }
 return history&&!history.bust?{score:history.score}:null;
}
$('undo').onclick=async()=>{
 if(!undo.length)return;
 const last=state.history.at(-1),previous=undo.pop();
 future.push({state,editTurn,modeOverride,preferredMode});historyNavigation=true;editingPending=false;
 const recovered=previous.history.length===state.history.length-1?recoverTurn(last):null;
 state=previous;
 if(recovered)modeOverride=recovered.hits?'dart':'total';
 if(!await persist(!!recovered,recovered))return;
 resetInput();restoreTurnInput();render();
 if(recovered)message('Vorige invoer hersteld. Pas de score of pijlen aan en bevestig de beurt.');
};
async function goForward(all=false){
 if(!future.length)return;
 editingPending=false;
 do{
  undo.push(state);
  const item=future.pop();state=item.state;editTurn=item.editTurn||null;modeOverride=item.modeOverride||null;
 }while(all&&future.length);
 historyNavigation=true;
 if(!await persist(true,editTurn))return;
 resetInput();restoreTurnInput();render();
}
$('redo').onclick=()=>goForward();
$('history-latest').onclick=()=>goForward(true);
for(const b of document.querySelectorAll('[data-darts]'))b.onclick=()=>{$('finish-dialog').close();commit(totalTurn(Number(entry),{darts:Number(b.dataset.darts)}));};
$('finish-cancel').onclick=()=>$('finish-dialog').close();
function showResult(){
 if(document.querySelector('.online-dialog[open]')||$('appearance-dialog')?.open||$('header-menu')?.open||$('new-match-dialog')?.open||$('rematch-dialog')?.open||$('camera-calibration-dialog')?.open||$('matches-dialog')?.open||$('matches-report-dialog')?.open)return;
 showWinner(state);
 $('continue').classList.remove('result-local-continue');
 $('result-dialog').querySelector('#lives-summary')?.remove();
 $('result-dialog').querySelector('#game-report')?.remove();
 if(sonnyGameIds.includes(state.game)){
  $('result-title').textContent=state.game==='vaultcracker'&&state.vaultTeamWon?'Samen de kluis gekraakt!':state.game==='vaultcracker'&&['vault-timeout','vault-no-winner'].includes(state.reason)?'TIJD VERSTREKEN':state.winner===null?'Gelijkspel':`${state.players[state.winner].name} wint ${sonnyGameNames[state.game]}!`;
  $('result-text').textContent=state.game==='lastorders'?state.players.map(p=>`${p.name}: ${p.ordersCaps} doppen, ${p.ordersVolume} ml`).join(' · '):state.game==='vaultcracker'?(state.vaultTeamWon?'Alle vijf codes zijn gekraakt.':state.vaultMode==='collab'?`${state.vaultProgress} van 5 codes gekraakt.`:state.players.map(p=>`${p.name}: ${p.vaultProgress}/5 codes`).join(' · ')):state.game==='scram'?state.players.map(player=>`${player.name}: ${player.scramScore} punten`).join(' · '):state.game==='bull41'?state.players.map(player=>`${player.name}: ${player.bull41Score} punten`).join(' · '):['killer','seabattle'].includes(state.game)?'Alle andere spelers zijn uitgeschakeld.':state.game==='golf'?'De speler met de minste slagen wint.':state.game==='shanghai'?(state.shanghaiFinish?'Shanghai: single, dubbel en triple in dezelfde beurt!':'Hoogste totaalscore wint.'):state.players.map(player=>`${player.name}: ${player.twentyOneAdjusted} pijlen, ${player.twentyOneTriples} triples`).join(' · ');
  renderGameReport(state,$('result-dialog'));$('continue').textContent='Nieuwe partij';$('continue').classList.add('result-local-continue');$('finish-match').hidden=true;if(!$('result-dialog').open)$('result-dialog').showModal();return;
 }
 if(state.game==='fourinarow'){
  $('result-title').textContent=state.winner===null?'Gelijkspel':`${state.players[state.winner].name} wint!`;
  $('result-text').textContent=state.winner===null?'Alle vakken zijn verdeeld zonder vier op een rij.':`${state.players[state.winner].name} heeft vier vakken horizontaal, verticaal of diagonaal verbonden.`;
  renderGameReport(state,$('result-dialog'));$('continue').textContent='Nieuwe partij';$('continue').classList.add('result-local-continue');$('finish-match').hidden=true;
  if(!$('result-dialog').open)$('result-dialog').showModal();return;
 }
 if(state.game==='tenlives'){
  $('result-title').textContent=state.winner===null?'Training afgelopen':state.players[state.winner].name+' wint!';
  $('result-text').textContent=(state.winner===null?'Alle spelers zijn hun levens kwijt. ':'Bull geraakt! ')+state.players.map(p=>`${p.name}: ${p.lives} levens, ${p.darts} pijlen`).join(' ? ');
  renderLivesSummary(state,$('result-dialog'));
  $('continue').textContent='Nieuwe training';$('continue').classList.add('result-local-continue');$('finish-match').hidden=true;
  if(!$('result-dialog').open)$('result-dialog').showModal();return;
 }
 if(state.game==='bobs27'){
  const complete=['bobs-complete','bobs-tie'].includes(state.reason),scores=state.players.map(p=>`${p.name}: ${p.remaining} (${p.bobsHits||0} raak)`).join(' · ');
  $('result-title').textContent=state.reason==='bobs-tie'?'Gelijkspel!':state.winner!==null?`${state.players[state.winner].name} wint!`:complete?"Bob's 27 voltooid!":'Training afgelopen';
  $('result-text').textContent=scores;renderGameReport(state,$('result-dialog'));
  $('continue').textContent='Nieuwe training';$('continue').classList.add('result-local-continue');$('finish-match').hidden=true;
  if(!$('result-dialog').open)$('result-dialog').showModal();return;
 }
 if(state.training121){
  $('result-title').textContent=state.trainingSuccess?'Uitgegooid!':'Negen darts voorbij';
  const change=state.trainingChange>0?'+'+state.trainingChange:String(state.trainingChange);
  $('result-text').textContent=state.trainingSuccess?`Uit in ${state.trainingDarts} darts: 1 + ${9-state.trainingDarts} over = ${change}. Volgende startscore: ${state.trainingNext}.`:`Niet uitgegooid. ${state.trainingChange===0?'Je blijft op het minimum van 121.':'Startscore -1: de volgende poging begint op '+state.trainingNext+'.'}`;renderGameReport(state,$('result-dialog'));
  $('continue').textContent=state.players.length>1?'Volgende speler: '+state.players[(state.active+1)%state.players.length].name:'Volgende poging';$('finish-match').hidden=true;
  if(!$('result-dialog').open)$('result-dialog').showModal();return;
 }
 $('result-title').textContent=state.winner===null?'Partij afgerond':`${state.players[state.winner].name} wint ${state.phase==='won'?'de partij':state.setComplete?'de set':'de leg'}!`;
 if(state.phase==='won'&&state.winner!==null)$('result-title').textContent=state.players[state.winner].name;
 $('result-text').textContent=(state.reason==='round-limit'?'Rondelimiet bereikt. ':'')+state.players.map(p=>`${p.name}: ${state.matchMode==='sets'?`${p.sets} sets, `:''}${p.legs} legs${cricket()&&state.scoring!=='no-score'?`, ${p.cricketPoints} punten`:''}`).join(' · ');
 if(state.phase==='won')renderGameReport(state,$('result-dialog'));
 $('continue').textContent=state.phase==='won'?'Nieuwe partij →':'Volgende leg →';$('continue').classList.toggle('result-local-continue',state.phase==='won');$('finish-match').hidden=state.matchMode!=='off'||state.phase==='won';
 if(!$('result-dialog').open)$('result-dialog').showModal();
}
$('continue').onclick=async()=>{if(state.phase==='won'){$('result-dialog').close();showSetup();return;}const button=$('continue');button.disabled=true;try{const online=await advanceOnlineLeg(state);if(online){await synchronize();$('result-dialog').close();resetInput();render();return;}state=nextLeg(state);if(!await persist())return;$('result-dialog').close();resetInput();render();}catch(error){$('result-text').textContent=error.message;}finally{button.disabled=false;}};
$('result-undo').onclick=()=>{$('result-dialog').close();$('undo').click();};
$('result-later').onclick=()=>{resultDismissedOffline=!ready;$('result-dialog').close();if(resultDismissedOffline)message('Het legvenster opent opnieuw zodra de verbinding met de NUC terug is.');};
$('finish-match').onclick=async()=>{const button=$('finish-match');button.disabled=true;try{const online=await advanceOnlineLeg(state,true);if(online){await synchronize();render();return;}state={...state,phase:'won',winner:null};if(!await persist())return;$('result-dialog').close();showSetup();}catch(error){$('result-text').textContent=error.message;}finally{button.disabled=false;}};
const replayPrompt=rematchPrompt({current:()=>state,back:()=>{if(state&&state.phase!=='playing')showResult();},start:async(previous,starter)=>{
 if(busy)throw Error('Wacht tot de partij is opgeslagen en probeer opnieuw.');
 if(!canControl()&&!await takeControl())throw Error('Bediening overnemen is niet gelukt. Herstel de verbinding en probeer opnieuw.');
 const response=await fetch('/api/state',{cache:'no-store',signal:AbortSignal.timeout(6000)});
 if(!response.ok)throw Error('De partij is niet bereikbaar. Herstel de verbinding en probeer opnieuw.');
 const latest=await response.json();updateControl(latest.control);receive(latest);connection(true,connectedLabel);
 if(state?.startedAt!==previous.startedAt||state.phase==='playing'||JSON.stringify(state.players.map(p=>p.name))!==JSON.stringify(previous.players.map(p=>p.name)))throw Error('De partij is intussen gewijzigd. Ga terug en controleer de actuele stand.');
 const online=await replayOnlineMatch(starter,previous.startedAt);
 if(online){await synchronize();render();return;}
 const next=newRematch(state,starter);
 state=next;undo=[];future=[];pendingTurns=[];pendingReason='';editingPending=false;historyNavigation=false;editTurn=null;
 editingCurrentMatch=false;setupCopy(false);mode=totalAllowed()?preferredMode:'dart';
 if(!await persist())throw Error('De nieuwe partij is niet bevestigd. Controleer de verbinding en probeer opnieuw.');
 if(next.game==='fourinarow')try{localStorage.setItem('180hitters.lastFourBoard',JSON.stringify(next.fourBoard));}catch{}
 resetInput();render();document.querySelector('main').scrollTop=0;window.scrollTo(0,0);
}});
$('result-rematch').onclick=()=>{if(!state||state.phase==='playing')return;$('result-dialog').close();replayPrompt.open();};
const teamMode=()=>$('participant-mode').value==='teams'&&!['training','fourinarow',...sonnyGameIds].includes($('game-type').value);
function participantNameInputs(){return teamMode()?[...$('names').querySelectorAll('input[data-team-name]')]:[...$('names').children].filter(element=>element.tagName==='LABEL').map(label=>label.querySelector('input'));}
function starterOptions(){const previous=$('starter').value;$('starter').replaceChildren(...participantNameInputs().map((input,i)=>{const o=document.createElement('option');o.value=i;o.textContent=input.value.trim()||(teamMode()?`Team ${i+1}`:`Speler ${i+1}`);return o;}));$('starter').value=Number(previous)<Number($('count').value)?previous:'0';if(!$('starter').value)$('starter').value='0';}
function renumberMembers(container){
 [...container.children].forEach((row,index)=>{row.querySelector('label').firstChild.textContent=`Naam ${index+1}`;row.querySelector('.team-member-remove').disabled=container.children.length===1;});
 const add=container.closest('.team-editor')?.querySelector('.team-member-add');if(add)add.disabled=container.children.length>=5;
}
function addTeamMember(container,value=''){
 if(container.children.length>=5)return;
 const row=document.createElement('div');row.className='team-member-row';
 const label=document.createElement('label');label.dataset.playerName='';label.append(document.createTextNode(`Naam ${container.children.length+1}`));
 const input=document.createElement('input');input.dataset.memberName='';input.value=value;input.maxLength=24;input.required=true;input.autocomplete='off';label.append(input);
 const remove=document.createElement('button');remove.type='button';remove.className='team-member-remove';remove.textContent='×';remove.setAttribute('aria-label','Naam uit team verwijderen');remove.onclick=()=>{if(container.children.length>1){row.remove();renumberMembers(container);}};
 row.append(label,remove);container.append(row);renumberMembers(container);document.dispatchEvent(new Event('team-members-changed'));
}
function names(){
 const count=Number($('count').value);
 const oldTeams=[...$('names').querySelectorAll('.team-editor')].map(team=>({name:team.querySelector('input[data-team-name]')?.value||'',members:[...team.querySelectorAll('input[data-member-name]')].map(input=>input.value)}));
 const oldInputs=[...$('names').children].filter(element=>element.tagName==='LABEL').map(label=>label.querySelector('input'));
 const oldIndividuals=oldInputs.map(input=>input?.value||''),oldBots=oldInputs.map(input=>input?.dataset.botLevel||'0');
 $('names').classList.toggle('team-mode',teamMode());$('names').replaceChildren();
 if(teamMode()){
  for(let i=0;i<count;i++){
   const saved=oldTeams[i]||{},team=document.createElement('fieldset');team.className='team-editor';
   const legend=document.createElement('legend');legend.textContent=`Team ${i+1}`;
   const nameLabel=document.createElement('label');nameLabel.dataset.teamName='';nameLabel.append(document.createTextNode('Teamnaam'));
   const teamName=document.createElement('input');teamName.dataset.teamName='';teamName.value=saved.name||`Team ${i+1}`;teamName.maxLength=24;teamName.required=true;teamName.autocomplete='off';teamName.oninput=starterOptions;nameLabel.append(teamName);
   const members=document.createElement('div');members.className='team-members-editor';
   const add=document.createElement('button');add.type='button';add.className='team-member-add';add.textContent='Naam toevoegen';add.onclick=()=>addTeamMember(members);
   team.append(legend,nameLabel,members,add);$('names').append(team);
   for(const value of (saved.members?.length?saved.members:['','']).slice(0,5))addTeamMember(members,value);
  }
 }else{
  for(let i=0;i<count;i++){const label=document.createElement('label');label.dataset.playerName='';label.append(document.createTextNode(`Speler ${i+1}`));const input=document.createElement('input');input.value=oldIndividuals[i]||`Speler ${i+1}`;input.maxLength=24;input.required=true;input.autocomplete='off';input.oninput=starterOptions;label.append(input);$('names').append(label);}
 }
 if(!teamMode())participantNameInputs().forEach((input,index)=>input.dataset.botLevel=oldBots[index]||'0');
 starterOptions();
}
function settings(){
 const training=$('game-type').value==='training',gotcha=training&&$('training-type').value==='gotcha',bobs=training&&$('training-type').value==='bobs27',x=$('game-type').value==='x01',four=$('game-type').value==='fourinarow',fourBot=four&&$('four-bot').value==='bot',sonny=sonnyGameIds.includes($('game-type').value),custom=four||sonny;
 if((training||custom)&&$('participant-mode').value==='teams'){$('participant-mode').value='individual';names();}
 $('participant-mode-label').hidden=training||custom;
 $('orders-mode-label').hidden=$('game-type').value!=='lastorders';
 for(const name of ['mode','level','minutes'])$('vault-'+name+'-label').hidden=$('game-type').value!=='vaultcracker';
 $('golf-holes-label').hidden=$('golf-scoring-label').hidden=$('game-type').value!=='golf';
 $('shanghai-rounds-label').hidden=$('game-type').value!=='shanghai';
 $('count-label').textContent=teamMode()?'Aantal teams':'Aantal spelers';
 document.querySelectorAll('[data-x01]').forEach(el=>el.hidden=!x);
 $('game-type').closest('label').hidden=training;
 $('scoring-label').hidden=x||training||custom;
 $('four-bot-label').hidden=true;$('four-bot').value='players';
 $('lives-mode-label').hidden=!(training&&$('training-type').value==='tenlives');
 $('gotcha-target-label').hidden=!gotcha;$('gotcha-out-label').hidden=!gotcha;
 $('training-label').hidden=!training;$('training-help').hidden=!training;
 $('training-help').textContent=training&&$('training-type').value==='tenlives'?'Hitters Challenge: Doubles of Triples van 20 t/m 10, daarna Bull (50). Raak: resterende pogingen plus 3. Mis je alle pogingen, dan ??n doel terug of op 20 ??n leven kwijt; daarna de volgende speler.':gotcha?'Gotcha: 2 tot 4 spelers beginnen op 0. Tel per pijl op naar de gekozen doelscore. Kies Straight-out, Double-out of Master-out. Gelijk aan een tegenstander? Die gaat naar 0. Te hoog, een ongeldige finish of 1 punt over bij Double/Master-out is bust: je eigen score gaat terug naar het begin van de beurt; eerdere Gotcha-treffers blijven staan.':bobs?"Bob's 27: 1 tot 4 spelers. Iedereen gooit drie pijlen op D1 t/m D20 en daarna Bull. Iedere treffer telt de dubbelwaarde erbij. Geen treffer trekt die waarde af. Bij 0 of lager valt die speler af.":'121: 1 tot 4 spelers, elk met een eigen niveau. Bij meerdere spelers wisselt de beurt na iedere drie darts; iedereen behoudt zijn eigen poging van maximaal negen darts. Dubbel-uit. Gelukt: +1 plus overgebleven darts. Niet gelukt: -1, minimaal 121. Een bust verbruikt de rest van je beurt.';
 $('count').querySelector('option[value="1"], option:first-child').disabled=($('game-type').value==='vaultcracker'&&$('vault-mode').value==='battle')||gotcha||teamMode()||(four&&!fourBot)||(sonny&&!['twentyone','golf','shanghai','vaultcracker'].includes($('game-type').value));
 for(const id of ['match-mode','max-rounds','count','starter'])$(id).closest('label').hidden=(training||custom)&&!['count','starter'].includes(id);
 document.querySelector('.setup-help:not(#training-help)').hidden=training||custom;
 $('set-legs-label').hidden=training||custom||$('match-mode').value!=='sets';
 $('target-label').hidden=training||custom||$('match-mode').value==='off';
 $('target-text').textContent=$('match-mode').value==='sets'?'Sets nodig om te winnen':'Legs nodig om te winnen';
 if((gotcha||teamMode()||$('game-type').value==='vaultcracker'&&$('vault-mode').value==='battle')&&Number($('count').value)<2){$('count').value='2';names();}
 if(four&&Number($('count').value)<2){$('count').value='2';names();}
 if(sonny&&!['twentyone','golf','shanghai','vaultcracker'].includes($('game-type').value)&&Number($('count').value)<2){$('count').value='2';names();}

}

$('orders-mode').onchange=settings;$('vault-mode').onchange=settings;$('vault-level').onchange=settings;$('vault-minutes').onchange=settings;
$('training-type').onchange=settings;$('four-bot').onchange=settings;$('game-type').onchange=settings;$('match-mode').onchange=settings;$('participant-mode').onchange=()=>{if(teamMode()&&Number($('count').value)<2)$('count').value='2';names();settings();};$('count').onchange=names;names();settings();
let newMatchRequest=0,newMatchPreparing=false;
async function prepareNewMatch(confirmReplacement){
 if(newMatchPreparing)return;
 newMatchPreparing=true;const request=++newMatchRequest,dialog=$('new-match-dialog'),confirm=$('new-match-confirm');
 let status=$('new-match-status');if(!status){status=document.createElement('p');status.id='new-match-status';status.setAttribute('role','status');confirm.before(status);}
 confirm.disabled=true;status.textContent='Bediening en actuele NUC-stand controleren…';
 if(!ready||!canControl()){if(!dialog.open)dialog.showModal();}
 try{
  if(!canControl()&&!await takeControl())throw Error('Bediening overnemen is niet gelukt. Controleer de verbinding en probeer opnieuw.');
  const deadline=Date.now()+8000;
  while(!ready&&Date.now()<deadline&&request===newMatchRequest){await synchronize();if(!ready)await new Promise(resolve=>setTimeout(resolve,100));}
  if(!ready)throw Error('De NUC is niet bereikbaar. Herstel de verbinding en probeer opnieuw.');
  if(!canControl()&&!await takeControl())throw Error('Bediening overnemen is niet gelukt. Probeer opnieuw.');
  if(request!==newMatchRequest)return;
  const online=await onlineSessionForNewMatch();
  if(request!==newMatchRequest)return;
  let description=$('new-match-description');if(!description){description=dialog.querySelector('p');description.id='new-match-description';}
  description.textContent=online?.active?`Je bent nog verbonden met online dartbaan ${online.code}. We verlaten eerst deze dartbaan. Je huidige partij wordt pas vervangen zodra je de nieuwe partij start.`:'Je huidige partij wordt vervangen zodra je de nieuwe partij start.';
  confirm.textContent=online?.active?'Dartbaan verlaten en nieuwe partij':'Ja, nieuwe partij';
  status.textContent='';
  if(confirmReplacement&&(online?.active||state&&state.phase!=='won')){if(!dialog.open)dialog.showModal();}
  else{
   if(online?.active){status.textContent='Online dartbaan verlaten…';await leaveOnlineForNewMatch();}
   if(request!==newMatchRequest)return;
   dialog.close();showSetup();document.dispatchEvent(new Event('new-match-setup-open'));
  }
 }catch(error){if(request===newMatchRequest){status.textContent=error.message;if(!dialog.open)dialog.showModal();}}
 finally{if(request===newMatchRequest){newMatchPreparing=false;confirm.disabled=false;}}
}
$('settings').onclick=()=>void prepareNewMatch(true);
$('new-match-cancel').onclick=()=>{newMatchRequest++;newMatchPreparing=false;$('new-match-confirm').disabled=false;$('new-match-dialog').close();};
$('new-match-confirm').onclick=()=>void prepareNewMatch(false);$('cancel').onclick=()=>{editingCurrentMatch=false;setupCopy(false);render();};

function selectValue(id,value){
 const select=$(id),text=String(value);
 if(![...select.options].some(option=>option.value===text)){
  const option=document.createElement('option');option.value=text;option.textContent=text;select.append(option);
 }
 select.value=text;
}
function editCurrentMatch(){
 if(!state)return;
 editingCurrentMatch=true;setupCopy(true);
 document.querySelector('main').scrollTop=0;window.scrollTo(0,0);
 $('setup').hidden=false;$('game').hidden=true;$('setup-form').hidden=false;
 $('cancel').hidden=false;$('category-cancel').hidden=true;
 const training=!!state.training121||['gotcha','bobs27','tenlives'].includes(state.game);
 $('game-type').value=training?'training':state.game;
 if(training)$('training-type').value=state.training121?'121':state.game==='tenlives'?'tenlives':state.game;
 $('orders-mode').value=state.ordersMode||'classic';$('vault-mode').value=state.vaultMode||'collab';$('vault-level').value=state.vaultLevel||'easy';$('vault-minutes').value=String(state.vaultMinutes||5);
 selectValue('golf-holes',state.golfHoles||9);$('golf-scoring').value=state.golfScoring||'best';selectValue('shanghai-rounds',state.shanghaiRounds||7);
 selectValue('start',state.start);selectValue('gotcha-target',state.start);
 $('in-mode').value=state.inMode||'single';$('out').value=state.out||'double';$('gotcha-out').value=state.out||'single';
 $('bull-mode').value=state.bull||'25/50';$('scoring').value=state.scoring||'standard';
 $('match-mode').value=state.matchMode||'legs';selectValue('legs',state.target);
 selectValue('set-legs',state.legsPerSet||3);selectValue('max-rounds',state.maxRounds||0);
 $('lives-mode').value=state.livesMode||'double';
 $('four-bot').value='players';
 $('participant-mode').value=state.teamMode?'teams':'individual';
 $('count').value=String(state.players.length);names();
 if(state.teamMode){
  [...$('names').querySelectorAll('.team-editor')].forEach((team,index)=>{
   team.querySelector('input[data-team-name]').value=state.players[index].name;
   const container=team.querySelector('.team-members-editor');container.replaceChildren();
   for(const member of (state.players[index].members||[]).slice(0,5))addTeamMember(container,member);
   if(!container.children.length)addTeamMember(container,'');
  });
 }else participantNameInputs().forEach((input,index)=>input.value=state.players[index].name);
 participantNameInputs().forEach((input,index)=>input.dataset.botLevel=state.players[index].bot?String(state.players[index].botLevel||50):'0');
 if(state.game==='fourinarow')participantNameInputs().forEach((input,index)=>input.dataset.fourSymbol=state.players[index].fourSymbol||fourPlayerSymbols[index]);
 starterOptions();$('starter').value=String(state.starter);
 $('category-match').setAttribute('aria-pressed',String(!training));
 $('category-training').setAttribute('aria-pressed',String(training));
 settings();
}
window.DartsTabletMatchEditor={open:editCurrentMatch};

let teamManagerMembers=[];
function renderTeamManager(){
 const list=$('team-manager-list');list.replaceChildren();
 state.players.forEach((team,teamIndex)=>{
  const section=document.createElement('section');section.className='team-manager-team';
  const heading=document.createElement('h3');heading.textContent=team.name+(state.active===teamIndex?' - aan de beurt':'');section.append(heading);
  const activeIndex=teamMemberIndex(state,team),members=teamManagerMembers[teamIndex];
  members.forEach((name,memberIndex)=>{
   const row=document.createElement('div');row.className='team-manager-row';
   const input=document.createElement('input');input.value=name;input.maxLength=24;input.setAttribute('aria-label',`Naam ${memberIndex+1}`);
   if(state.active===teamIndex&&memberIndex===activeIndex)input.className='current-member-input';
   input.oninput=()=>{members[memberIndex]=input.value;};
   const up=document.createElement('button');up.type='button';up.textContent='Omhoog';up.disabled=memberIndex===0;up.onclick=()=>{[members[memberIndex-1],members[memberIndex]]=[members[memberIndex],members[memberIndex-1]];renderTeamManager();};
   const down=document.createElement('button');down.type='button';down.textContent='Omlaag';down.disabled=memberIndex===members.length-1;down.onclick=()=>{[members[memberIndex+1],members[memberIndex]]=[members[memberIndex],members[memberIndex+1]];renderTeamManager();};
   const remove=document.createElement('button');remove.type='button';remove.textContent='Weg';remove.disabled=members.length<=1;remove.onclick=()=>{members.splice(memberIndex,1);renderTeamManager();};
   row.append(input,up,down,remove);section.append(row);
  });
  const add=document.createElement('button');add.type='button';add.className='wide';add.textContent=members.length>=5?'Maximaal 5 spelers':'Invaller toevoegen';add.disabled=members.length>=5;
  add.onclick=()=>{members.push('Nieuwe speler');renderTeamManager();setTimeout(()=>section.querySelector('.team-manager-row:last-of-type input')?.select(),0);};
  section.append(add);list.append(section);
 });
}
function openTeamManager(){
 if(!state?.teamMode){message('Start eerst een teamwedstrijd.');return;}
 teamManagerMembers=state.players.map(player=>[...(player.members||[])]);
 $('team-manager-status').textContent='';renderTeamManager();$('team-manager-dialog').showModal();
}
$('team-manager').onclick=openTeamManager;
$('team-manager-close').onclick=()=>$('team-manager-dialog').close();
$('team-manager-save').onclick=async()=>{
 const members=teamManagerMembers.map(team=>team.map(name=>name.trim()));
 if(members.some(team=>team.length<1||team.length>5||team.some(name=>!name))){$('team-manager-status').textContent='Ieder team moet 1 tot maximaal 5 ingevulde namen hebben.';return;}
 state={...state,players:state.players.map((player,index)=>({...player,members:members[index]}))};
 $('team-manager-status').textContent='Teams opslaan...';
 if(!await persist())return;
 $('team-manager-dialog').close();resetInput();render();
};
$('edit-match').onclick=()=>{if(state&&state.phase!=='won')editCurrentMatch();};

$('setup-form').onsubmit=async e=>{
 e.preventDefault();
 const teams=teamMode()?[...$('names').querySelectorAll('.team-editor')].map(team=>({name:team.querySelector('input[data-team-name]').value.trim(),members:[...team.querySelectorAll('input[data-member-name]')].map(input=>input.value.trim()).filter(Boolean)})):[];
 const players=teamMode()?teams.map(team=>team.name):participantNameInputs().map(input=>input.value.trim()).filter(Boolean);
 if(players.length!==Number($('count').value)||teams.some(team=>!team.name||team.members.length<1||team.members.length>5)){$('team-validation').hidden=false;$('team-validation').textContent='Geef ieder team een naam en voeg per team 1 tot maximaal 5 spelers toe.';return;}$('team-validation').hidden=true;
 const gotcha=$('game-type').value==='training'&&$('training-type').value==='gotcha',bobs=$('game-type').value==='training'&&$('training-type').value==='bobs27',four=$('game-type').value==='fourinarow';
 let previousFourBoard=state?.game==='fourinarow'?state.fourBoard:null;try{previousFourBoard=previousFourBoard||JSON.parse(localStorage.getItem('180hitters.lastFourBoard'));}catch{}
 const proposed=newMatch(players,Number($(gotcha?'gotcha-target':'start').value),$(gotcha?'gotcha-out':'out').value,Number($('legs').value),{
  botLevels:participantNameInputs().map(input=>Number(input.dataset.botLevel)||0),
  training121:$('game-type').value==='training'&&$('training-type').value==='121',livesMode:$('lives-mode').value,
  fourSymbols:four?participantNameInputs().map((input,index)=>input.dataset.fourSymbol||fourPlayerSymbols[index]):null,previousFourBoard,
  game:$('game-type').value==='training'?($('training-type').value==='tenlives'?'tenlives':gotcha?'gotcha':bobs?'bobs27':'x01'):$('game-type').value,
  ordersMode:$('orders-mode').value,vaultMode:$('vault-mode').value,vaultLevel:$('vault-level').value,vaultMinutes:Number($('vault-minutes').value),golfHoles:Number($('golf-holes').value),golfScoring:$('golf-scoring').value,shanghaiRounds:Number($('shanghai-rounds').value),inMode:$('in-mode').value,scoring:$('scoring').value,matchMode:$('match-mode').value,legsPerSet:Number($('set-legs').value),bull:$('bull-mode').value,maxRounds:Number($('max-rounds').value),starter:Number($('starter').value)
 });
 if(four)try{localStorage.setItem('180hitters.lastFourBoard',JSON.stringify(proposed.fourBoard));}catch{}
 proposed.teamMode=teamMode();if(proposed.teamMode)proposed.players=proposed.players.map((player,index)=>({...player,members:teams[index].members}));
 if(editingCurrentMatch){
  const compatible=!(state.game==='lastorders'&&state.ordersMode!==proposed.ordersMode)&&!(state.game==='vaultcracker'&&(state.vaultMode!==proposed.vaultMode||state.vaultLevel!==proposed.vaultLevel||state.vaultMinutes!==proposed.vaultMinutes))&&state.game===proposed.game&&state.start===proposed.start&&state.players.length===proposed.players.length&&!!state.training121===!!proposed.training121&&(state.livesMode||'double')===(proposed.livesMode||'double')&&state.starter===proposed.starter&&!!state.teamMode===!!proposed.teamMode;
  if(!compatible&&!confirm('Deze structurele wijziging kan niet op de bestaande scorestand worden toegepast. De partij blijft in hetzelfde scherm, maar scores, legs en geschiedenis beginnen opnieuw. Doorgaan?'))return;
  if(compatible){
   const renamed={};state.players.forEach((player,index)=>{renamed[player.name]=players[index];});
   state={...state,fourBot:false,game:proposed.game,inMode:proposed.inMode,out:proposed.out,scoring:proposed.scoring,matchMode:proposed.matchMode,target:proposed.target,legsPerSet:proposed.legsPerSet,bull:proposed.bull,maxRounds:proposed.maxRounds,livesMode:proposed.livesMode,teamMode:proposed.teamMode,fourSymbols:proposed.fourSymbols,players:state.players.map((player,index)=>({...player,name:players[index],bot:proposed.players[index].bot,botLevel:proposed.players[index].botLevel,members:proposed.players[index].members,fourSymbol:proposed.players[index].fourSymbol||player.fourSymbol,opened:proposed.inMode==='single'?true:player.opened})),history:state.history.map(turn=>({...turn,name:renamed[turn.name]||turn.name}))};
  }else{
   state=proposed;undo=[];future=[];pendingTurns=[];pendingReason='';editingPending=false;historyNavigation=false;
  }
 }else{
  state=proposed;undo=[];future=[];pendingTurns=[];pendingReason='';editingPending=false;historyNavigation=false;
 }
 editingCurrentMatch=false;setupCopy(false);mode=totalAllowed()?preferredMode:'dart';if(!await persist())return;resetInput();render();
 document.querySelector('main').scrollTop=0;window.scrollTo(0,0);
};
document.addEventListener('show-shared-setup',()=>{for(const d of document.querySelectorAll('dialog[open]'))d.close();showSetup();});
document.addEventListener('discard-current-match',event=>{if(event.detail)receive(event.detail);for(const d of document.querySelectorAll('dialog[open]'))d.close();showSetup();document.dispatchEvent(new Event('open-play-menu'));});
document.addEventListener('close-shared-setup',()=>render());
document.addEventListener('resume-saved-match',event=>{resultDismissedOffline=false;receive(event.detail);});
document.addEventListener('saved-match-deleted',event=>{if(event.detail)receive(event.detail);});
$('fullscreen').onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen();}catch{message('Gebruik F11 voor volledig scherm.');}};
 document.addEventListener('keydown',e=>{if(!state||state.phase!=='playing'||!$('setup').hidden||document.querySelector('dialog[open]')||mode!=='total')return;if(/^\d$/.test(e.key)){e.preventDefault();addDigit(e.key);}else if(e.key==='Backspace'){e.preventDefault();$('backspace').click();}else if(e.key==='Enter'){e.preventDefault();totalSubmit();}});
render();

connection(false,androidLocal?'Lokale opslag openen...':'Verbinding met NUC maken...');synchronize();setInterval(synchronize,750);
startBots({owner:draftOwner,current:()=>({state,revision,ready,allowed:canControl()&&!busy,correcting:!!(editTurn||future.length||pendingTurns.length)}),
 publish:async hits=>{dartList=structuredClone(hits);entry='';setMode('dart');renderInput();botTicket=draftOwner;try{return await publishDraft();}finally{botTicket=null;}},
 commit:async turn=>{botTicket=draftOwner;try{await commit(turn);}finally{botTicket=null;}},
 error:error=>message(`BOT wacht op herstel: ${error.message}`)
});
for(const type of ['click','keydown','submit'])document.addEventListener(type,event=>{
 if(!state?.players[state.active]?.bot||state.phase!=='playing'||!event.target.closest('#game'))return;
 if(event.target.closest('#undo,#redo,#history-back,#history-latest,#toggle-input,#toggle-history'))return;
 if(event.type==='click'&&!event.target.closest('button'))return;
 event.preventDefault();event.stopImmediatePropagation();
},true);
cameraControls(async event=>{
 if(!ready||busy||syncing||draftWrites||!$('setup').hidden||$('new-match-dialog').open||state?.players[state.active]?.bot)return;
 busy=true;
 try{
  const response=await fetch('/api/state',{signal:AbortSignal.timeout(4000)});
  if(!response.ok)return;
  const base=await response.json(),serverHits=base.draft?.hits||[],sameFourVisit=state?.game==='fourinarow'&&base.match?.state?.game==='fourinarow'&&base.match.state.startedAt===state.startedAt&&base.match.state.active===state.active;
  const inputDraft=sameFourVisit&&dartList.length>serverHits.length?{...(base.draft||{}),hits:structuredClone(dartList)}:base.draft;
  // Darts 2 and 3 keep scoring immediately while bull choices are pending.
  // Only a removal receipt waits until those choices complete the visit.
  if(event.kind==='removed'&&base.match?.state?.game==='fourinarow'&&(inputDraft?.hits?.some(hit=>hit.needsBullCorner)||inputDraft?.hits?.length===3))return;
  if(event.kind==='dart'&&base.match?.state?.game==='seabattle')event={...event,hit:await prepareOnlineDart(base.match.state,event.hit,(inputDraft?.hits||[]).length)};
  const result=applyCameraEvent(base.match,inputDraft,event),expectedHits=structuredClone(result.hits||[]);
  const res=await fetch('/api/autoscoring/apply',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({revision:base.revision,event:event.id,...result}),signal:AbortSignal.timeout(5000)});
  if(res.ok){const data=await res.json();receive(data);const receivedHits=data.draft?.hits||[],stableHits=!result.closed&&expectedHits.length>receivedHits.length?expectedHits:receivedHits;dartList=['fourinarow','seabattle'].includes(state?.game)?structuredClone(stableHits):stableHits.map(d=>makeDart(d.number,d.mult));if(dartList.length)setMode('dart');const liveDraft=dartList.length?{...(data.draft||{}),hits:structuredClone(dartList)}:null;document.dispatchEvent(new CustomEvent('dart-draft-observed',{detail:liveDraft}));if(state?.game==='fourinarow')renderFourGame();else renderInput();}
  else if(![409,423].includes(res.status)){const data=await res.json();throw Error(data.error||'Cameraworp niet opgeslagen. Controleer de beurt.');}
 }catch(e){
  // A lost response is retried through the server receipt, never guessed locally.
  if(e.name!=='TimeoutError'&&e.name!=='TypeError'){
   message(e.message);
   try{const s=await (await fetch('/api/autoscoring')).json();await fetch('/api/autoscoring',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:s.enabled,recording:s.recording,recover:true,reason:e.message})});}catch{}
  }
 }finally{busy=false;}
});
window.addEventListener('hitters-appearance',()=>{if($('setup').hidden)render();else applyGameAppearance(state);});

// Only the clock text changes between darts. The board remains mounted.
let vaultTimeoutBusy=false,vaultLastTimeout=0;
function tickVaultClock(){
 if(state?.game!=='vaultcracker')return;
 const now=vaultNow(state),remaining=vaultRemaining(state,now);
 for(const clock of document.querySelectorAll('[data-vault-clock]')){const text=clockText(remaining);if(clock.textContent!==text)clock.textContent=text;clock.classList.toggle('urgent',remaining<30000);}
 if(state.phase!=='playing'||document.hidden||!ready||!canControl()||document.body.classList.contains('online-session')||historyNavigation||editTurn||editingPending||vaultTimeoutBusy||now-vaultLastTimeout<3000)return;
 const deadline=vaultDeadline(state);if(deadline===null||now<deadline)return;
 vaultTimeoutBusy=true;vaultLastTimeout=now;
 void commit({hits:[...dartList],timeout:true,clockAt:now}).finally(()=>{vaultTimeoutBusy=false;});
}
setInterval(tickVaultClock,500);document.addEventListener('visibilitychange',tickVaultClock);
