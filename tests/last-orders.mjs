import assert from 'node:assert/strict';
import {newMatch,applyTurn} from '../dist/engine.js';
import {ordersEvents,previewOrders,ordersVictim,ordersAutoCommit} from '../dist/last-orders-rules.js';
import {chooseBotTarget,botDart,botVisit} from '../dist/bot.js';
import {applyCameraEvent} from '../dist/autoscoring-rules.js';
import {newRematch} from '../dist/rematch.js';
import {buildGameReport} from '../dist/game-reports.js';
import {gameMoments} from '../dist/game-moments.js';
const dart=(number,mult=1)=>({number,mult}),miss=dart(0),darts=(...hits)=>({hits});
function game(count=2,options={}){const s=newMatch(Array.from({length:count},(_,i)=>'Speler '+(i+1)),0,'single',1,{game:'lastorders',ordersSeed:6,...options});s.startedAt=1000;return s;}
function event(id,volume=100){const s=game();s.ordersEvent=id;s.players[0].ordersVolume=volume;s.players[1].ordersVolume=100;return s;}
assert.equal(ordersEvents.length,15);assert.equal(new Set(ordersEvents.map(e=>e.id)).size,15);
assert.throws(()=>game(1));assert.throws(()=>game(5));assert.equal(game().ordersRules,'180hitters-v1');
let s=game();s.players[0].ordersVolume=145;
let preview=previewOrders(s,[dart(20),dart(5),dart(20,3)]);assert.equal(preview.players[0].ordersCaps,1);assert.equal(preview.players[0].ordersVolume,60);assert.equal(preview.players[0].darts,3);assert.equal(s.players[0].ordersVolume,145);
let cap=applyTurn(s,darts(dart(20),dart(5),dart(20,3)));assert.equal(cap.history[0].caps,1);assert.equal(cap.active,1);
s=game();s.players[0].ordersVolume=160;preview=previewOrders(s,[dart(20,3),dart(20,3),dart(20)]);assert.equal(preview.players[0].ordersCaps,1);assert.equal(preview.players[0].ordersVolume,0);assert.equal(preview.players[0].ordersOverflows,1);
s=game();s.players[0].ordersVolume=140;s.players[1].ordersVolume=100;
preview=previewOrders(s,[dart(25)]);assert.equal(preview.players[0].ordersCaps,1);assert.equal(preview.players[1].ordersVolume,85);assert.equal(preview.ordersLastDarts[0].stolen,15);
preview=previewOrders(game(),[dart(25,2)]);assert.equal(preview.players[0].ordersVolume,50);assert.equal(preview.ordersLastDarts[0].stolen,0);
s=game(4);s.active=2;s.players[0].ordersVolume=s.players[1].ordersVolume=s.players[3].ordersVolume=100;assert.equal(ordersVictim(s),3);s.players[0].ordersVolume=101;assert.equal(ordersVictim(s),0);
s=game();s.players[0].ordersCaps=2;s.players[0].ordersVolume=160;
assert(ordersAutoCommit(s,[dart(20)]));let won=applyTurn(s,darts(dart(20),dart(20,3),dart(20,3)));assert.equal(won.phase,'won');assert.equal(won.winner,0);assert.equal(won.players[0].darts,1);assert.equal(won.history[0].darts,1);assert.throws(()=>applyTurn(game(),darts(dart(20))));
// Every event is independently checked against the written rulebook.
assert.equal(previewOrders(event('happy',0),[dart(20,3)]).players[0].ordersVolume,120);
assert.equal(previewOrders(event('half',0),[dart(19)]).players[0].ordersVolume,9);
preview=previewOrders(event('extra',0),[miss,dart(20),dart(20)]);assert.equal(preview.players[0].ordersVolume,60);
preview=previewOrders(event('singles',0),[dart(20,3),dart(25,2),dart(25)]);assert.equal(preview.players[0].ordersVolume,40);assert.equal(preview.players[1].ordersVolume,85);
assert.equal(previewOrders(event('double',0),[dart(25,2)]).players[0].ordersVolume,100);
assert.equal(previewOrders(event('triple',0),[dart(20,3)]).players[0].ordersVolume,90);
preview=previewOrders(event('frozen',0),[dart(25,2),dart(20)]);assert.equal(preview.players[0].ordersVolume,20);assert.equal(preview.players[1].ordersVolume,100);
assert.equal(previewOrders(event('frozen',0),[miss,dart(25)]).players[0].ordersVolume,40);
preview=previewOrders(event('net',160),[dart(20,3),dart(20,3),dart(20,3)]);assert.equal(preview.ordersLastDarts[0].after,140);assert.equal(preview.ordersLastDarts[1].cap,true);assert.equal(preview.players[0].ordersVolume,60);
assert.equal(previewOrders(event('explode',160),[dart(20,3)]).players[0].ordersVolume,0);
preview=previewOrders(event('steal',0),[dart(25,2)]);assert.equal(preview.players[0].ordersVolume,110);assert.equal(preview.players[1].ordersVolume,40);
preview=previewOrders(event('fair',0),[dart(25,2)]);assert.equal(preview.players[0].ordersVolume,50);assert.equal(preview.players[1].ordersVolume,100);
preview=previewOrders(event('splash',160),[dart(20)]);assert.equal(preview.players[0].ordersCaps,1);assert.equal(preview.players[1].ordersVolume,95);
preview=previewOrders(event('last',149),[miss,dart(1)]);assert.equal(preview.players[0].ordersCaps,1);assert.equal(preview.ordersLastDarts[0].cap,false);
// Find deterministic event seeds; opening effects apply once and are replayable.
function seedFor(id){for(let seed=0;seed<10000;seed++){const state=game(2,{ordersMode:'mayhem',ordersSeed:seed});if(state.ordersEvent===id)return seed;}throw Error('Missing seed for '+id);}
for(const id of ['leak','swap']){
 let source=game(2,{ordersMode:'mayhem',ordersSeed:seedFor(id)});const nextEvent=applyTurn(source,darts(miss,miss,miss)).ordersEvent;
 assert(nextEvent!==id);const repeat=game(2,{ordersMode:'mayhem',ordersSeed:seedFor(id)});assert.deepEqual(source,repeat);
 let next;
 for(let seed=0;seed<10000;seed++){
  const candidate=game(2,{ordersMode:'mayhem',ordersSeed:seed});candidate.players[0].ordersVolume=40;candidate.players[1].ordersVolume=100;
  const result=applyTurn(candidate,darts(miss,miss,miss));if(result.ordersEvent===id){next=result;break;}
 }
 assert(next);assert.equal(next.players[1].ordersVolume,id==='leak'?80:40);
 assert.equal(next.players[0].ordersVolume,id==='leak'?40:100);
 assert.equal(previewOrders(next,[miss,miss]).players[1].ordersVolume,next.players[1].ordersVolume,'opening effect applies once');
}
// Party round cadence: same event for everybody, then one event-free round.
s=game(4,{ordersMode:'party'});const first=s.ordersEvent;for(let i=0;i<4;i++){assert.equal(s.ordersEvent,first);s=applyTurn(s,darts(miss,miss,miss));}assert.equal(s.round,2);assert.equal(s.ordersEvent,null);
for(let i=0;i<4;i++)s=applyTurn(s,darts(miss,miss,miss));assert.equal(s.round,3);assert(s.ordersEvent&&s.ordersEvent!==first);
for(let seed=0;seed<40;seed++){
 const a=game(4,{ordersMode:'mayhem',ordersSeed:seed}),b=game(4,{ordersMode:'mayhem',ordersSeed:seed});
 assert.deepEqual(applyTurn(a,darts(dart(20),dart(25),miss)),applyTurn(b,darts(dart(20),dart(25),miss)));
}
// Camera input stores physical darts separately; only a winning dart ends early.
s=game();s.players[0].ordersVolume=160;
let camera={match:{state:s,undo:[]},hits:[]};for(const [i,d] of [dart(20),dart(20),miss].entries()){
 camera=applyCameraEvent(camera.match,{hits:camera.hits},{kind:'dart',hit:d});assert.equal(camera.hits.length,i===2?0:i+1);
}assert.equal(camera.match.state.history[0].caps,1);assert.equal(camera.match.state.players[0].ordersVolume,20);
s=game();s.players[0].ordersCaps=2;s.players[0].ordersVolume=160;camera=applyCameraEvent({state:s,undo:[]},null,{kind:'dart',hit:dart(20)});assert.equal(camera.closed,true);assert.equal(camera.match.state.phase,'won');
const report=buildGameReport(won);assert.equal(report.rows.length,1);assert.equal(report.players[0].stats[0][1],'3');
for(const mode of ['classic','party','mayhem']){const old=game(4,{ordersMode:mode,botLevels:[0,40,50,0]});old.phase='won';old.winner=1;const next=newRematch(old,3);assert.equal(next.active,3);assert.equal(next.ordersMode,mode);assert(next.players.every(p=>p.ordersCaps===0&&p.ordersVolume===0));assert.equal(next.players[1].botLevel,40);}
const before=game();before.players[0].ordersVolume=160;const after=applyTurn(before,darts(dart(20),miss,miss));assert(gameMoments(before,after).some(e=>e.title==='GOUDEN DOP!'));assert.equal(gameMoments(after,structuredClone(after)).length,0);
// Serious BOT play: every event's immediate cap is preferred over overflow,
// sensible singles close a near-full glass, and equally useful openings vary.
const targets=new Set();for(let i=0;i<60;i++){const source=game();source.startedAt=i;targets.add(JSON.stringify(chooseBotTarget(source)));}assert(targets.size>=3,targets);
for(const id of [null,...ordersEvents.map(e=>e.id)]){
 const source=event(id,160);source.players[0].ordersCaps=2;
 const target=chooseBotTarget(source);const result=previewOrders(source,[target]);
 if(!['frozen','half'].includes(id))assert.equal(result.phase,'won','BOT cap route '+id);
}
const easyWin=event(null,160);easyWin.players[0].ordersCaps=2;const safeTarget=chooseBotTarget(easyWin);assert.equal(safeTarget.mult,1);assert(safeTarget.number>=10&&safeTarget.number<=20,'Prefer a broad winning single over an unnecessary bull steal');
// Full matches use the real 40/50 scatter model, not perfect scripted darts.
let randomSeed=78213;const random=()=>{randomSeed=(Math.imul(randomSeed,1664525)+1013904223)>>>0;return randomSeed/4294967296;};
for(const mode of ['classic','party','mayhem'])for(const count of [2,4]){
 let state=game(count,{ordersMode:mode,botLevels:Array.from({length:count},(_,i)=>i%2?50:40)});
 for(let visit=0;visit<1000&&state.phase==='playing';visit++){
  const hits=[];while(!botVisit(state,hits)){hits.push(botDart(state,hits,random));assert(hits.length<=3);}
  state=applyTurn(state,{hits});assert(state.players.every(p=>p.ordersVolume>=0&&p.ordersVolume<170&&p.ordersCaps>=0&&p.ordersCaps<=3));
 }
 assert.equal(state.phase,'won',mode+'/'+count);assert.equal(state.players[state.winner].ordersCaps,3);
}
console.log('PASS Last Orders: base/bull/cap/overflow rules, all15 events, deterministic cadence/replay, camera darts, BOT strategy and full 40/50 matches, reports/rematch and no repeated effects');
