// Original 180 Hitters rulebook v1. These event and bull rules are our own
// variant, not a reconstruction of unpublished AutoDarts rules.
export const ordersModes={classic:'Classic',party:'Party',mayhem:'Mayhem'};
export const ordersEvents=[
 ['happy','Happy Hour','Elke basisscore telt dubbel; gestolen bier wordt daarna toegevoegd.'],
 ['half','Halfvolle glazen','Elke basisscore wordt gehalveerd en naar beneden afgerond.'],
 ['extra','Extra scheut','De eerste geraakte pijl krijgt 20 ml extra. Een mis verbruikt de bonus niet.'],
 ['singles','Singles only','Alleen singles en single bull tellen; dubbels, triples en bullseye schenken en stelen niets.'],
 ['double','Dubbel voordeel','Een dubbel krijgt 20 ml extra, ook bullseye.'],
 ['triple','Triplefeest','Een triple krijgt 30 ml extra.'],
 ['frozen','Bevroren glas','Pijl 1 schenkt en steelt niets. Daarna werkt je glas weer normaal.'],
 ['leak','Lek glas','Voor de eerste pijl verdwijnt maximaal 20 ml uit je glas.'],
 ['swap','Rondje wisselen','Voor pijl 1 wisselt je inhoud met de tegenstander met het volste glas. Doppen blijven staan.'],
 ['net','Vangnet','Je eerste overflow deze beurt wordt 140 ml; de volgende wordt weer 100 ml.'],
 ['explode','Exploderend vat','Bij overflow wordt je glas deze beurt 0 ml.'],
 ['steal','Lange vingers','Single bull steelt maximaal 30 ml, bullseye maximaal 60 ml.'],
 ['fair','Eerlijke ronde','Bull telt 25/50 ml zonder bier te stelen.'],
 ['splash','Spetterfeest','Na elke pijl die bier toevoegt verliezen alle tegenstanders maximaal 5 ml.'],
 ['last','Laatste ronde','Deze beurt verdien je al een dop vanaf 150 ml; maximaal blijft 200 ml.']
].map(([id,name,description])=>({id,name,description}));
const eventFor=id=>ordersEvents.find(e=>e.id===id)||null;
export const ordersEvent=state=>eventFor(state.ordersEvent);
export const ordersMinimum=state=>state.ordersEvent==='last'?150:170;
const label=d=>d.number===0?'Mis':d.number===25?(d.mult===2?'BB':'sB'):(d.mult===1?'':d.mult===2?'D':'T')+d.number;
function hit(raw){
 const {number,mult}=raw||{};
 if(!Number.isInteger(number)||!Number.isInteger(mult)||![1,2,3].includes(mult)||(![0,25].includes(number)&&(number<1||number>20))||(number===25&&mult===3)||(number===0&&mult!==1))throw Error('Ongeldige pijl.');
 return {number,mult,label:label(raw)};
}
export function ordersVictim(state,actor=state.active){
 let best=null;
 for(let offset=1;offset<state.players.length;offset++){
  const index=(actor+offset)%state.players.length;
  if(best===null||state.players[index].ordersVolume>state.players[best].ordersVolume)best=index;
 }
 return best;
}
function chooseEvent(state){
 state.ordersRandom=(Math.imul(state.ordersRandom,1664525)+1013904223)>>>0;
 const pool=ordersEvents.filter(event=>event.id!==state.ordersPreviousEvent);
 const chosen=pool[Math.floor(state.ordersRandom/4294967296*pool.length)].id;
 state.ordersPreviousEvent=chosen;return chosen;
}
function beginVisit(state,newRound=false){
 if(state.ordersMode==='classic')state.ordersEvent=null;
 else if(state.ordersMode==='mayhem')state.ordersEvent=chooseEvent(state);
 else if(newRound)state.ordersEvent=state.round%2?chooseEvent(state):null;
 const actor=state.active,p=state.players[actor];state.ordersOpening=null;
 if(state.ordersEvent==='leak'){
  const amount=Math.min(20,p.ordersVolume);p.ordersVolume-=amount;p.ordersSpilled+=amount;
  state.ordersOpening={kind:'leak',player:actor,amount};
 }else if(state.ordersEvent==='swap'){
  const victim=ordersVictim(state,actor),own=p.ordersVolume,other=state.players[victim].ordersVolume;
  p.ordersVolume=other;state.players[victim].ordersVolume=own;
  state.ordersOpening={kind:'swap',player:actor,victim,own,other};
 }
}
export function initOrders(state,options={}){
 state.ordersRules='180hitters-v1';state.ordersMode=Object.prototype.hasOwnProperty.call(ordersModes,options.ordersMode)?options.ordersMode:'classic';
 state.ordersTarget=3;state.ordersSeed=Number.isSafeInteger(options.ordersSeed)?options.ordersSeed>>>0:Math.floor(Math.random()*4294967296);
 state.ordersRandom=state.ordersSeed;state.ordersPreviousEvent=null;state.ordersEvent=null;state.ordersLastDarts=[];state.ordersLastActor=null;
 state.players.forEach(p=>Object.assign(p,{ordersVolume:0,ordersCaps:0,ordersStolen:0,ordersLost:0,ordersSpilled:0,ordersOverflows:0,ordersPoured:0}));
 beginVisit(state,true);return state;
}
export function previewOrders(state,hits=[]){
 if(!Array.isArray(hits)||hits.length>3)throw Error('Voer maximaal drie pijlen in.');
 const s=structuredClone(state),actor=s.active,p=s.players[actor],event=s.ordersEvent,results=[];let scored=0,overflows=0;
 for(const raw of hits){
  if(s.phase!=='playing')break;
  const dart=hit(raw),before=p.ordersVolume;
  const blocked=event==='frozen'&&results.length===0||event==='singles'&&dart.mult!==1;
  let base=blocked?0:dart.number*dart.mult;
  if(base>0){
   if(event==='happy')base*=2;
   if(event==='half')base=Math.floor(base/2);
   if(event==='extra'&&scored===0)base+=20;
   if(event==='double'&&dart.mult===2)base+=20;
   if(event==='triple'&&dart.mult===3)base+=30;
   scored++;
  }
  let victim=null,stolen=0;
  if(!blocked&&dart.number===25&&event!=='fair'){
   victim=ordersVictim(s,actor);stolen=Math.min(s.players[victim].ordersVolume,(dart.mult===2?30:15)*(event==='steal'?2:1));
   s.players[victim].ordersVolume-=stolen;s.players[victim].ordersLost+=stolen;p.ordersStolen+=stolen;
  }
  const poured=base+stolen;let cap=false,overflow=false;
  if(poured>0){
   p.ordersVolume+=poured;p.ordersPoured+=poured;
   if(p.ordersVolume>=ordersMinimum(s)&&p.ordersVolume<=200){p.ordersCaps++;p.ordersVolume=0;cap=true;}
   else if(p.ordersVolume>200){
    overflow=true;p.ordersOverflows++;p.ordersVolume=event==='explode'?0:event==='net'&&overflows===0?140:100;overflows++;
   }
  }
  const splashed=[];
  if(event==='splash'&&poured>0)s.players.forEach((opponent,index)=>{
   if(index===actor)return;const amount=Math.min(5,opponent.ordersVolume);opponent.ordersVolume-=amount;opponent.ordersSpilled+=amount;
   if(amount)splashed.push({player:index,amount});
  });
  p.darts++;p.points+=dart.number*dart.mult;
  results.push({...dart,before,base,poured,victim,stolen,cap,overflow,after:p.ordersVolume,blocked,splashed});
  if(p.ordersCaps===s.ordersTarget){s.phase='won';s.winner=actor;s.reason='orders-three-caps';}
 }
 s.ordersLastDarts=results;s.ordersLastActor=actor;return s;
}
export function ordersAutoCommit(state,hits){return hits.length>=3||hits.length>0&&previewOrders(state,hits).phase==='won';}
export function applyOrdersTurn(state,turn){
 if(state.phase!=='playing')throw Error('Deze partij is afgelopen.');
 if(!Array.isArray(turn.hits)||!turn.hits.length||turn.hits.length>3)throw Error('Voer een tot drie pijlen in.');
 const s=previewOrders(state,turn.hits),actor=state.active,p=s.players[actor],results=s.ordersLastDarts;
 if(s.phase!=='won'&&turn.hits.length!==3)throw Error('Voer alle drie de pijlen in.');
 const input={hits:results.map(({number,mult,label})=>({number,mult,label}))};
 const score=results.reduce((n,d)=>n+d.poured,0);p.best=Math.max(p.best,score);
 s.history.push({input,player:actor,name:p.name,leg:1,darts:results.length,score,labels:results.map(label).join(' / '),event:state.ordersEvent,opening:state.ordersOpening,ordersDarts:structuredClone(results),caps:results.filter(d=>d.cap).length,overflows:results.filter(d=>d.overflow).length,stolen:results.reduce((n,d)=>n+d.stolen,0),remaining:p.ordersVolume,role:'Bier schenken'});
 s.turns++;if(s.phase==='won')return s;
 s.active=(actor+1)%s.players.length;const nextRound=Math.floor(s.turns/s.players.length)+1,newRound=nextRound!==s.round;s.round=nextRound;beginVisit(s,newRound);return s;
}
