import {newMatch} from './engine.js';

// Copy setup choices only: a replay must never inherit scores, drafts, BOT
// decisions, eliminated players or correction history from the finished game.
export function newRematch(previous, starter){
 if(!previous?.players?.length||!['leg','won'].includes(previous.phase))throw Error('Rond eerst de huidige partij of poging af.');
 if(!Number.isInteger(starter)||starter<0||starter>=previous.players.length)throw Error('Kies wie begint.');
 const options={starter,botLevels:previous.players.map(player=>player.bot?player.botLevel||50:0)};
 for(const field of ['game','training121','livesMode','inMode','scoring','matchMode','legsPerSet','bull','maxRounds','golfHoles','golfScoring','shanghaiRounds','vaultMode','vaultLevel','vaultMinutes','ordersMode']){
  if(previous[field]!==undefined)options[field]=previous[field];
 }
 // In these games the engine's starter identifies the first scorer; an
 // opponent throws first as stopper/bull player. Honour the chosen thrower.
 const phased=['scram','bull41'].includes(previous.game);
 if(phased)options.starter=(starter+1)%previous.players.length;
 if(previous.game==='fourinarow'){
  options.previousFourBoard=previous.fourBoard;
  options.fourSymbols=previous.players.map(player=>player.fourSymbol);
 }
 const next=newMatch(previous.players.map(player=>player.name),previous.start,previous.out,previous.target,options);
 if(phased){
  next.active=starter;
  const order=next.players.map((_,index)=>index).filter(index=>index!==next.starter);
  next[previous.game==='scram'?'scramStopperCursor':'bull41ThrowerCursor']=(order.indexOf(starter)+1)%order.length;
 }
 next.startedAt=Math.max(next.startedAt,Number(previous.startedAt||0)+1);
 next.teamMode=!!previous.teamMode;
 next.players=next.players.map((player,index)=>({...player,
  ...(next.teamMode?{members:[...(previous.players[index].members||[])]}:{}),
  ...(previous.players[index].sonnySymbol?{sonnySymbol:previous.players[index].sonnySymbol}:{})
 }));
 if(previous.game==='killer'){
  if(previous.killerRules)next.killerRules=previous.killerRules;
  else delete next.killerRules; // Saved six-letter Killer keeps its rules.
 }
 return next;
}
