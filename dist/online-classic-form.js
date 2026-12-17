import {classicOnlineIds} from './online-games.js';
import {classicOnlineDefaults} from './classic-online.js';
const fields=[['start','Startscore','start'],['in-mode','Beginnen','inMode'],['out','Uitgooien','out'],['scoring','Puntentelling','scoring'],['bull-mode','Bullwaarde','bull'],['match-mode','Partijvorm','matchMode'],['legs','Legs nodig om te winnen','target'],['set-legs','Legs per set','legsPerSet'],['max-rounds','Maximaal aantal rondes','maxRounds']];
const numeric=new Set(['start','legs','set-legs','max-rounds']);
export function createOnlineClassicForm(grid,getGame){
 const labels=[];
 for(const [id,title,key] of fields){
  const source=document.getElementById(id);if(!source)throw Error('Spelinstelling ontbreekt: '+id);
  const label=document.createElement('label'),caption=document.createElement('span'),select=source.cloneNode(true);
  caption.textContent=title;label.className='online-classic-setting';select.id='online-classic-'+id;select.value=String(classicOnlineDefaults[key]);label.append(caption,select);label.hidden=true;grid.append(label);labels.push({id,key,label,caption,select});
 }
 function paint(){
  const game=getGame(),enabled=classicOnlineIds.includes(game),mode=document.getElementById('online-classic-match-mode').value;
  for(const item of labels){const onlyX=['start','in-mode','out'].includes(item.id);item.label.hidden=!enabled||onlyX&&game!=='x01'||item.id==='scoring'&&game==='x01'||item.id==='legs'&&mode==='off'||item.id==='set-legs'&&mode!=='sets';if(item.id==='legs')item.caption.textContent=mode==='sets'?'Sets nodig om te winnen':'Legs nodig om te winnen';}
 }
 labels.find(item=>item.id==='match-mode').select.addEventListener('change',paint);
 return {paint,read(){return Object.fromEntries(labels.map(({id,key,select})=>[key,numeric.has(id)?Number(select.value):select.value]));},fill(settings={}){for(const item of labels)if(settings[item.key]!==undefined&&[...item.select.options].some(option=>option.value===String(settings[item.key])))item.select.value=String(settings[item.key]);paint();}};
}
