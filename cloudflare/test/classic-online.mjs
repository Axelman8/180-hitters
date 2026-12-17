import assert from 'node:assert/strict';
import {DartRoom} from '../src/index.js';
import {newOnlineClassic} from '../../dist/classic-online.js';
import {applyTurn} from '../../dist/engine.js';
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
async function lane(game,options={},count=2){
 const f=fixture(),created=await f.request('/create?code=ABC234',{name:'A',match:{state:newOnlineClassic(['A','B','C','D'].slice(0,count),{game,...options}),undo:[]}},201),keys=[created.key];
 for(let i=1;i<count;i++)keys.push((await f.request('/join',{name:['A','B','C','D'][i],supportedGames:[game]})).key);
 await f.request('/starter',{key:keys[1],starter:options.starter||0});
 return {f,keys,async turn(input){const state=f.saved.match.state,actor=state.active,next=applyTurn(state,input);if(next.phase==='won')next.completedAt=Date.now();await f.request('/state',{key:keys[actor],revision:f.saved.revision,match:{state:next,undo:[]}});return f.saved.match.state;}};
}
for(const game of ['x01','cricket','tactics']){
 const {f,keys,turn}=await lane(game,{start:301,target:2});
 const input=game==='x01'?{score:180,darts:3}:{hits:[{number:20,mult:3},{number:20,mult:3},{number:19,mult:3}]};
 const next=applyTurn(f.saved.match.state,input),forged=structuredClone(next);forged.players[0].remaining=0;
 await f.request('/state',{key:keys[1],revision:f.saved.revision,match:{state:next,undo:[]}},403);
 await f.request('/state',{key:keys[0],revision:f.saved.revision,match:{state:forged,undo:[]}},400);
 await f.request('/draft',{key:keys[0],revision:f.saved.revision-1,seq:1,hits:[]},409);
 await f.request('/draft',{key:keys[0],revision:f.saved.revision,seq:2,hits:game==='x01'?[]:input.hits.slice(0,1),entry:game==='x01'?'180':''});
 if(game==='x01')assert.equal(f.saved.draft.entry,'180');
 await turn(input);assert.equal(f.saved.match.state.active,1);assert.equal(f.saved.draft,null);
 await f.request('/draft',{key:keys[0],revision:f.saved.revision,seq:3,hits:[]},403);
}
// All Cricket/Tactics scoring modes, all four roles, every target and a final leg.
for(const game of ['cricket','tactics'])for(const scoring of ['standard','cut-throat','no-score']){
 const {f,keys,turn}=await lane(game,{scoring,target:1},4),targets=[...Array.from({length:game==='tactics'?11:6},(_,i)=>20-i),25];
 for(const number of targets){
  const state=f.saved.match.state;
  if(state.active!==0)throw Error('wrong turn');
  await turn({hits:[{number,mult:number===25?2:3},...(number===25?[{number:25,mult:1}]:[{number:0,mult:1},{number:0,mult:1}])]});
  if(f.saved.match.state.phase==='won')break;
  for(let i=1;i<4;i++)await turn({hits:Array.from({length:3},()=>({number:0,mult:1}))});
 }
 assert.equal(f.saved.match.state.phase,'won');assert.equal(f.saved.match.state.winner,0);
 const previous=f.saved.match.state;await f.request('/rematch',{key:keys[3],revision:f.saved.revision,starter:2});assert.equal(f.saved.match.state.scoring,scoring);assert.equal(f.saved.match.state.active,2);assert(f.saved.match.state.onlineClassic);assert.notEqual(previous.startedAt,f.saved.match.state.startedAt);
}
// Atomic next-leg, sets, numeric and dart input, with another player advancing.
{
 const {f,keys,turn}=await lane('x01',{start:121,out:'single',matchMode:'sets',target:1,legsPerSet:2});
 await turn({score:121,darts:3});assert.equal(f.saved.match.state.phase,'leg');
 const payload={key:keys[1],revision:f.saved.revision,startedAt:f.saved.match.state.startedAt,leg:1};
 const responses=await Promise.all([f.lane.fetch(new Request('https://room.internal/next-leg',{method:'POST',body:JSON.stringify(payload)})),f.lane.fetch(new Request('https://room.internal/next-leg',{method:'POST',body:JSON.stringify(payload)}))]);
 assert.deepEqual(responses.map(r=>r.status).sort(),[200,409]);assert.equal(f.saved.match.state.leg,2);assert.equal(f.saved.match.state.active,1);
 await turn({score:0,darts:3});await turn({hits:[{number:20,mult:3},{number:20,mult:3},{number:1,mult:1}]});assert.equal(f.saved.match.state.phase,'won');assert.equal(f.saved.match.state.players[0].sets,1);
}
// Double-in/out + bust, free play finalization, and round-limit winner can differ from actor.
{
 const {f,keys,turn}=await lane('x01',{start:121,inMode:'double',out:'double',matchMode:'off'});
 await turn({hits:[{number:20,mult:1},{number:20,mult:2},{number:20,mult:3}]});assert.equal(f.saved.match.state.players[0].remaining,21);
 await turn({score:0,darts:3});await turn({hits:[{number:20,mult:1}]});assert.equal(f.saved.match.state.players[0].remaining,21);
 await turn({score:0,darts:3});await turn({hits:[{number:1,mult:1},{number:10,mult:2}]});assert.equal(f.saved.match.state.phase,'leg');
 await f.request('/finish',{key:keys[1],revision:f.saved.revision,startedAt:f.saved.match.state.startedAt,leg:1});assert.equal(f.saved.match.state.phase,'won');assert.equal(f.saved.match.state.winner,null);
}
{
 const {f,turn}=await lane('x01',{start:901,maxRounds:15,target:1});
 for(let i=0;i<30;i++)await turn({score:i===0?60:0,darts:3});assert.equal(f.saved.match.state.winner,0);assert.equal(f.saved.match.state.history.at(-1).name,'B');
}
// Two simultaneous score submissions cannot both replace the same visit.
{
 const {f,keys}=await lane('x01');const revision=f.saved.revision;
 const requests=[60,100].map(score=>f.lane.fetch(new Request('https://room.internal/state',{method:'POST',body:JSON.stringify({key:keys[0],revision,match:{state:applyTurn(f.saved.match.state,{score,darts:3}),undo:[]}})})));
 const responses=await Promise.all(requests);assert.deepEqual(responses.map(r=>r.status).sort(),[200,409]);assert.equal(f.saved.match.state.history.length,1);
 await f.request('/draft',{key:keys[0],revision,seq:100,hits:[]},403);assert.equal(f.saved.match.state.history.length,1);
}
assert.throws(()=>newOnlineClassic(['A','B'],{game:'x01',start:999}));assert.throws(()=>newOnlineClassic(['A','B'],{game:'cricket',teamMode:true}));
console.log('PASS classic online: all3games, all scoring modes, 2?4roles, live totals/darts, exact rule replay, wrong-role/forged/stale rejection, atomic next leg, sets, free play, round limits and rematch');
