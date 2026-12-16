import assert from 'node:assert/strict';
import {DartRoom} from '../src/index.js';
import {newMatch,applyTurn} from '../../dist/engine.js';
import {chooseBotTarget} from '../../dist/bot.js';
import {vaultDeadline,vaultAutoCommit} from '../../dist/vault-rules.js';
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
function route(s){const hits=[];while(!vaultAutoCommit(s,hits))hits.push(chooseBotTarget(s,hits,()=>.5));return hits;}
try{
 const f=fixture(),initial=newMatch(['A','B'],0,'single',1,{game:'vaultcracker',vaultMode:'battle',vaultSeed:3});initial.vaultCodes=[999,999,999,999,999];initial.vaultProgress=5;initial.players[0].vaultProgress=5;
 const created=await f.request('/create?code=ABC234',{name:'A',match:{state:initial,undo:[]},public:false},201);
 const keys=[created.key];assert.equal(f.saved.match.state.vaultProgress,0);assert(f.saved.match.state.vaultCodes.every(n=>n>=21&&n<=60));assert.equal(vaultDeadline(f.saved.match.state),null);
 now+=900000;const joined=await f.request('/join',{name:'B',supportedGames:['vaultcracker']});keys.push(joined.key);
 await f.request('/starter',{key:keys[0],starter:1});assert.equal(f.saved.match.state.vaultTurnStartedAt,now);assert.equal(f.saved.match.state.vaultClockStartedAt,now);assert.equal(f.alarm,now+300000);
 let old=f.saved.match.state;const hits=route(old);now+=1000;
 const forged=applyTurn(old,{hits,clockAt:now+10000});forged.players[0].vaultProgress=5;forged.winner=0;forged.vaultTeamWon=true;
 await f.request('/state',{key:keys[0],revision:f.saved.revision,match:{state:forged,undo:[]}},403);
 const played=await f.request('/state',{key:keys[1],revision:f.saved.revision,match:{state:forged,undo:[]}});
 assert.equal(played.match.state.players[1].vaultElapsedMs,1000);assert.equal(played.match.state.players[1].vaultProgress,1);assert.equal(played.match.state.players[0].vaultProgress,0);assert.equal(played.match.state.winner,null);assert.equal(played.match.state.history[0].input.clockAt,now);assert.equal(played.serverNow,now);
 await f.request('/draft',{key:keys[0],seq:1,hits:[{number:1,mult:1}]});
 now=vaultDeadline(f.saved.match.state)+1;const historyBefore=f.saved.match.state.history.length;await Promise.all([f.lane.alarm(),f.lane.alarm()]);assert.equal(f.saved.match.state.history.length,historyBefore+1);
 assert.equal(f.saved.match.state.players[0].vaultTimedOut,true);assert.equal(f.saved.match.state.players[0].darts,1);assert.equal(f.saved.match.state.players[1].vaultElapsedMs,1000);assert.equal(f.saved.match.state.active,1);assert.equal(f.saved.draft,null);
 const revision=f.saved.revision;await f.lane.alarm();assert.equal(f.saved.revision,revision);assert.equal(f.saved.match.state.players[1].vaultTimedOut,false);
 // A client cannot submit a winning visit stamped before an already expired clock.
 old=f.saved.match.state;const late=applyTurn(old,{hits:route(old),clockAt:now+1});now=vaultDeadline(old)+10;
 await f.request('/state',{key:keys[1],revision:f.saved.revision,match:{state:late,undo:[]}},409);
 assert.equal(f.saved.match.state.phase,'won');assert.equal(f.saved.match.state.reason,'vault-no-winner');assert.equal(f.saved.match.state.players[1].vaultProgress,1);
 const c=fixture(),state=newMatch(['A','B'],0,'single',1,{game:'vaultcracker',vaultMode:'collab',vaultLevel:'hard',vaultMinutes:10});
 const host=await c.request('/create?code=DEF234',{name:'A',match:{state,undo:[]},public:false},201),guest=await c.request('/join',{name:'B',supportedGames:['vaultcracker']}),sharedKeys=[host.key,guest.key];
 await c.request('/starter',{key:host.key,starter:0});
 for(let i=0;i<5;i++){const previous=c.saved.match.state;now+=1500;const next=applyTurn(previous,{hits:route(previous),clockAt:now});await c.request('/state',{key:sharedKeys[previous.active],revision:c.saved.revision,match:{state:next,undo:[]}});}
 assert.equal(c.saved.match.state.phase,'won');assert.equal(c.saved.match.state.vaultTeamWon,true);assert.equal(c.saved.match.state.vaultProgress,5);assert.equal(c.saved.match.state.completedAt,now);assert(c.messages.some(m=>m.match.state.vaultTeamWon));
 const beforeKeys=[...c.saved.keys],finished=c.saved.match.state;
 await c.request('/rematch',{key:guest.key,revision:c.saved.revision,starter:1});
 assert.deepEqual(c.saved.keys,beforeKeys);assert.equal(c.saved.match.state.vaultOnline,true);assert.equal(c.saved.match.state.vaultLevel,'hard');assert.equal(c.saved.match.state.vaultMinutes,10);assert.equal(c.saved.match.state.vaultProgress,0);assert.equal(c.saved.match.state.active,1);assert(c.saved.match.state.startedAt>finished.startedAt);
 console.log('PASS online Vault: lobby clock waits for starter, server-generated codes, separate active clocks, authoritative timestamp/scores, late-input rejection, alarms with pending darts, team win broadcast and rematch');
}finally{Date.now=realNow;}
