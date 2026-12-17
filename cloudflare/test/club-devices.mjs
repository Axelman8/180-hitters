import assert from 'node:assert/strict';
import {ClubRegistry} from '../src/index.js';

const values=new Map();let queue=Promise.resolve();
const context={storage:{get:async key=>structuredClone(values.get(key)),put:async(key,value)=>values.set(key,structuredClone(value))},
  blockConcurrencyWhile:fn=>{const task=queue.then(fn);queue=task.catch(()=>{});return task;}};
const registry=new ClubRegistry(context,{CLUB_CODE:'test-club',ADMIN_SETUP_CODE:'test-admin'});
async function post(path,body,status=200){const reply=await registry.fetch(new Request('https://club.internal'+path,{method:'POST',headers:{'Content-Type':'application/json','X-Client-IP':'unit'},body:JSON.stringify(body)}));const value=await reply.json();assert.equal(reply.status,status,JSON.stringify(value));return value;}
const owner=await post('/admin/activate',{name:'Host',adminCode:'test-admin'});
const registration=await post('/register',{name:'Leen',clubCode:'test-club'},201);
await post('/admin/action',{adminToken:owner.adminToken,id:registration.member.id,action:'approve'});
const legacy=await post('/status',{requestToken:registration.requestToken});
const make=(id,kind,name)=>({deviceId:id,kind,name});
const nucDetails=make('nuc-device-0123456789','nuc','Leen thuis');
const nuc=await post('/devices/register',{accessToken:legacy.accessToken,...nucDetails});
assert.notEqual(nuc.accessToken,legacy.accessToken);
assert.equal((await post('/status',{accessToken:nuc.accessToken})).accessToken,nuc.accessToken);
assert.equal((await post('/authorize',{accessToken:nuc.accessToken})).name,'Leen');
const pair=await post('/devices/code',{accessToken:nuc.accessToken});
assert.equal(pair.code.length,8);assert.ok(pair.expiresAt>Date.now());
const mobile=await post('/devices/claim',{code:pair.code,...make('phone-device-0123456789','mobiel','Leen telefoon')});
assert.equal(mobile.member.id,nuc.member.id);assert.notEqual(mobile.accessToken,nuc.accessToken);assert.ok(!mobile.adminToken);
await post('/devices/claim',{code:pair.code,...make('third-device-0123456789','tablet','Tablet')},400);
await post('/devices/register',{accessToken:mobile.accessToken,...nucDetails},403);
const devices=await post('/devices/list',{accessToken:mobile.accessToken});assert.equal(devices.devices.length,2);
assert.ok(devices.devices.every(device=>!('token' in device)));assert.equal(devices.currentDeviceId,mobile.device.id);
const friends=(await post('/players',{accessToken:owner.accessToken})).players;
assert.equal(friends.length,1);assert.equal(friends[0].devices.length,2);assert.ok(!JSON.stringify(friends).includes(mobile.accessToken));
const send=async(deviceId='',code='ABC234')=>post('/invite',{accessToken:owner.accessToken,recipientId:nuc.member.id,code,deviceId});
const targeted=await send(nuc.device.id);
assert.equal(targeted.invite.deviceName,'Leen thuis');
assert.equal((await post('/invitations',{accessToken:nuc.accessToken})).invitations.length,1);
assert.equal((await post('/invitations',{accessToken:mobile.accessToken})).invitations.length,0);
assert.equal((await post('/invitations',{accessToken:legacy.accessToken})).invitations.length,0); // Old Android background workers.
await post('/invite/dismiss',{accessToken:mobile.accessToken,id:targeted.invite.id});
assert.equal((await post('/invitations',{accessToken:nuc.accessToken})).invitations.length,1);
await send(mobile.device.id);assert.equal((await post('/invitations',{accessToken:mobile.accessToken})).invitations.length,1);
await send();assert.equal((await post('/invitations',{accessToken:legacy.accessToken})).invitations.length,1);
assert.equal((await post('/invitations',{accessToken:nuc.accessToken})).invitations.length,2);
await post('/invite',{accessToken:owner.accessToken,recipientId:nuc.member.id,code:'ABC234',deviceId:'unknown'},409);
// Device status uses a throttled foreground heartbeat, never background polling.
let members=await context.storage.get('members');members.find(m=>m.id===nuc.member.id).devices.find(d=>d.id===mobile.device.id).lastSeen=1;await context.storage.put('members',members);
await post('/invitations',{accessToken:mobile.accessToken});
assert.equal((await post('/devices/list',{accessToken:nuc.accessToken})).devices.find(d=>d.id===mobile.device.id).online,false);
await post('/invitations',{accessToken:mobile.accessToken,foreground:true});
assert.equal((await post('/devices/list',{accessToken:nuc.accessToken})).devices.find(d=>d.id===mobile.device.id).online,true);
// A pairing code cannot be redeemed concurrently twice.
const concurrentCode=await post('/devices/code',{accessToken:nuc.accessToken});
const replies=await Promise.all([1,2].map(n=>registry.fetch(new Request('https://club.internal/devices/claim',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code:concurrentCode.code,...make('parallel-device-012345678'+n,'tablet','Tablet')})}))));
assert.deepEqual(replies.map(r=>r.status).sort(),[200,400]);
const expired=await post('/devices/code',{accessToken:nuc.accessToken});let pairs=await context.storage.get('pairings');pairs[0].expiresAt=1;await context.storage.put('pairings',pairs);
await post('/devices/claim',{code:expired.code,...make('expired-device-012345678','tablet','Tablet')},400);
await post('/devices/revoke',{accessToken:nuc.accessToken,deviceId:mobile.device.id});
await post('/invitations',{accessToken:mobile.accessToken},403);await post('/status',{accessToken:mobile.accessToken},404);
assert.equal((await post('/authorize',{accessToken:nuc.accessToken})).approved,true);
await post('/admin/action',{adminToken:owner.adminToken,id:nuc.member.id,action:'block'});
await post('/invitations',{accessToken:nuc.accessToken},403);
assert.equal((await post('/status',{accessToken:nuc.accessToken})).member.status,'blocked');
await context.storage.put('pair-rate:unit',{start:Date.now(),count:0});
for(let n=0;n<5;n++)await post('/devices/claim',{code:'BADCODE2',...make('limited-device-012345678','tablet','Tablet')},400);
await post('/devices/claim',{code:'BADCODE2',...make('limited-device-012345678','tablet','Tablet')},429);
console.log('PASS profile/device migration, single-use/expired/concurrent pairing, separate credentials, targeted/legacy invitation isolation, presence, revocation and blocked profiles');
