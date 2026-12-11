import assert from 'node:assert/strict';
import {newMatch,applyTurn} from '../dist/engine.js';
import {newRematch} from '../dist/rematch.js';
const games=['x01','cricket','tactics','gotcha','bobs27','tenlives','fourinarow','scram','killer','bull41','twentyone','seabattle','golf','shanghai','121'];
for(const game of games)for(const count of [2,3,4]){
 const names=Array.from({length:count},(_,i)=>'Speler '+(i+1));
 const options={game:game==='121'?'x01':game,training121:game==='121',starter:0,botLevels:[0,40,50,40],livesMode:'triple',golfHoles:18,golfScoring:'last',shanghaiRounds:20,inMode:'master',scoring:'cut-throat',matchMode:'sets',legsPerSet:5,bull:'50/50',maxRounds:15,fourSymbols:['□','△','×','○']};
 const source=newMatch(names,game==='gotcha'?701:301,'master',4,options);
 source.phase=game==='121'?'leg':'won';source.completedAt=Date.now();source.winner=1;source.history=[{name:names[0],player:0,score:60,darts:3}];source.turns=24;source.round=9;
 source.players.forEach(p=>{p.legs=8;p.darts=27;p.points=100;p.botEffectiveAverage=99;});
 const original=structuredClone(source);
 for(let starter=0;starter<count;starter++){
  const fresh=newRematch(source,starter);
  assert.deepEqual(source,original,'Replay mutated the completed report');
  assert.equal(fresh.active,starter,game+' must start with the selected player');
  assert.equal(fresh.phase,'playing');assert.equal(fresh.winner,null);assert.deepEqual(fresh.history,[]);assert.equal(fresh.turns,0);assert.equal(fresh.round,1);assert.ok(fresh.startedAt>source.startedAt);assert.equal(fresh.completedAt,undefined);
  assert.deepEqual(fresh.players.map(p=>[p.name,p.bot,p.botLevel]),source.players.map(p=>[p.name,p.bot,p.botLevel]));
  for(const field of ['game','out','target','inMode','scoring','matchMode','legsPerSet','bull','maxRounds','training121','livesMode','golfHoles','golfScoring','shanghaiRounds'])assert.equal(fresh[field],source[field],game+' lost '+field);
  assert.ok(fresh.players.every(p=>p.darts===0&&p.points===0&&p.legs===0&&p.botEffectiveAverage===undefined));
  if(game==='fourinarow'){
   assert.deepEqual(fresh.players.map(p=>p.fourSymbol),source.players.map(p=>p.fourSymbol));
   fresh.fourBoard.forEach((value,i)=>{if(value.startsWith('n'))assert.notEqual(value,source.fourBoard[i]);});
   assert.ok(fresh.fourOwners.every(v=>v===null));
  }
  if(game==='seabattle')assert.ok(fresh.players.every(p=>p.seaDamage===0&&p.seaRemaining===14&&p.seaShots.every(n=>n===0)));
  if(game==='killer')assert.ok(fresh.players.every(p=>p.killerNumber===null&&!p.killerActivated&&!p.killerEliminated));
 }
}
let teams=newMatch(['Team 1','Team 2'],501,'double',3,{game:'x01'});teams.teamMode=true;teams.players[0].members=['Axel','Leen'];teams.players[1].members=['Jan'];teams.phase='won';
const again=newRematch(teams,1);assert.deepEqual(again.players[0].members,['Axel','Leen']);again.players[0].members.push('Test');assert.equal(teams.players[0].members.length,2);
const solo=newMatch(['Solo'],27,'double',1,{game:'bobs27'});solo.phase='won';assert.equal(newRematch(solo,0).players.length,1);
assert.throws(()=>newRematch(solo,-1));assert.throws(()=>newRematch(solo,1));assert.throws(()=>newRematch({...solo,phase:'playing'},0));
const oldKiller=newMatch(['A','B'],0,'single',1,{game:'killer'});delete oldKiller.killerRules;oldKiller.phase='won';assert.equal(newRematch(oldKiller,1).killerRules,undefined);
console.log('PASS all 15 games, 2–4 players and every starter; rules, symbols, BOTs and teams retained; fresh scores/boards, independent history and unchanged source report');
