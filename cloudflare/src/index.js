import {memberAuth, publicDevice, invitationFor, deviceRequest} from './club-devices.js';
import {initOrders} from '../../dist/last-orders-rules.js';
import {onlineGameIds,classicOnlineIds} from '../../dist/online-games.js';
import {newOnlineClassic} from '../../dist/classic-online.js';
import {applyTurn,nextLeg} from '../../dist/engine.js';
import {applySonnyTurn,newSonnyMatch} from '../../dist/sonny-games.js';
import {vaultDeadline,applyVaultTurn} from '../../dist/vault-rules.js';
import {partyIds,seaPublicMatch,resetSeaFleets,seaCell} from '../../dist/party-rules.js';
import {newRematch} from '../../dist/rematch.js';
const ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
const MAX_AGE = 8 * 60 * 60 * 1000;
const FOUR_SYMBOLS = ['○', '×', '△', '□'];

const cors = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Headers': 'Content-Type,X-Club-Token',
  'Access-Control-Allow-Methods': 'GET,POST,OPTIONS',
  'Cache-Control': 'no-store'
};

function response(value, status = 200) {
  return Response.json(value, { status, headers: cors });
}

function code() {
  const bytes = crypto.getRandomValues(new Uint8Array(6));
  return Array.from(bytes, value => ALPHABET[value % ALPHABET.length]).join('');
}

function cleanMatch(value, allowFinished = true) {
  const state = value?.state;
  const phases = allowFinished ? (classicOnlineIds.includes(state?.game)?['playing','leg','won']:['playing','won']) : ['playing'];
  if (!value || typeof value !== 'object' || !Array.isArray(value.undo) || state?.version !== 2 ||
      !onlineGameIds.includes(state.game) || !Array.isArray(state.players) || state.players.length < 2 ||
      state.players.length > 4 || !phases.includes(state.phase) || !Array.isArray(state.history) ||
      new TextEncoder().encode(JSON.stringify(value)).length > 2_000_000) {
    throw new Error('Ongeldige online partij (kies een ondersteund spel met 2 tot 4 spelers).');
  }
  if (state.game === 'killer' && (!['assigning', 'playing'].includes(state.killerStage) ||
      !Number.isInteger(state.starter) || state.starter < 0 || state.starter >= state.players.length ||
      state.players.some(player => !Number.isInteger(player.killerLetters) || player.killerLetters < 0 || player.killerLetters > 6))) throw new Error('Ongeldige Killer-partij.');
  return structuredClone(value);
}

const symbolField = state => state.game === 'fourinarow' ? 'fourSymbol' : 'sonnySymbol';

function same(a, b) { return JSON.stringify(a) === JSON.stringify(b); }
const playerRole = (room, key) => typeof key === 'string' && key ? room.keys.indexOf(key) : -1;

async function registry(env, path, value = {}, request = null) {
  if (!env.CLUB_CODE || !env.ADMIN_SETUP_CODE) return path === '/authorize' ? { approved: true, name: value.name || '' } : null;
  const headers = { 'Content-Type': 'application/json', 'X-Client-IP': request?.headers.get('CF-Connecting-IP') || 'unknown' };
  const result = await env.CLUB.get(env.CLUB.idFromName('global')).fetch(`https://club.internal${path}`, {
    method: 'POST', headers, body: JSON.stringify(value)
  });
  const data = await result.json();
  if (!result.ok) return { error: data.error || 'Clubtoegang geweigerd.', status: result.status };
  return data;
}

async function approvedMember(env, accessToken, request, name = '') {
  const result = await registry(env, '/authorize', { accessToken, name }, request);
  return result?.approved ? result : null;
}

export default {
  async fetch(request, env) {
    if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: cors });
    const url = new URL(request.url);
    if (url.pathname === '/health') return response({ ok: true, service: '180-hitters-online' });
    if (url.pathname.startsWith('/club/') && request.method === 'POST') {
      const allowed = new Set(['/club/register', '/club/status', '/club/players', '/club/invite', '/club/invitations', '/club/invite/dismiss', '/club/admin/activate', '/club/admin/list', '/club/admin/action', '/club/devices/register', '/club/devices/list', '/club/devices/code', '/club/devices/claim', '/club/devices/revoke']);
      if (!allowed.has(url.pathname)) return response({ error: 'Onbekend clubverzoek.' }, 404);
      const result = await registry(env, url.pathname.slice(5), await request.json(), request);
      return result?.error ? response({ error: result.error }, result.status) : response(result || { error: 'Clubregistratie is niet ingesteld.' }, result ? 200 : 503);
    }
    if (url.pathname === '/' && request.method === 'GET') {
      const roomCode = String(url.searchParams.get('dartbaan') || '').toUpperCase();
      if (!/^[A-Z2-9]{6}$/.test(roomCode)) return response({ error: 'Ongeldige of ontbrekende dartbaancode.' }, 400);
      const html = `<!doctype html><html lang="nl"><meta name="viewport" content="width=device-width,initial-scale=1"><title>180 Hitters uitnodiging</title><style>body{margin:0;background:#101c23;color:#f4f7f2;font:18px system-ui;display:grid;min-height:100vh;place-items:center}.card{max-width:440px;margin:20px;padding:28px;border:1px solid #587064;border-radius:18px;background:#172a32;text-align:center}a{display:block;margin:22px 0;padding:14px;border-radius:12px;background:#80bd57;color:#102014;font-weight:800;text-decoration:none}.code{font-size:34px;letter-spacing:.14em;color:#f6bd60;font-weight:900}</style><div class="card"><h1>180 Hitters</h1><p>Je bent uitgenodigd voor een online dartbaan.</p><p class="code">${roomCode}</p><a href="hitters180://join?dartbaan=${roomCode}">Open in 180 Hitters</a><p>Werkt de knop niet? Open 180 Hitters, kies <b>Online darten → Deelnemen</b> en gebruik de ontvangen uitnodigingslink.</p></div></html>`;
      return new Response(html, { headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' } });
    }
    if (url.pathname === '/lobby' && request.method === 'GET') {
      if (!await approvedMember(env, request.headers.get('X-Club-Token'), request)) return response({ error: 'Registreer of wacht op goedkeuring voordat je online dart.' }, 403);
      return env.LOBBY.get(env.LOBBY.idFromName('global')).fetch(request);
    }
    if (url.pathname === '/rooms' && request.method === 'POST') {
      const incoming = await request.json();
      const member = await approvedMember(env, incoming.accessToken, request, incoming.name);
      if (!member) return response({ error: 'Alleen goedgekeurde clubspelers kunnen een dartbaan aanmaken.' }, 403);
      incoming.name = member.name; incoming.memberId = member.id || null;
      if (incoming.match?.state?.players?.[0]) incoming.match.state.players[0].name = member.name;
      let roomCode = code();
      const id = env.ROOMS.idFromName(roomCode);
      return env.ROOMS.get(id).fetch(new Request(`${url.origin}/create?code=${roomCode}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(incoming)
      }));
    }
    const match = url.pathname.match(/^\/rooms\/([A-Z2-9]{6})(\/(join|leave|starter|draft|state|socket|close|reveal|rematch|next-leg|finish))?$/i);
    if (!match) return response({ error: 'Onbekend verzoek.' }, 404);
    const roomCode = match[1].toUpperCase();
    const id = env.ROOMS.idFromName(roomCode);
    const target = new URL(request.url); target.pathname = match[2] || '/room';
    if (request.method === 'POST' && match[3] === 'join') {
      const incoming = await request.json();
      const member = await approvedMember(env, incoming.accessToken, request, incoming.name);
      if (!member) return response({ error: 'Alleen goedgekeurde clubspelers kunnen deelnemen.' }, 403);
      incoming.name = member.name; incoming.memberId = member.id || null;
      return env.ROOMS.get(id).fetch(new Request(target, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(incoming) }));
    }
    return env.ROOMS.get(id).fetch(new Request(target, request));
  }
};

export class DartRoom {
  constructor(state, env) { this.state = state; this.env = env; }

  async load() { return await this.state.storage.get('room'); }
  async save(room) {
    room.updated = Date.now();
    await this.state.storage.put('room', room);
    const deadline=room.started?vaultDeadline(room.match.state):null;
    await this.state.storage.setAlarm(deadline===null?room.updated+MAX_AGE:Math.min(deadline,room.updated+MAX_AGE));
  }
  public(room, role = -1) {
    return { code: room.code, revision: room.revision, match: seaPublicMatch(room.match, role),
      joined: room.keys.filter(Boolean).length, capacity: room.keys.length, updated: room.updated,
      public: room.public !== false, starter: Number.isInteger(room.starter) ? room.starter : null,
      starterPending: !room.started && room.keys.every(Boolean), draft: room.draft || null,serverNow:Date.now() };
  }
  async updateLobby(room, remove = false) {
    const lobby = this.env.LOBBY.get(this.env.LOBBY.idFromName('global'));
    await lobby.fetch('https://lobby.internal/', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: remove ? 'remove' : 'upsert', code: room.code,
        host: room.match?.state?.players?.[0]?.name || 'Onbekend', joined: room.keys.filter(Boolean).length,
        capacity: room.keys.length, game: room.match.state.game, updated: room.updated, public: room.public !== false }) });
  }
  async broadcast(room) {
    for (const socket of this.state.getWebSockets()) {
      try { socket.send(JSON.stringify(this.public(room, room.keys.indexOf(this.state.getTags(socket)[0])))); } catch { try { socket.close(1011, 'Opnieuw verbinden'); } catch {} }
    }
  }

  async fetch(request) {
    try {
      const url = new URL(request.url);
      if (request.method === 'POST' && url.pathname === '/create') {
        if (await this.load()) return response({ error: 'Dartbaancode bestaat al.' }, 409);
        const incoming = await request.json();
        const name = String(incoming.name || '').trim().slice(0, 24);
        if (!name) throw new Error('Vul jouw naam in.');
        const match = cleanMatch(incoming.match, false);
        if(classicOnlineIds.includes(match.state.game)){const previous=match.state;match.state=newOnlineClassic(previous.players.map(p=>p.name),{...previous,starter:0});match.undo=[];}
        if (match.state.game === 'seabattle') resetSeaFleets(match.state);
        if (match.state.history.length || match.state.game === 'killer' && (match.state.killerStage !== 'assigning' || match.state.players.some(player => player.killerNumber !== null))) throw new Error('Maak een nieuwe partij voor deze dartbaan.');
        if(match.state.game==='lastorders'){const previous=match.state;match.state=newSonnyMatch(previous.players.map(p=>p.name),'lastorders',0,{ordersMode:previous.ordersMode});match.undo=[];}
        if(match.state.game==='vaultcracker'){
          const previous=match.state;
          match.state=newSonnyMatch(previous.players.map(p=>p.name),'vaultcracker',0,{vaultMode:previous.vaultMode,vaultLevel:previous.vaultLevel,vaultMinutes:previous.vaultMinutes});
          match.state.vaultOnline=true;match.state.vaultTurnStartedAt=null;match.state.vaultClockStartedAt=null;match.undo=[];
        }
        match.state.players[0].name = name;
        const field = symbolField(match.state);
        match.state.players[0][field] = FOUR_SYMBOLS.includes(incoming.symbol) ? incoming.symbol :
          FOUR_SYMBOLS.includes(match.state.players[0][field]) ? match.state.players[0][field] : FOUR_SYMBOLS[0];
        for (let index = 1; index < match.state.players.length; index++) match.state.players[index].name = `Wachten op speler ${index + 1}`;
        const keys = [crypto.randomUUID(), ...Array(match.state.players.length - 1).fill(null)];
        const room = { code: url.searchParams.get('code'), keys, match, revision: 1,
          updated: Date.now(), public: incoming.public !== false, started: false, starter: null, draft: null,
          memberIds: [incoming.memberId || null, ...Array(keys.length - 1).fill(null)] };
        await this.save(room);
        await this.updateLobby(room);
        return response({ ...this.public(room, 0), key: keys[0], role: 0 }, 201);
      }

      const room = await this.load();
      if (!room || Date.now() - room.updated > MAX_AGE) return response({ error: 'Dartbaan is verlopen of bestaat niet.' }, 404);
      const key = url.searchParams.get('key');

      if (request.method === 'GET' && url.pathname === '/room') {
        if (playerRole(room, key) < 0) return response({ error: 'Partijcode of sleutel is ongeldig.' }, 404);
        return response(this.public(room, room.keys.indexOf(key)));
      }
      if (request.method === 'GET' && url.pathname === '/socket') {
        if (playerRole(room, key) < 0) return response({ error: 'Partijcode of sleutel is ongeldig.' }, 404);
        const pair = new WebSocketPair();
        const [client, server] = Object.values(pair);
        this.state.acceptWebSocket(server, [key]);
        server.send(JSON.stringify(this.public(room, room.keys.indexOf(key))));
        return new Response(null, { status: 101, webSocket: client, headers: cors });
      }
      if (request.method === 'POST' && url.pathname === '/join') {
        const incoming = await request.json();
        return await this.state.blockConcurrencyWhile(async () => {
        const room = await this.load();
        if (!room) return response({error: 'De dartbaan bestaat niet meer.'}, 404);
        if (incoming.memberId && room.memberIds?.includes(incoming.memberId)) return response({error: 'Je spelersprofiel doet al mee op een ander apparaat. Gebruik dat apparaat om verder te spelen.'}, 409);
        const name = String(incoming.name || '').trim().slice(0, 24);
        if (!name) throw new Error('Vul jouw naam in.');
        if (room.match.state.game !== 'fourinarow' && !incoming.supportedGames?.includes(room.match.state.game)) return response({ error: 'Werk 180 Hitters bij om dit spel online te spelen.' }, 409);
        const role = room.keys.indexOf(null);
        if (role < 0) return response({ error: 'Deze dartbaan is al vol.' }, 409);
        const field = symbolField(room.match.state);
        const occupied = room.match.state.players.filter((player, index) => room.keys[index]).map(player => player[field]);
        const symbol = FOUR_SYMBOLS.includes(incoming.symbol) ? incoming.symbol : FOUR_SYMBOLS.find(value => !occupied.includes(value));
        if (!symbol || occupied.includes(symbol)) return response({ error: 'Dit symbool is al gekozen. Kies een ander symbool.' }, 409);
        room.keys[role] = crypto.randomUUID();
        room.memberIds ||= Array(room.keys.length).fill(null); room.memberIds[role] = incoming.memberId || null;
        room.match.state.players[role].name = name;
        room.match.state.players[role][field] = symbol;
        room.revision++;
        await this.save(room); await this.updateLobby(room); await this.broadcast(room);
        return response({ ...this.public(room, role), key: room.keys[role], role });
        });
      }
      if (request.method === 'POST' && url.pathname === '/starter') {
        const incoming = await request.json();
        if (playerRole(room, incoming.key) < 0) return response({ error: 'Partijcode of sleutel is ongeldig.' }, 404);
        if (room.started) return response({ error: 'De startspeler is al gekozen.' }, 409);
        if (!room.keys.every(Boolean)) return response({ error: 'Wacht tot alle spelers aanwezig zijn.' }, 409);
        const starter = incoming.starter;
        if (!Number.isInteger(starter) || starter < 0 || starter >= room.keys.length) throw new Error('Kies een geldige speler.');
        if (room.match.state.history.length) throw new Error('De partij is al begonnen.');
        room.starter = starter;
        room.match.state.active = starter;
        room.match.state.starter = starter;
        if(room.match.state.game==='lastorders')initOrders(room.match.state,{ordersMode:room.match.state.ordersMode,ordersSeed:room.match.state.ordersSeed});
        if(room.match.state.game==='vaultcracker'){
          const now=Date.now();room.match.state.startedAt=now;room.match.state.vaultTurnStartedAt=now;room.match.state.vaultClockStartedAt=now;
        }
        room.started = true;
        room.draft = null;
        room.revision++;
        await this.save(room); await this.updateLobby(room); await this.broadcast(room);
        return response(this.public(room, playerRole(room, incoming.key)));
      }
      if (request.method === 'POST' && url.pathname === '/rematch') {
        const incoming = await request.json();
        // Two players may choose a starter at once. Only the first request can
        // replace this finished game; keep the lane and its participant keys.
        return await this.state.blockConcurrencyWhile(async () => {
          const current = await this.load(), role = current ? playerRole(current, incoming.key) : -1;
          if (role < 0) return response({ error: 'Partijcode of sleutel is ongeldig.' }, 404);
          if (incoming.revision !== current.revision) return response({ error: 'De partij is intussen gewijzigd. Open de actuele partij.' }, 409);
          if (current.match.state.phase !== 'won' || !current.keys.every(Boolean)) return response({ error: 'Rond eerst de partij af met alle spelers aanwezig.' }, 409);
          current.match = { state: newRematch(current.match.state, incoming.starter), undo: [] };
          if(classicOnlineIds.includes(current.match.state.game))current.match.state.onlineClassic=true;
          if(current.match.state.game==='vaultcracker')current.match.state.vaultOnline=true;
          current.starter = incoming.starter; current.started = true;
          current.draft = null; current.seaReveals = {}; current.revision++;
          await this.save(current); await this.updateLobby(current); await this.broadcast(current);
          return response(this.public(current, role));
        });
      }
      if(request.method==='POST'&&['/next-leg','/finish'].includes(url.pathname)){
        const incoming=await request.json();
        return await this.state.blockConcurrencyWhile(async()=>{
          const current=await this.load(),role=current?playerRole(current,incoming.key):-1;
          if(role<0)return response({error:'Partijcode of sleutel is ongeldig.'},404);
          const state=current.match.state;
          if(incoming.revision!==current.revision||incoming.startedAt!==state.startedAt||incoming.leg!==state.leg)return response(this.public(current,role),409);
          if(!classicOnlineIds.includes(state.game)||!current.started||!current.keys.every(Boolean)||state.phase!=='leg')throw Error('Rond eerst de huidige leg af met alle spelers aanwezig.');
          let next;
          if(url.pathname==='/next-leg')next=nextLeg(state);
          else{if(state.matchMode!=='off')throw Error('Deze partij eindigt automatisch na het gekozen aantal legs of sets.');next={...structuredClone(state),phase:'won',winner:null,completedAt:Date.now()};}
          current.match={state:next,undo:[]};current.draft=null;current.revision++;
          await this.save(current);await this.updateLobby(current);await this.broadcast(current);return response(this.public(current,role));
        });
      }
      if (request.method === 'POST' && url.pathname === '/reveal') {
        const incoming = await request.json(), role = playerRole(room, incoming.key), state = room.match.state;
        if (role < 0) return response({ error: 'Ongeldige sleutel.' }, 404);
        if (!room.started || state.game !== 'seabattle' || state.phase !== 'playing' || state.active !== role) return response({ error: 'Wacht op jouw beurt.' }, 403);
        if (incoming.turns !== state.turns || !Number.isInteger(incoming.number) || incoming.number < 1 || incoming.number > 20 || !Number.isInteger(incoming.slot) || incoming.slot < 0 || incoming.slot > 2) throw Error('Ongeldige zeeslagpijl.');
        // Retry the same physical dart without permitting a fourth scouting shot.
        room.seaReveals ||= {};
        const previous = room.seaReveals[incoming.slot];
        if (previous && previous.number !== incoming.number) throw Error('Deze pijl is al vastgelegd. Wis de pijl voordat je een andere invoert.');
        const seaShips = state.players.map((p, index) => index === role ? null : p.seaFleet[incoming.number - 1]);
        room.seaReveals[incoming.slot] = { number: incoming.number, seaShips };
        await this.save(room);
        return response({ seaShips });
      }
      if (request.method === 'POST' && url.pathname === '/draft') {
        const incoming = await request.json();
        const apply=async()=>{
        const room=await this.load();if(!room)return response({error:'De dartbaan bestaat niet meer.'},404);
        const role = playerRole(room, incoming.key);
        if (role < 0) return response({ error: 'Partijcode of sleutel is ongeldig.' }, 404);
        if(await this.expireVault(room))return response(this.public(room,role),409);
        if (!room.started || !room.keys.every(Boolean)) return response({ error: 'De partij is nog niet gestart.' }, 409);
        if (room.match.state.phase !== 'playing') return response({ error: 'De partij is afgelopen.' }, 409);
        if (room.match.state.active !== role) return response({ error: 'De tegenstander is aan de beurt.' }, 403);
        if(classicOnlineIds.includes(room.match.state.game)&&incoming.revision!==room.revision)return response(this.public(room,role),409);
        const seq = incoming.seq, hits = incoming.hits;
        const entry=incoming.entry??'';
        if(typeof entry!=='string'||entry.length>3||!/^[0-9]*$/.test(entry)||entry&&(room.match.state.game!=='x01'||hits?.length))throw Error('Ongeldige live beurtscore.');
        if (!Number.isSafeInteger(seq) || seq < 0 || !Array.isArray(hits) || hits.length > 3) throw new Error('Ongeldige live worp.');
        const cleanHits = hits.map((hit, index) => {
          const number = hit?.number, mult = hit?.mult, cell = hit?.cell ?? null;
          if (!Number.isInteger(number) || ![0, ...Array.from({ length: 20 }, (_, index) => index + 1), 25].includes(number) ||
              ![1, 2, 3].includes(mult) || (number === 25 && mult === 3) || (number===0&&mult!==1) ||
              !(cell === null || Number.isInteger(cell) && cell >= 0 && cell < 25)) throw new Error('Ongeldige pijl in live worp.');
          let seaShips;
          if (room.match.state.game === 'seabattle' && number >= 1 && number <= 20) {
            seaShips = room.match.state.players.map((p, i) => i === role ? null : p.seaFleet[number - 1]);
            if (!same(seaShips, hit.seaShips) || room.seaReveals?.[index]?.number !== number) throw Error('De zeeslagpijl is nog niet bevestigd.');
          }
          return { number, mult, cell: cell ?? null, label: String(hit.label || '').slice(0, 20), ...(seaShips ? { seaShips } : {}) };
        });
        if (room.draft?.role === role && seq <= room.draft.seq) return response(this.public(room, role));
        if (room.match.state.game === 'seabattle') for (const slot of Object.keys(room.seaReveals || {})) if (Number(slot) >= hits.length) delete room.seaReveals[slot];
        room.draft = { role, seq, hits: cleanHits, ...(room.match.state.game==='x01'?{entry}:{}) };
        await this.save(room); await this.broadcast(room);
        return response(this.public(room, role));
        };
        return await (classicOnlineIds.includes(room.match.state.game)?this.state.blockConcurrencyWhile(apply):apply());
      }
      if (request.method === 'POST' && url.pathname === '/leave') {
        const incoming = await request.json();
        const role = playerRole(room, incoming.key);
        if (role < 0) return response({ error: 'Partijcode of sleutel is ongeldig.' }, 404);
        if (role === 0) return await this.close(room);
        room.keys[role] = null;
        if (room.memberIds) room.memberIds[role] = null;
        room.match.state.players[role].name = `Wachten op speler ${role + 1}`;
        room.revision++;
        await this.save(room); await this.updateLobby(room); await this.broadcast(room);
        return response({ ok: true, left: true });
      }
      if (request.method === 'POST' && url.pathname === '/state') {
        const incoming = await request.json();
        const apply=async()=>{
        const room=await this.load();if(!room)return response({error:'De dartbaan bestaat niet meer.'},404);
        const role = playerRole(room, incoming.key);
        if (role < 0) return response({ error: 'Partijcode of sleutel is ongeldig.' }, 404);
        if(await this.expireVault(room))return response(this.public(room,role),409);
        if (!room.started || !room.keys.every(Boolean)) return response({ error: 'Wacht tot alle spelers aanwezig zijn en de startspeler is gekozen.' }, 409);
        if (incoming.revision !== room.revision) return response(this.public(room, role), 409);
        const next = cleanMatch(incoming.match), old = room.match.state, state = next.state;
        if(classicOnlineIds.includes(old.game)&&old.phase!=='playing')return response({error:'De leg is al afgelopen. Kies de volgende leg.'},409);
        if (old.active !== role) return response({ error: 'De tegenstander is aan de beurt.' }, 403);
        if (state.game !== old.game || state.players.length !== old.players.length) throw new Error('Spel en spelersaantal mogen tijdens de partij niet wijzigen.');
        if (state.history.length !== old.history.length + 1 || !same(state.history.slice(0, -1), old.history) ||
            (classicOnlineIds.includes(old.game)?state.history.at(-1)?.name!==old.players[role].name:state.history.at(-1)?.player!==role) || !same(state.fourBoard, old.fourBoard) ||
            !same(state.players.map(player => player.name), old.players.map(player => player.name))) {
          throw new Error('Alleen één nieuwe eigen beurt mag worden verzonden.');
        }
        if(classicOnlineIds.includes(old.game)){
          const expected=applyTurn(old,state.history.at(-1)?.input||{});
          if(expected.phase==='won'&&Number.isSafeInteger(state.completedAt)&&state.completedAt>0)expected.completedAt=state.completedAt;
          if(!same(expected,state))throw Error('De beurt komt niet overeen met de spelregels.');
          next.state=expected;next.undo=[];
        }else if (old.game === 'killer' || old.game==='vaultcracker' || old.game==='lastorders' || partyIds.includes(old.game)) {
          const input=state.history.at(-1)?.input||{};
          const expected = applySonnyTurn(old,old.game==='vaultcracker'?{...input,clockAt:Date.now()}:input);
          if (old.game!=='vaultcracker'&&expected.phase === 'won' && Number.isSafeInteger(state.completedAt) && state.completedAt > 0) expected.completedAt = state.completedAt;
          if (old.game === 'seabattle') {
            for (const [slot, hit] of state.history.at(-1).input.hits.entries()) {
              if (seaCell(hit) < 0) continue;
              const actual = old.players.map((p, i) => i === role ? null : p.seaFleet[seaCell(hit)]);
              if (!same(actual, hit.seaShips) || room.seaReveals?.[slot]?.number !== hit.number) throw Error('De zeeslagpijl komt niet overeen met de uitkomst.');
            }
          }
          // Vault input is replayed with the server clock. Never accept a
          // client's elapsed time, winner, future clock or claimed codes.
          if (old.game!=='vaultcracker'&&!same(seaPublicMatch({ state: expected, undo: [] }, role, false).state, state)) throw new Error('De beurt komt niet overeen met de spelregels.');
          next.state = expected; next.undo = [];
        } else {
          const expectedActive = (role + 1) % room.keys.length;
          if (state.phase === 'playing' && state.active !== expectedActive) throw new Error('Na de beurt moet de volgende speler aan de beurt zijn.');
          if (state.phase === 'won' && (![role, null].includes(state.winner) || state.active !== role)) throw new Error('De winnaar en actieve speler komen niet overeen.');
        }
        room.match = next; room.draft = null; room.seaReveals = {}; room.revision++;
        await this.save(room); await this.updateLobby(room); await this.broadcast(room);
        return response(this.public(room, role));
        };
        return await (classicOnlineIds.includes(room.match.state.game)?this.state.blockConcurrencyWhile(apply):apply());
      }
      if (request.method === 'POST' && url.pathname === '/close') {
        const incoming = await request.json();
        if (incoming.key !== room.keys[0]) return response({ error: 'Alleen de maker kan de dartbaan leegmaken.' }, 403);
        return await this.close(room);
      }
      return response({ error: 'Onbekend verzoek.' }, 404);
    } catch (error) {
      return response({ error: error?.message || 'Ongeldige invoer.' }, 400);
    }
  }

  async close(room) {
    const message = JSON.stringify({ closed: true, code: room.code, error: 'De maker heeft deze dartbaan gesloten.' });
    for (const socket of this.state.getWebSockets()) {
      try { socket.send(message); socket.close(1000, 'Dartbaan gesloten'); } catch {}
    }
    await this.updateLobby(room, true);
    await this.state.storage.deleteAll();
    return response({ ok: true, closed: true });
  }

  async expireVault(room){
    const deadline=room.started?vaultDeadline(room.match.state):null;
    if(deadline===null||Date.now()<deadline)return false;
    return await this.state.blockConcurrencyWhile(async()=>{
      const current=await this.load();if(!current)return false;
      Object.assign(room,current);
      const latestDeadline=current.started?vaultDeadline(current.match.state):null;
      if(latestDeadline===null||Date.now()<latestDeadline)return false;
      const hits=current.draft?.role===current.match.state.active?current.draft.hits:[];
      current.match={state:applyVaultTurn(current.match.state,{hits,timeout:true,clockAt:Date.now()}),undo:[]};current.draft=null;current.revision++;
      await this.save(current);Object.assign(room,current);await this.broadcast(current);return true;
    });
  }
  async alarm() {
    const room=await this.load();if(!room)return;
    if(await this.expireVault(room))return;
    if(room.started&&vaultDeadline(room.match.state)!==null){await this.save(room);return;}
    await this.updateLobby(room,true);await this.state.storage.deleteAll();
  }
  async webSocketMessage() {}
  async webSocketClose(socket) { try { socket.close(1000, 'Gesloten'); } catch {} }
  async webSocketError(socket) { try { socket.close(1011, 'Verbindingsfout'); } catch {} }
}

export class Lobby {
  constructor(state) { this.state = state; }

  async fetch(request) {
    const rooms = await this.state.storage.get('rooms') || {};
    const now = Date.now();
    for (const [roomCode, room] of Object.entries(rooms)) {
      if (!room || now - room.updated > MAX_AGE) delete rooms[roomCode];
    }
    if (request.method === 'POST') {
      const incoming = await request.json();
      if (!/^[A-Z2-9]{6}$/.test(incoming.code || '')) return response({ error: 'Ongeldige dartbaan.' }, 400);
      if (incoming.action === 'remove' || incoming.public === false) delete rooms[incoming.code];
      else rooms[incoming.code] = { code: incoming.code, host: String(incoming.host || 'Onbekend').slice(0, 24),
        joined: Number(incoming.joined) || 0, capacity: Number(incoming.capacity) || 2, game: onlineGameIds.includes(incoming.game) ? incoming.game : 'fourinarow', updated: now };
      await this.state.storage.put('rooms', rooms);
      return response({ ok: true });
    }
    if (request.method !== 'GET') return response({ error: 'Onbekend verzoek.' }, 404);
    await this.state.storage.put('rooms', rooms);
    return response({ rooms: Object.values(rooms).filter(room => room.joined < room.capacity)
      .sort((a, b) => b.updated - a.updated) });
  }
}

export class ClubRegistry {
  constructor(state, env) { this.state = state; this.env = env; }

  async members() { return await this.state.storage.get('members') || []; }
  cleanName(value) {
    const name = String(value || '').trim().replace(/\s+/g, ' ');
    if (name.length < 2 || name.length > 24 || /[\u0000-\u001f<>]/.test(name)) throw new Error('Gebruik een naam van 2 tot 24 tekens.');
    return name;
  }
  publicMember(member) {
    return { id: member.id, name: member.name, status: member.status, isAdmin: !!member.isAdmin,
      createdAt: member.createdAt, updatedAt: member.updatedAt };
  }
  async save(members) { await this.state.storage.put('members', members); }
  fetch(request) { return this.state.blockConcurrencyWhile(() => this.handle(request)); }
  async handle(request) {
    try {
      if (request.method !== 'POST') return response({ error: 'Onbekend clubverzoek.' }, 404);
      const url = new URL(request.url), incoming = await request.json(), now = Date.now();
      const members = await this.members();
      if (url.pathname === '/register') {
        if (String(incoming.clubCode || '') !== String(this.env.CLUB_CODE || '')) return response({ error: 'De clubcode is niet juist.' }, 403);
        const ip = request.headers.get('X-Client-IP') || 'unknown', day = Math.floor(now / 86400000), rateKey = `rate:${ip}`;
        const rate = await this.state.storage.get(rateKey) || { day, count: 0 };
        if (rate.day !== day) Object.assign(rate, { day, count: 0 });
        if (++rate.count > 3) return response({ error: 'Vanaf dit netwerk zijn vandaag te veel aanvragen gedaan.' }, 429);
        await this.state.storage.put(rateKey, rate);
        const name = this.cleanName(incoming.name);
        if (members.some(member => member.name.localeCompare(name, 'nl', { sensitivity: 'base' }) === 0 && member.status !== 'rejected')) return response({ error: 'Deze spelersnaam is al geregistreerd of wacht op goedkeuring.' }, 409);
        if (members.filter(member => member.status === 'pending').length >= 20) return response({ error: 'Er wachten te veel aanvragen. Probeer het later opnieuw.' }, 429);
        const member = { id: crypto.randomUUID(), name, status: 'pending', requestToken: `${crypto.randomUUID()}${crypto.randomUUID()}`,
          accessToken: null, isAdmin: false, createdAt: now, updatedAt: now };
        members.push(member); await this.save(members);
        return response({ member: this.publicMember(member), requestToken: member.requestToken }, 201);
      }
      if (url.pathname === '/status') {
        const token = String(incoming.requestToken || incoming.accessToken || '');
        const member = token && members.find(item => item.requestToken === token || item.accessToken === token || item.devices?.some(device => device.token === token));
        if (!member) return response({ error: 'Registratie niet gevonden.' }, 404);
        return response({ member: this.publicMember(member), accessToken: member.status === 'approved' ? (memberAuth(members, token)?.device?.token || member.accessToken) : null });
      }
      if (url.pathname === '/authorize') {
        const auth = memberAuth(members, incoming.accessToken), member = auth?.member;
        return member ? response({ approved: true, id: member.id, name: member.name, isAdmin: !!member.isAdmin }) : response({ approved: false }, 403);
      }
      const auth = memberAuth(members, incoming.accessToken), current = auth?.member;
      const deviceResult = await deviceRequest({path: url.pathname, incoming, members, auth, storage: this.state.storage, now,
        ip: request.headers.get('X-Client-IP') || 'unknown', save: value => this.save(value), response, publicMember: member => this.publicMember(member)});
      if (deviceResult) return deviceResult;
      if (url.pathname === '/players') {
        if (!current) return response({ error: 'Clubtoegang geweigerd.' }, 403);
        return response({ players: members.filter(item => item.status === 'approved' && item.id !== current.id)
          .map(item => ({ id: item.id, name: item.name, devices: (item.devices || []).map(device => publicDevice(device, now)) })).sort((a, b) => a.name.localeCompare(b.name, 'nl')) });
      }
      if (url.pathname === '/invite') {
        if (!current) return response({ error: 'Clubtoegang geweigerd.' }, 403);
        const recipient = members.find(item => item.id === incoming.recipientId && item.status === 'approved');
        const roomCode = String(incoming.code || '').trim().toUpperCase();
        if (!recipient || recipient.id === current.id) return response({ error: 'Kies een geldige clubspeler.' }, 400);
        if (!/^[A-Z2-9]{6}$/.test(roomCode)) return response({ error: 'De dartbaancode is ongeldig.' }, 400);
        const deviceId = String(incoming.deviceId || '');
        const device = deviceId && recipient.devices?.find(item => item.id === deviceId);
        if (deviceId && !device) return response({error: 'Dit apparaat is niet meer gekoppeld. Vernieuw de apparatenlijst.'}, 409);
        const key = `invites:${recipient.id}`, existing = await this.state.storage.get(key) || [];
        const active = existing.filter(invite => now - invite.createdAt < MAX_AGE && !(invite.code === roomCode && (invite.deviceId || '') === deviceId));
        const invite = { id: crypto.randomUUID(), fromId: current.id, fromName: current.name, code: roomCode, createdAt: now, ...(device ? {deviceId, deviceName: device.name, deviceKind: device.kind} : {}) };
        active.push(invite); await this.state.storage.put(key, active.slice(-20));
        return response({ ok: true, invite });
      }
      if (url.pathname === '/invitations') {
        if (!current) return response({ error: 'Clubtoegang geweigerd.' }, 403);
        const key = `invites:${current.id}`, existing = await this.state.storage.get(key) || [];
        const active = existing.filter(invite => now - invite.createdAt < MAX_AGE);
        if (active.length !== existing.length) await this.state.storage.put(key, active);
        // Native background checks must not mark a closed app as online.
        if (auth.device && incoming.foreground === true && now - auth.device.lastSeen >= 60000) {auth.device.lastSeen = now; await this.save(members);}
        return response({ invitations: active.filter(invite => invitationFor(invite, auth)).sort((a, b) => b.createdAt - a.createdAt) });
      }
      if (url.pathname === '/invite/dismiss') {
        if (!current) return response({ error: 'Clubtoegang geweigerd.' }, 403);
        const key = `invites:${current.id}`, existing = await this.state.storage.get(key) || [];
        await this.state.storage.put(key, existing.filter(invite => invite.id !== incoming.id || !invitationFor(invite, auth)));
        return response({ ok: true });
      }
      if (url.pathname === '/admin/activate') {
        if (String(incoming.adminCode || '') !== String(this.env.ADMIN_SETUP_CODE || '')) return response({ error: 'De beheerderscode is niet juist.' }, 403);
        let adminToken = await this.state.storage.get('adminToken');
        if (!adminToken) { adminToken = `${crypto.randomUUID()}${crypto.randomUUID()}`; await this.state.storage.put('adminToken', adminToken); }
        let member = members.find(item => item.isAdmin);
        if (!member) {
          const name = this.cleanName(incoming.name || 'Axelman8');
          member = { id: crypto.randomUUID(), name, status: 'approved', requestToken: null,
            accessToken: `${crypto.randomUUID()}${crypto.randomUUID()}`, isAdmin: true, createdAt: now, updatedAt: now };
          members.push(member); await this.save(members);
        }
        return response({ adminToken, accessToken: member.accessToken, member: this.publicMember(member) });
      }
      const adminToken = await this.state.storage.get('adminToken');
      if (!adminToken || incoming.adminToken !== adminToken) return response({ error: 'Beheerderstoegang geweigerd.' }, 403);
      if (url.pathname === '/admin/list') return response({ members: members.map(member => this.publicMember(member)), pending: members.filter(member => member.status === 'pending').length });
      if (url.pathname === '/admin/action') {
        const index = members.findIndex(member => member.id === incoming.id);
        if (index < 0) return response({ error: 'Gebruiker niet gevonden.' }, 404);
        const action = incoming.action, member = members[index];
        if (member.isAdmin && ['block', 'reject', 'delete'].includes(action)) return response({ error: 'Het beheerdersaccount kan niet worden verwijderd.' }, 409);
        if (action === 'delete') members.splice(index, 1);
        else if (['approve', 'reject', 'block'].includes(action)) {
          const approved = members.filter(item => item.status === 'approved').length;
          if (action === 'approve' && approved >= 30) return response({ error: 'De clublimiet van 30 gebruikers is bereikt.' }, 409);
          member.status = action === 'approve' ? 'approved' : action === 'reject' ? 'rejected' : 'blocked';
          if (action === 'approve' && !member.accessToken) member.accessToken = `${crypto.randomUUID()}${crypto.randomUUID()}`;
          member.updatedAt = now;
        } else return response({ error: 'Onbekende beheeractie.' }, 400);
        await this.save(members);
        return response({ members: members.map(item => this.publicMember(item)), pending: members.filter(item => item.status === 'pending').length });
      }
      return response({ error: 'Onbekend clubverzoek.' }, 404);
    } catch (error) {
      return response({ error: error?.message || 'Ongeldige clubgegevens.' }, 400);
    }
  }
}
