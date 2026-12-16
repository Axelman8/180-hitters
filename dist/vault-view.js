import {draftView,patchView} from './render-view.js';
import {renderDartSlots} from './dart-editor.js';
import {node,button,svg,playerColors} from './graphic-board.js';
import {vaultCode,vaultVisit,vaultAutoCommit,vaultRemaining,vaultLevelNames,vaultModes} from './vault-rules.js';
export function clockText(ms){const seconds=Math.ceil(Math.max(0,ms)/1000);return `${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,'0')}`;}
function vaultDoor(state){
 const root=svg('svg',{viewBox:'0 0 640 580',class:'vault-door',role:'img','aria-label':'Stalen kluisdeur met vijf codesloten'}),id='vault-metal-'+state.startedAt;
 const defs=svg('defs'),gradient=svg('linearGradient',{id,x2:1,y2:1});
 for(const [offset,color] of [[0,'#506c85'],[.25,'#14283e'],[.48,'#67849b'],[.55,'#1c344b'],[1,'#0a1a2c']])gradient.append(svg('stop',{offset,'stop-color':color}));defs.append(gradient);root.append(defs);
 root.append(svg('rect',{x:18,y:8,width:604,height:564,rx:38,fill:'#0e1e30',stroke:'#607992','stroke-width':6}),svg('circle',{cx:320,cy:290,r:258,fill:`url(#${id})`,stroke:'#081522','stroke-width':12}),svg('circle',{cx:320,cy:290,r:227,fill:'#12263a',stroke:'#d9b469','stroke-width':4}));
 for(let i=0;i<16;i++){const a=i*Math.PI/8,x=320+243*Math.cos(a),y=290+243*Math.sin(a);root.append(svg('circle',{cx:x,cy:y,r:8,fill:'#b7c8d2',stroke:'#14283e','stroke-width':4}));}
 const progress=state.vaultMode==='collab'?state.vaultProgress:state.players[state.active].vaultProgress;
 for(let i=0;i<5;i++){const x=202+i*59;root.append(svg('rect',{x:x-20,y:112,width:40,height:26,rx:6,fill:i<progress?'#c8f56a':'#314357',stroke:i<progress?'#efffb9':'#758797','stroke-width':2}));}
 root.append(svg('circle',{cx:320,cy:292,r:126,fill:'#091724',stroke:'#d5b064','stroke-width':9}),svg('circle',{cx:320,cy:292,r:110,fill:'#162a3d',stroke:'#6f8da0','stroke-width':3}));
 const code=vaultCode(state)??'OPEN';
 root.append(svg('text',{x:320,y:250,'text-anchor':'middle',fill:'#e5c777','font-size':23,'font-weight':800},'KRAAK CODE'),svg('text',{x:320,y:333,'text-anchor':'middle',fill:'#fbefd0','font-size':String(code).length>3?54:91,'font-weight':900},String(code)));
 for(const x of [91,526])for(const y of [168,384])root.append(svg('rect',{x,y,width:25,height:60,rx:7,fill:`url(#${id})`,stroke:'#99adbb','stroke-width':3}));
 root.append(svg('path',{d:'M242 454H398',stroke:'#d8b775','stroke-width':9,'stroke-linecap':'round'}),svg('text',{x:320,y:496,'text-anchor':'middle',fill:'#a9c2d5','font-size':20},'VIJF SLOTEN · ÉÉN UITDAGING'));
 return root;
}
export function renderVault(liveRoot,state,hits,actions){
 const root=draftView(liveRoot);root.replaceChildren();root.className='vault-game';
 const actor=state.active,visit=vaultVisit(state,hits),progress=state.vaultMode==='collab'?state.vaultProgress:state.players[actor].vaultProgress;
 const heading=node('div',undefined,'vault-heading'),title=node('div');title.append(node('h2','VAULT CRACKER'),node('p',`${vaultModes[state.vaultMode]} · ${vaultLevelNames[state.vaultLevel]} · ${state.vaultMinutes} minuten`));
 const clock=node('strong',clockText(vaultRemaining(state)),'vault-clock');clock.dataset.vaultClock='';clock.setAttribute('aria-label','Resterende tijd');heading.append(title,clock);root.append(heading);
 const players=node('div',undefined,'vault-players');
 state.players.forEach((p,index)=>{const card=node('article',undefined,'vault-player'+(index===actor?' active':'')+(p.vaultTimedOut?' timed-out':''));card.style.setProperty('--player-color',playerColors[index]);card.append(node('strong',p.name),node('b',`${state.vaultMode==='collab'?p.vaultOpened.length:p.vaultProgress}/5`),node('small',p.vaultFinished?'Kluis geopend':p.vaultTimedOut?'Tijd verstreken':state.vaultMode==='collab'?'bijdrage':'codes gekraakt'));players.append(card);});root.append(players);
 const arena=node('section',undefined,'vault-arena'),codes=node('div',undefined,'vault-codes');codes.setAttribute('aria-label','De vijf kluiscodes');
 state.vaultCodes.forEach((code,index)=>{const tile=node('div',undefined,'vault-code'+(index<progress?' cracked':index===progress?' current':''));tile.append(node('b',String(code)),node('span',index<progress?'OPEN':index===progress?'NU KRAKEN':'SLOT '+(index+1)));codes.append(tile);});arena.append(codes);
 const frame=node('div',undefined,'vault-door-frame');frame.append(vaultDoor(state));arena.append(frame);root.append(arena);
 const controls=node('aside',undefined,'vault-controls');controls.append(node('h3',`${state.players[actor].name}: jouw worp`));
 const readout=node('div',undefined,'vault-visit');readout.append(node('strong',String(visit.total)),node('span',`van ${visit.code??'–'}`),node('small',visit.bust?'Te hoog: deze poging telt niet':visit.cracked?'CODE GEKRAAKT!':`${visit.remaining} nodig · maximaal 3 darts`));controls.append(readout);
 const multipliers=node('div',undefined,'vault-multipliers');for(const [mult,text] of [[1,'Single'],[2,'Dubbel'],[3,'Triple']])multipliers.append(button(text,()=>actions.setMultiplier(mult),mult===actions.multiplier?'selected':''));controls.append(multipliers);
 const numbers=node('div',undefined,'vault-numbers');for(const n of [...Array.from({length:20},(_,i)=>i+1),25]){const b=button(n===25?'BULL':String(n),()=>actions.hit(n));b.dataset.number=String(n);b.disabled=state.phase!=='playing'||!actions.editing&&hits.length>=3;numbers.append(b);}controls.append(numbers);
 const darts=node('div',undefined,'vault-darts');renderDartSlots(darts,hits,{editing:actions.editing,selected:actions.selectedDart,select:actions.select,placeholder:i=>`Pijl ${i+1}`});controls.append(darts);
 const row=node('div',undefined,'vault-actions');const miss=button('MIS',actions.miss),remove=button('Wissen',actions.remove),confirm=button('Bevestigen',actions.confirm,'primary');miss.disabled=state.phase!=='playing'||!actions.editing&&hits.length>=3;remove.disabled=!hits.length;confirm.disabled=!vaultAutoCommit(state,hits);row.append(miss,remove,confirm);controls.append(row);root.append(controls);patchView(liveRoot,root);
}
