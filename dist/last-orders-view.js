import {draftView,patchView} from './render-view.js';
import {renderDartSlots} from './dart-editor.js';
import {node,button,svg,playerColors} from './graphic-board.js';
import {ordersModes,ordersEvent,ordersMinimum,previewOrders,ordersAutoCommit} from './last-orders-rules.js';
import {showOrdersRules} from './last-orders-help.js';
// Short, equivalent instructions keep the large type readable on small screens.
// The full explanation remains on wide displays and in the rulebook.
const compactInstructions={
 happy:'Basisscore ×2; daarna bier stelen.',half:'Halve basisscore, omlaag afgerond.',
 extra:'Eerste raak: +20 ml. MIS telt niet.',singles:'Alleen singles en sB tellen.',
 double:'Dubbel (ook BB): +20 ml.',triple:'Triple: +30 ml.',
 frozen:'Pijl 1 telt niet; daarna normaal.',leak:'Vóór pijl 1: tot 20 ml uit je glas.',
 swap:'Ruil vóór pijl 1 met het volste glas. Doppen blijven.',
 net:'Eerste overflow: 140 ml, daarna 100 ml.',explode:'Overflow: je glas gaat naar 0 ml.',
 steal:'sB steelt tot 30 ml; BB tot 60 ml.',fair:'Bull: 25/50 ml, geen bier stelen.',
 splash:'Elke schenking: tot 5 ml van elke tegenstander.',last:'Dop bij 150–200 ml.'
};
export function ordersGlass(volume,index,name,minimum=170){
 const image=svg('svg',{viewBox:'0 0 220 380',role:'img','aria-label':`${name}: ${volume} milliliter`,class:'orders-glass-svg'}),id='orders-drink-'+index,clip='orders-inside-'+index;
 const defs=svg('defs'),gradient=svg('linearGradient',{id});for(const [offset,color] of [[0,'#b87e20'],[.35,'#f3bb4a'],[.62,'#fbe39a'],[1,'#be852a']])gradient.append(svg('stop',{offset,'stop-color':color}));defs.append(gradient);const mask=svg('clipPath',{id:clip});mask.append(svg('rect',{x:27,y:53,width:130,height:279,rx:13}));defs.append(mask);image.append(defs);
 image.append(svg('path',{d:'M160 112H186Q204 112 204 134V224Q204 246 183 246H160',fill:'none',stroke:'#b3cbd3','stroke-width':15,opacity:.8}),svg('rect',{x:22,y:42,width:144,height:302,rx:20,fill:'#d2f3ff0b',stroke:'#b6cfd9','stroke-width':6}));
 const contents=svg('g',{'clip-path':`url(#${clip})`}),y=332-Math.min(200,volume)*1.3,lower=332-minimum*1.3;
 contents.append(svg('rect',{x:27,y,width:130,height:290,fill:`url(#${id})`}),svg('path',{d:`M20 ${y+7}Q40 ${y-9} 60 ${y+2}T100 ${y+1}T160 ${y+5}`,stroke:'#fff4da','stroke-width':18,fill:'none'}));
 if(volume)for(const [i,x] of [48,82,123].entries())contents.append(svg('circle',{cx:x,cy:Math.min(317,y+25+i*30),r:3+i,fill:'#fff2bb',opacity:.65}));
 contents.append(svg('rect',{x:27,y:72,width:130,height:lower-72,fill:'#c8f56a22'}),svg('path',{d:`M27 72H157M27 ${lower}H157`,stroke:'#c8f56a','stroke-dasharray':'6 5','stroke-width':2}));image.append(contents,svg('path',{d:'M41 63V305M143 63V305',stroke:'#f2fcff','stroke-width':7,opacity:.2}),svg('path',{d:'M19 345Q94 365 168 345',fill:'none',stroke:'#b6cfd9','stroke-width':7}));
 image.append(svg('rect',{x:25,y:3,width:148,height:30,rx:14,fill:'#10242f',stroke:playerColors[index]}),svg('text',{x:99,y:24,'font-family':'Arial','font-size':15,'font-weight':800,'text-anchor':'middle',fill:playerColors[index],textLength:Math.min(130,name.length*8),lengthAdjust:'spacingAndGlyphs'},name));return image;
}
export function renderOrders(liveRoot,state,hits,actions){
 const root=draftView(liveRoot);root.replaceChildren();root.className='orders-game';
 const shown=previewOrders(state,hits),actor=state.active,player=shown.players[actor],minimum=ordersMinimum(state),event=ordersEvent(state);
 const heading=node('div',undefined,'orders-heading'),title=node('div');title.append(node('h2','LAST ORDERS'),node('p',`180 Hitters-regels · ${ordersModes[state.ordersMode]} · Ronde ${state.round}`));
 const goal=button(`${minimum}–200 ml`,showOrdersRules,'orders-goal orders-rules-open');goal.setAttribute('aria-label','Open het volledige 180 Hitters-reglement');goal.prepend(node('small','GOUDEN DOP'));heading.append(title,goal);root.append(heading);
 const players=node('div',undefined,'orders-players');state.players.forEach((p,index)=>{const card=node('article',undefined,'orders-player'+(index===actor?' active':''));card.style.setProperty('--player-color',playerColors[index]);card.append(node('strong',p.name));const caps=node('div',undefined,'orders-caps');caps.setAttribute('aria-label',`${shown.players[index].ordersCaps} van 3 gouden doppen`);for(let n=0;n<3;n++)caps.append(node('span',String(n+1),'orders-cap'+(n<shown.players[index].ordersCaps?' won':'')));card.append(caps);players.append(card);});root.append(players);
 const notice=node('div',undefined,'orders-event'),description=event?.description||'Vul je glas en verzamel als eerste drie gouden doppen.';
 notice.append(node('strong',(event?.name||'Classic')+':'),node('span',description,'orders-event-full'),node('span',compactInstructions[event?.id]||'Vul je glas; als eerste 3 doppen.','orders-event-short'));
 notice.title=description;
 if(state.ordersOpening?.kind==='leak')notice.append(node('small',`${state.players[actor].name}: ${state.ordersOpening.amount} ml gelekt voor de eerste pijl.`));
 if(state.ordersOpening?.kind==='swap')notice.append(node('small',`${state.players[actor].name} en ${state.players[state.ordersOpening.victim].name} hebben hun inhoud gewisseld.`));
 root.append(notice);
 const arena=node('section',undefined,'orders-arena'),glasses=node('div',undefined,'orders-glasses');glasses.style.setProperty('--orders-count',String(state.players.length));glasses.style.setProperty('--orders-rows',String(Math.ceil(state.players.length/2)));
 shown.players.forEach((p,index)=>{const glass=node('article',undefined,'orders-glass'+(index===actor?' active':''));glass.style.setProperty('--player-color',playerColors[index]);glass.append(ordersGlass(p.ordersVolume,index,p.name,minimum));const value=node('strong',String(p.ordersVolume));value.append(node('small','milliliter'));glass.append(value);glasses.append(glass);});arena.append(glasses,node('div',undefined,'orders-bar'));root.append(arena);
 const controls=node('aside',undefined,'orders-controls'),top=node('div',undefined,'orders-topline');top.append(node('h3',`${state.players[actor].name} · jouw worp`),node('strong',`${player.ordersVolume} ml`),node('p',Math.max(0,minimum-player.ordersVolume)>0?`Nog ${Math.max(0,minimum-player.ordersVolume)}–${200-player.ordersVolume} ml voor een dop`:'Raak een getal voor een dop; voorkom overflow.'));controls.append(top);
 const multipliers=node('div',undefined,'orders-multipliers');for(const [mult,text] of [[1,'Single'],[2,'Dubbel'],[3,'Triple']]){const b=button(text,()=>actions.setMultiplier(mult),mult===actions.multiplier?'selected':'');b.setAttribute('aria-pressed',String(mult===actions.multiplier));multipliers.append(b);}controls.append(multipliers);
 const numbers=node('div',undefined,'orders-numbers');for(const n of [...Array.from({length:20},(_,i)=>i+1),25]){const b=button(n===25?'BULL':String(n),()=>actions.hit(n));b.dataset.number=String(n);b.disabled=state.phase!=='playing'||!actions.editing&&hits.length>=3;numbers.append(b);}controls.append(numbers);
 const darts=node('div',undefined,'orders-darts');renderDartSlots(darts,hits,{editing:actions.editing,selected:actions.selectedDart,select:actions.select,placeholder:i=>`Pijl ${i+1}`});controls.append(darts);
 const row=node('div',undefined,'orders-actions'),miss=button('MIS',actions.miss),remove=button('Wissen',actions.remove),confirm=button('Bevestigen',actions.confirm,'primary');miss.disabled=state.phase!=='playing'||!actions.editing&&hits.length>=3;remove.disabled=!hits.length;confirm.disabled=!ordersAutoCommit(state,hits);row.append(miss,remove,confirm);controls.append(row);root.append(controls);patchView(liveRoot,root);
}
