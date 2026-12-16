// Independent implementation of the rules shown in the supplied AutoDarts
// screenshots: five exact visit totals, five minutes, Collab / Battle and
// difficulty bands 21-60 / 40-85 / 40-121. No vendor code or assets are used.
export const vaultBands={easy:[21,60],medium:[40,85],hard:[40,121]};
export const vaultLevelNames={easy:'Makkelijk',medium:'Gemiddeld',hard:'Moeilijk'};
export const vaultModes={collab:'Samenwerken',battle:'Battle'};
let serverClockOffset=0;
export function syncVaultClock(serverNow){if(Number.isFinite(serverNow))serverClockOffset=serverNow-Date.now();}
export function vaultNow(state){return Date.now()+(state?.vaultOnline?serverClockOffset:0);}
const value=hit=>hit.number*hit.mult;
const label=hit=>hit.number===0?'Mis':hit.number===25?(hit.mult===2?'BB':'sB'):(hit.mult===2?'D':hit.mult===3?'T':'')+hit.number;
const validHit=raw=>{
 const {number,mult}=raw||{};
 if(!Number.isInteger(number)||!Number.isInteger(mult)||![1,2,3].includes(mult)||(![0,25].includes(number)&&(number<1||number>20))||(number===25&&mult===3)||(number===0&&mult!==1))throw Error('Ongeldige pijl.');
 return {number,mult,label:label(raw)};
};
function randomCodes(level,seed){
 const [low,high]=vaultBands[level],pool=Array.from({length:high-low+1},(_,i)=>low+i);
 let cursor=seed>>>0;
 const random=()=>{cursor=(Math.imul(cursor,1664525)+1013904223)>>>0;return cursor/4294967296;};
 for(let i=pool.length-1;i>0;i--){const j=Math.floor(random()*(i+1));[pool[i],pool[j]]=[pool[j],pool[i]];}
 return pool.slice(0,5);
}
export function initVault(state,options={}){
 state.vaultMode=options.vaultMode==='battle'?'battle':'collab';
 if(state.vaultMode==='battle'&&state.players.length<2)throw Error('Kies minstens twee spelers voor Vault Cracker Battle.');
 state.vaultLevel=Object.prototype.hasOwnProperty.call(vaultBands,options.vaultLevel)?options.vaultLevel:'easy';
 state.vaultMinutes=[3,5,10].includes(Number(options.vaultMinutes))?Number(options.vaultMinutes):5;
 state.vaultSeed=Number.isSafeInteger(options.vaultSeed)?options.vaultSeed>>>0:Math.floor(Math.random()*4294967296);
 state.vaultCodes=randomCodes(state.vaultLevel,state.vaultSeed);
 state.vaultProgress=0;state.vaultOpenedBy=[];state.vaultTeamWon=false;
 state.vaultTurnStartedAt=state.startedAt;state.vaultClockStartedAt=state.startedAt;
 state.players.forEach(p=>Object.assign(p,{vaultProgress:0,vaultElapsedMs:0,vaultFinished:false,vaultTimedOut:false,vaultOpened:[]}));
 return state;
}
export function vaultCode(state,actor=state.active){return state.vaultCodes[(state.vaultMode==='collab'?state.vaultProgress:state.players[actor].vaultProgress)]??null;}
export function vaultDeadline(state){
 if(state.game!=='vaultcracker'||state.phase!=='playing'||!Number.isFinite(state.vaultTurnStartedAt))return null;
 return state.vaultMode==='collab'?state.vaultClockStartedAt+state.vaultMinutes*60000:state.vaultTurnStartedAt+Math.max(0,state.vaultMinutes*60000-state.players[state.active].vaultElapsedMs);
}
export function vaultRemaining(state,now=vaultNow(state),actor=state.active){
 if(state.phase==='won'&&Number.isFinite(state.completedAt))now=state.completedAt;
 const limit=state.vaultMinutes*60000;
 if(!Number.isFinite(state.vaultTurnStartedAt))return limit-state.players[actor].vaultElapsedMs;
 if(state.vaultMode==='collab')return Math.max(0,limit-Math.max(0,now-state.vaultClockStartedAt));
 const player=state.players[actor],live=actor===state.active&&state.phase==='playing'?Math.max(0,now-state.vaultTurnStartedAt):0;
 return Math.max(0,limit-player.vaultElapsedMs-live);
}
export function rebaseVaultClock(state,now=Date.now()){
 if(state.game!=='vaultcracker'||state.phase!=='playing')return state;
 const next=structuredClone(state),shift=now-next.vaultTurnStartedAt;
 next.vaultTurnStartedAt=now;next.vaultClockStartedAt+=shift;return next;
}
export function vaultVisit(state,hits=[]){
 const code=vaultCode(state),clean=hits.map(validHit),used=[];let total=0;
 for(const hit of clean){used.push(hit);total+=value(hit);if(total>=code)break;}
 return {code,total,used,remaining:Math.max(0,(code??0)-total),cracked:code!==null&&total===code,bust:code!==null&&total>code};
}
export function vaultAutoCommit(state,hits){if(!hits.length)return false;const visit=vaultVisit(state,hits);return hits.length>=3||visit.cracked||visit.bust;}
function finishBattle(state){
 if(!state.players.every(p=>p.vaultFinished||p.vaultTimedOut))return false;
 const finished=state.players.map((p,i)=>p.vaultFinished?i:-1).filter(i=>i>=0);
 state.phase='won';state.winner=null;state.reason='vault-no-winner';
 if(finished.length){
  const best=Math.min(...finished.map(i=>state.players[i].vaultElapsedMs));
  const leaders=finished.filter(i=>state.players[i].vaultElapsedMs===best);
  state.winner=leaders.length===1?leaders[0]:null;state.reason=leaders.length===1?'vault-fastest':'vault-tie';
 }
 return true;
}
function advance(state,actor,now){
 if(state.vaultMode==='battle'&&finishBattle(state))return;
 for(let step=1;step<=state.players.length;step++){
  const next=(actor+step)%state.players.length,p=state.players[next];
  if(state.vaultMode==='collab'||!p.vaultFinished&&!p.vaultTimedOut){state.active=next;break;}
 }
 state.vaultTurnStartedAt=now;state.round=Math.floor(state.turns/state.players.length)+1;
}
export function applyVaultTurn(state,turn){
 if(state.phase!=='playing')throw Error('Deze kluispoging is afgelopen.');
 const now=Number.isSafeInteger(turn.clockAt)&&turn.clockAt>=0?Math.max(turn.clockAt,state.vaultTurnStartedAt):Math.max(vaultNow(state),state.vaultTurnStartedAt);
 const deadline=vaultDeadline(state),expired=deadline!==null&&now>=deadline;
 if(turn.timeout&&!expired)throw Error('De tijd is nog niet verstreken.');
 if(!Array.isArray(turn.hits)||turn.hits.length>3||!turn.hits.length&&!expired)throw Error('Voer een tot drie pijlen in.');
 const clean=turn.hits.map(validHit),visit=vaultVisit(state,clean);
 if(!expired&&!visit.cracked&&!visit.bust&&clean.length!==3)throw Error('Voer alle drie de pijlen in.');
 const s=structuredClone(state),actor=s.active,p=s.players[actor],code=vaultCode(s);
 const elapsed=Math.max(0,Math.min(now,deadline)-s.vaultTurnStartedAt);
 p.vaultElapsedMs=Math.min(s.vaultMinutes*60000,p.vaultElapsedMs+elapsed);
 const used=expired?clean:visit.used,total=used.reduce((n,d)=>n+value(d),0);
 p.darts+=used.length;p.points+=total;p.best=Math.max(p.best,total);
 const cracked=!expired&&visit.cracked;
 if(cracked){
  const opened={code,player:actor,darts:used.length,elapsedMs:s.vaultMode==='collab'?now-s.vaultClockStartedAt:p.vaultElapsedMs};
  p.vaultOpened.push(opened);
  if(s.vaultMode==='collab'){s.vaultOpenedBy.push(opened);s.vaultProgress++;}
  else{p.vaultProgress++;p.vaultFinished=p.vaultProgress===5;}
 }
 if(expired){
  p.vaultTimedOut=true;
  if(s.vaultMode==='collab'){s.phase='won';s.winner=null;s.reason='vault-timeout';}
 }
 const input={hits:used,clockAt:now,...(expired?{timeout:true}:{})};
 s.history.push({input,player:actor,name:p.name,leg:1,darts:used.length,score:total,code,cracked,bust:!expired&&visit.bust,timeout:expired,elapsedMs:elapsed,role:'Kluiscode',labels:used.map(label).join(' / ')});s.turns++;
 if(s.vaultMode==='collab'&&s.vaultProgress===5){s.phase='won';s.winner=null;s.vaultTeamWon=true;s.reason='vault-team-open';}
 if(s.phase==='playing')advance(s,actor,now);
 if(s.phase==='won')s.completedAt=now;
 return s;
}
