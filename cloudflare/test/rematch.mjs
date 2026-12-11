import assert from 'node:assert/strict';
import {DartRoom} from '../src/index.js';
import {newMatch} from '../../dist/engine.js';

for(const game of ['fourinarow','killer','seabattle','golf','shanghai'])for(const count of [2,3,4]){
 const match={state:newMatch(Array.from({length:count},(_,i)=>'Speler '+i),0,'single',1,{game,golfHoles:18,golfScoring:'last',shanghaiRounds:20}),undo:[]};
 match.state.phase='won';match.state.winner=0;match.state.completedAt=Date.now();
 const keys=Array.from({length:count},(_,i)=>'key-'+i),snapshot={code:'ABC234',revision:7,match,keys,updated:Date.now(),started:true,starter:0,draft:null};
 let saved=structuredClone(snapshot),queue=Promise.resolve(),broadcast=[];
 const storage={get:async()=>structuredClone(saved),put:async(_,v)=>{saved=structuredClone(v);},setAlarm:async()=>{}};
 const context={storage,getWebSockets:()=>[{send:text=>broadcast.push(JSON.parse(text))}],getTags:()=>[keys[1]],blockConcurrencyWhile:fn=>{const task=queue.then(fn);queue=task.catch(()=>{});return task;}};
 const env={LOBBY:{idFromName:()=>'',get:()=>({fetch:async()=>Response.json({ok:true})})}};
 const lane=new DartRoom(context,env);
 const request=body=>lane.fetch(new Request('https://room.internal/rematch',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}));
 assert.equal((await request({key:'bad',revision:7,starter:1})).status,404);
 assert.equal((await request({key:keys[1],revision:6,starter:1})).status,409);
 assert.equal((await request({key:keys[1],revision:7,starter:count})).status,400);
 assert.deepEqual(saved,snapshot);
 const [first,second]=await Promise.all([request({key:keys[1],revision:7,starter:count-1}),request({key:keys[0],revision:7,starter:0})]);
 assert.equal(first.status,200);assert.equal(second.status,409);
 const result=await first.json();assert.equal(result.code,snapshot.code);assert.equal(result.match.state.active,count-1);assert.equal(result.starter,count-1);assert.equal(result.starterPending,false);
 assert.deepEqual(saved.keys,keys);assert.deepEqual(saved.match.state.history,[]);assert.ok(saved.match.state.startedAt>match.state.startedAt);assert.equal(saved.match.state.phase,'playing');
 assert.deepEqual(saved.match.state.players.map(p=>p.name),match.state.players.map(p=>p.name));
 assert.equal(broadcast.length,1);assert.equal(broadcast[0].revision,8);
 if(game==='seabattle'){
  assert.ok(result.match.state.players[0].seaFleet.every(n=>n===null),'New opponent fleet leaked');
  assert.equal(result.match.state.players[1].seaFleet.filter(n=>n>0).length,7);
 }
 assert.equal((await request({key:keys[1],revision:8,starter:1})).status,409);
}
console.log('PASS 5 online games × 2–4 players: participant keys/lane retained, starter broadcast, fresh private fleets, revision conflicts and simultaneous selections');
