const TYPES = new Set(['mobiel', 'tablet', 'nuc', 'computer']);
const PAIR_AGE = 10 * 60 * 1000;
const ONLINE_AGE = 2 * 60 * 1000;
const secret = () => crypto.randomUUID() + crypto.randomUUID();

export function memberAuth(members, token) {
  if (typeof token !== 'string' || !token) return null;
  for (const member of members) {
    if (member.status !== 'approved') continue;
    if (member.accessToken === token) return {member, device: null}; // Existing installations.
    const device = member.devices?.find(item => item.token === token);
    if (device) return {member, device};
  }
  return null;
}

export function publicDevice(device, now = Date.now()) {
  return {id: device.id, name: device.name, kind: device.kind,
    lastSeen: device.lastSeen || 0, online: now - (device.lastSeen || 0) < ONLINE_AGE};
}

export function invitationFor(invite, auth) {
  return !invite.deviceId || invite.deviceId === auth?.device?.id;
}

function details(value) {
  const id = String(value.deviceId || '');
  const name = String(value.name || '').trim().replace(/\s+/g, ' ');
  if (!/^[a-zA-Z0-9-]{16,80}$/.test(id) || !TYPES.has(value.kind) ||
      !name || name.length > 32 || /[\u0000-\u001f<>]/.test(name)) {
    throw Error('Kies een apparaatsoort en een naam van maximaal 32 tekens.');
  }
  return {id, name, kind: value.kind};
}

function addDevice(member, incoming, now) {
  const value = details(incoming);
  member.devices ||= [];
  let device = member.devices.find(item => item.id === value.id);
  if (!device) {
    if (member.devices.length >= 8) throw Error('Er zijn al acht apparaten gekoppeld. Ontkoppel eerst een apparaat.');
    device = {id: value.id, token: secret(), createdAt: now};
    member.devices.push(device);
  }
  Object.assign(device, value, {lastSeen: now});
  return device;
}

// Every call runs inside the registry's concurrency boundary. Pairing codes
// are single use, short lived, and never contain profile or admin credentials.
export async function deviceRequest({path, incoming, members, auth, storage, now, ip, save, response, publicMember}) {
  if (!path.startsWith('/devices/')) return null;
  if (path === '/devices/claim') {
    const rateKey = 'pair-rate:' + ip;
    let rate = await storage.get(rateKey) || {start: now, count: 0};
    if (now - rate.start >= PAIR_AGE) rate = {start: now, count: 0};
    if (rate.count >= 5) return response({error: 'Te veel onjuiste koppelcodes. Probeer het over tien minuten opnieuw.'}, 429);
    const pairs = (await storage.get('pairings') || []).filter(pair => pair.expiresAt > now);
    const code = String(incoming.code || '').toUpperCase().replace(/[\s-]/g, '');
    const pair = /^[A-Z2-9]{8}$/.test(code) && pairs.find(item => item.code === code);
    const member = pair && members.find(item => item.id === pair.memberId && item.status === 'approved');
    if (!member) {
      rate.count++; await storage.put(rateKey, rate);
      return response({error: 'Deze koppelcode is onjuist, verlopen of al gebruikt.'}, 400);
    }
    const device = addDevice(member, incoming, now);
    // Generate a new credential even when a browser reuses a previous id.
    device.token = secret();
    await save(members);
    await storage.put('pairings', pairs.filter(item => item !== pair));
    await storage.put(rateKey, {start: now, count: 0});
    return response({member: publicMember(member), accessToken: device.token, device: publicDevice(device, now)});
  }
  if (!auth) return response({error: 'Meld je aan met een goedgekeurd spelersprofiel.'}, 403);
  const member = auth.member;
  if (path === '/devices/register') {
    if (auth.device && auth.device.id !== incoming.deviceId) return response({error: 'Koppel een ander apparaat met een koppelcode.'}, 403);
    const device = addDevice(member, incoming, now);
    await save(members);
    return response({member: publicMember(member), accessToken: device.token, device: publicDevice(device, now)});
  }
  if (path === '/devices/list') {
    return response({devices: (member.devices || []).map(device => publicDevice(device, now)), currentDeviceId: auth.device?.id || null});
  }
  if (path === '/devices/code') {
    const alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
    const pairs = (await storage.get('pairings') || []).filter(pair => pair.expiresAt > now && pair.memberId !== member.id);
    let code;
    do { code = Array.from(crypto.getRandomValues(new Uint8Array(8)), n => alphabet[n % alphabet.length]).join(''); }
    while (pairs.some(pair => pair.code === code));
    const expiresAt = now + PAIR_AGE;
    pairs.push({code, memberId: member.id, expiresAt});
    await storage.put('pairings', pairs);
    return response({code, expiresAt});
  }
  if (path === '/devices/revoke') {
    const device = member.devices?.find(item => item.id === incoming.deviceId);
    if (!device) return response({error: 'Dit apparaat is al ontkoppeld.'}, 404);
    member.devices = member.devices.filter(item => item !== device);
    await save(members);
    return response({ok: true});
  }
  return response({error: 'Onbekend apparaatverzoek.'}, 404);
}
