import assert from 'node:assert/strict';
import {DartRoom} from '../src/index.js';
import {newMatch,applyTurn} from '../../dist/engine.js';
import {chooseBotTarget} from '../../dist/bot.js';
import {ordersAutoCommit} from '../../dist/last-orders-rules.js';
const realNow=Date.now;let now=1000000;Date.now=()=>now;
function fixture(){
 let saved=null,alarm=null,queue=Promise.resolve();const messages=[];
 const storage={get:async()=>structuredClone(saved),put:async(_,value)=>{saved=structuredClone(value);},setAlarm:async value=>{alarm=value;},deleteAll:async()=>{saved=null;}};
 const sockets=[{role:0,send:text=>messages.push(JSON.parse(text))},{role:1,send:text=>messages.push(JSON.parse(text))}];
 const context={storage,getWebSockets:()=>sockets,getTags:socket=>[saved.keys[socket.role]],blockConcurrencyWhile:fn=>{const task=queue.then(fn);queue=task.catch(()=>{});return task;}};
 const env={LOBBY:{idFromName:()=>'',get:()=>({fetch:async()=>Response.json({ok:true})})}};
 const lane=new DartRoom(context,env);
 const request=async(path,body,status=200)=>{const response=await lane.fetch(new Request('https://room.internal'+path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{}));const value=await response.json();assert.equal(response.status,status,JSON.stringify(value));return value;};
 return {lane,request,get saved(){return saved;},get alarm(){return alarm;},messages};
}
try{
 for(const mode of ['classic','party','mayhem']){
  const f=fixture(),initial=newMatch(['A','B'],0,'single',1,{game:'lastorders',ordersMode:mode});initial.players[0].ordersCaps=3;initial.players[0].ordersVolume=999;initial.ordersEvent='forged';
  const created=await f.request('/create?code=ABC234',{name:'A',match:{state:initial,undo:[]},public:false},201);
  assert(f.saved.match.state.players.every(p=>p.ordersCaps===0&&p.ordersVolume===0));assert.equal(f.saved.match.state.ordersRules,'180hitters-v1');assert.notEqual(f.saved.match.state.ordersEvent,'forged');
  const keys=[created.key];keys.push((await f.request('/join',{name:'B',supportedGames:['lastorders']})).key);
  await f.request('/starter',{key:keys[1],starter:1});assert.equal(f.saved.match.state.active,1);if(f.saved.match.state.ordersOpening)assert.equal(f.saved.match.state.ordersOpening.player,1);
  for(let turn=0;turn<200&&f.saved.match.state.phase==='playing';turn++){
   const state=f.saved.match.state,actor=state.active,hits=[];
   while(!ordersAutoCommit(state,hits))hits.push(chooseBotTarget(state,hits,()=>.5));
   const valid=applyTurn(state,{hits});if(valid.phase==='won')valid.completedAt=now;
   if(turn===0){
    const forged=structuredClone(valid);forged.players[actor].ordersCaps=3;
    await f.request('/state',{key:keys[1-actor],revision:f.saved.revision,match:{state:valid,undo:[]}},403);
    await f.request('/state',{key:keys[actor],revision:f.saved.revision,match:{state:forged,undo:[]}},400);
   }
   await f.request('/draft',{key:keys[actor],seq:turn+1,hits:hits.slice(0,1)});assert.equal(f.saved.draft.hits.length,1);
   await f.request('/state',{key:keys[actor],revision:f.saved.revision,match:{state:valid,undo:[]}});
   assert.deepEqual(f.saved.match.state,valid);assert.equal(f.saved.draft,null);now+=2000;
  }
  assert.equal(f.saved.match.state.phase,'won',mode);assert.equal(f.saved.match.state.players[f.saved.match.state.winner].ordersCaps,3);
  assert(f.messages.some(message=>message.match?.state?.phase==='won'));
  const oldSeed=f.saved.match.state.ordersSeed;await f.request('/rematch',{key:keys[0],revision:f.saved.revision,starter:0});
  assert.equal(f.saved.match.state.ordersMode,mode);assert(f.saved.match.state.players.every(p=>p.ordersCaps===0));assert.equal(f.saved.match.state.active,0);assert.notEqual(f.saved.match.state.ordersSeed,oldSeed);
 }
 console.log('PASS authoritative Last Orders: clean initial scores/events, chosen starter, forged/wrong-player rejection, identical rule replay for all3modes, live drafts, winner broadcast and rematch');
}finally{Date.now=realNow;}
