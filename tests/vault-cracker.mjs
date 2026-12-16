import assert from 'node:assert/strict';
import {newMatch,applyTurn} from '../dist/engine.js';
import {initVault,vaultBands,vaultVisit,vaultAutoCommit,vaultDeadline,vaultRemaining,rebaseVaultClock} from '../dist/vault-rules.js';
import {chooseBotTarget} from '../dist/bot.js';
import {newRematch} from '../dist/rematch.js';
import {buildGameReport} from '../dist/game-reports.js';
import {applyCameraEvent} from '../dist/autoscoring-rules.js';
function game(count=2,options={}){
 const s=newMatch(Array.from({length:count},(_,i)=>'Speler '+(i+1)),0,'single',1,{game:'vaultcracker',vaultSeed:7,...options});
 s.startedAt=1000;s.vaultTurnStartedAt=1000;s.vaultClockStartedAt=1000;return s;
}
const hit=(number,mult=1)=>({number,mult});
for(const level of Object.keys(vaultBands))for(let seed=0;seed<50;seed++){
 const s=game(4,{vaultLevel:level,vaultSeed:seed});assert.equal(new Set(s.vaultCodes).size,5);assert(s.vaultCodes.every(n=>n>=vaultBands[level][0]&&n<=vaultBands[level][1]));
 assert.deepEqual(s.vaultCodes,game(4,{vaultLevel:level,vaultSeed:seed}).vaultCodes);
}
assert.throws(()=>game(1,{vaultMode:'battle'}));assert.equal(game(1).players.length,1);
let s=game();s.vaultCodes=[25,50,37,60,121];
assert.equal(vaultVisit(s,[hit(20)]).remaining,5);assert(!vaultAutoCommit(s,[hit(20)]));
assert.throws(()=>applyTurn(s,{hits:[hit(20)],clockAt:1100}));
let opened=applyTurn(s,{hits:[hit(25)],clockAt:2000});assert.equal(opened.vaultProgress,1);assert.equal(opened.active,1);assert.equal(opened.players[0].darts,1);assert.equal(opened.history[0].code,25);assert.equal(opened.history[0].cracked,true);
opened=applyTurn(opened,{hits:[hit(25,2)],clockAt:3000});assert.equal(opened.vaultProgress,2);assert.equal(opened.vaultOpenedBy[1].player,1);
opened=applyTurn(opened,{hits:[hit(20),hit(17)],clockAt:4000});assert.equal(opened.vaultProgress,3);assert.equal(opened.history.at(-1).darts,2);
opened=applyTurn(opened,{hits:[hit(20,3)],clockAt:5000});assert.equal(opened.vaultProgress,4);
opened=applyTurn(opened,{hits:[hit(20,3),hit(17,3),hit(10)],clockAt:6000});assert.equal(opened.phase,'won');assert.equal(opened.vaultTeamWon,true);assert.equal(opened.winner,null);assert.equal(opened.completedAt,6000);assert.equal(opened.players.reduce((n,p)=>n+p.darts,0),8);
assert.equal(buildGameReport(opened).rows.length,5);assert(buildGameReport(opened).players.every(p=>p.stats.some(([name,status])=>name==='Status'&&status==='Gewonnen')));
assert.equal(vaultRemaining(opened,999999999),vaultRemaining(opened,6000));
let bust=game();bust.vaultCodes[0]=25;bust=applyTurn(bust,{hits:[hit(20),hit(10),hit(20,3)],clockAt:2000});assert.equal(bust.vaultProgress,0);assert.equal(bust.players[0].darts,2);assert.equal(bust.active,1);assert.equal(bust.history[0].bust,true);
let miss=game();miss.vaultCodes[0]=37;miss=applyTurn(miss,{hits:[hit(20),hit(5),hit(0)],clockAt:3000});assert.equal(miss.vaultProgress,0);assert.equal(miss.active,1);assert.equal(vaultCodeOrFirst(miss),37);
function vaultCodeOrFirst(state){return state.vaultCodes[state.vaultProgress];}
assert.throws(()=>applyTurn(game(),{hits:[hit(25,3)],clockAt:2000}));
assert.throws(()=>applyTurn(game(),{hits:[],timeout:true,clockAt:2000}));
let expired=game();expired=applyTurn(expired,{hits:[],timeout:true,clockAt:vaultDeadline(expired)});assert.equal(expired.phase,'won');assert.equal(expired.reason,'vault-timeout');assert.equal(expired.vaultTeamWon,false);assert.equal(expired.history[0].darts,0);
let battle=game(2,{vaultMode:'battle'});battle.vaultCodes=[25,25,25,25,25];
for(let turn=0;turn<10;turn++){const actor=battle.active;const elapsed=actor===0?10000:1000;battle=applyTurn(battle,{hits:[hit(25)],clockAt:battle.vaultTurnStartedAt+elapsed});}
assert.equal(battle.phase,'won');assert.equal(battle.winner,1);assert.equal(battle.players[0].vaultElapsedMs,50000);assert.equal(battle.players[1].vaultElapsedMs,5000);
let timed=game(3,{vaultMode:'battle'});timed=applyTurn(timed,{hits:[hit(20)],timeout:true,clockAt:vaultDeadline(timed)});assert.equal(timed.phase,'playing');assert.equal(timed.players[0].vaultTimedOut,true);assert.equal(timed.active,1);assert.equal(timed.players[0].darts,1);assert.equal(timed.players[1].vaultElapsedMs,0);
const beforeRemaining=vaultRemaining(timed,timed.vaultTurnStartedAt),rebased=rebaseVaultClock(timed,9000000);assert.equal(vaultRemaining(rebased,9000000),beforeRemaining);
for(const mode of ['collab','battle'])for(const level of ['easy','medium','hard']){
 const source=game(4,{vaultMode:mode,vaultLevel:level,vaultMinutes:10,botLevels:[0,40,50,0]});source.phase='won';source.completedAt=2000;
 const replay=newRematch(source,3);assert.equal(replay.vaultMode,mode);assert.equal(replay.vaultLevel,level);assert.equal(replay.vaultMinutes,10);assert.equal(replay.active,3);assert.equal(replay.history.length,0);assert(replay.players.every(p=>p.vaultProgress===0&&p.vaultElapsedMs===0));assert.equal(replay.players[1].botLevel,40);
}
for(let code=21;code<=121;code++){
 const state=game(2,{vaultMode:'battle',botLevels:[40,50]});state.vaultCodes[0]=code;const hits=[];
 while(hits.length<3&&!vaultAutoCommit(state,hits))hits.push(chooseBotTarget(state,hits,()=>.5));
 assert.equal(vaultVisit(state,hits).total,code,'BOT exact route '+code);
}
// Cameras use the identical early-claim rules and keep partial darts separate.
const realNow=Date.now;Date.now=()=>2000;
try{
 let camera={match:{state:game(),undo:[]},hits:[]};camera.match.state.vaultCodes=[37,25,50,60,121];
 camera=applyCameraEvent(camera.match,{hits:camera.hits},{kind:'dart',hit:hit(20)});
 assert.equal(camera.hits.length,1);assert.equal(camera.closed,false);assert.equal(camera.match.state.history.length,0);
 camera=applyCameraEvent(camera.match,{hits:camera.hits},{kind:'dart',hit:hit(17)});
 assert.equal(camera.hits.length,0);assert.equal(camera.closed,true);assert.equal(camera.match.state.vaultProgress,1);assert.equal(camera.match.state.active,1);
 assert.equal(camera.match.state.history[0].darts,2);
 camera=applyCameraEvent(camera.match,null,{kind:'dart',hit:hit(25)});
 assert.equal(camera.match.state.vaultProgress,2);assert.equal(camera.match.state.history[1].darts,1);
}finally{Date.now=realNow;}
console.log('PASS Vault Cracker: code generation, early claims/busts, cooperative win, Battle clocks/timeouts, correction/report/rematch, exact BOT routes and camera partial-dart parity');
