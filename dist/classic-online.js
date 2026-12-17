import {newMatch} from './engine.js';
import {classicOnlineIds} from './online-games.js';
export const classicOnlineDefaults={start:501,out:'double',inMode:'single',scoring:'standard',matchMode:'legs',target:3,legsPerSet:3,bull:'25/50',maxRounds:0};
function choice(value,otherwise,allowed,name){const result=value??otherwise;if(!allowed.includes(result))throw Error(`Ongeldige instelling: ${name}.`);return result;}
function count(value,otherwise,min,max,name){const result=value??otherwise;if(!Number.isInteger(result)||result<min||result>max)throw Error(`Ongeldige instelling: ${name}.`);return result;}
export function newOnlineClassic(names,settings={}){
 const game=choice(settings.game,'x01',classicOnlineIds,'spel');
 if(!Array.isArray(names)||names.length<2||names.length>4||names.some(name=>typeof name!=='string'||!name.trim()||name.length>24))throw Error('Kies twee tot vier online spelers.');
 if(settings.training121||settings.teamMode)throw Error('Deze online dartbaan gebruikt afzonderlijke spelers, zonder 121-training of teams.');
 const start=game==='x01'?choice(settings.start,501,[121,170,301,501,701,901],'startscore'):501;
 const out=game==='x01'?choice(settings.out,'double',['single','double','master'],'uitgooien'):'double';
 const inMode=game==='x01'?choice(settings.inMode,'single',['single','double','master'],'beginnen'):'single';
 const scoring=game==='x01'?'standard':choice(settings.scoring,'standard',['standard','cut-throat','no-score'],'puntentelling');
 const matchMode=choice(settings.matchMode,'legs',['legs','sets','off'],'partijvorm');
 const target=count(settings.target,3,1,10,'legs of sets'),legsPerSet=count(settings.legsPerSet,3,1,5,'legs per set');
 const bull=choice(settings.bull,'25/50',['25/50','50/50'],'bullwaarde');
 const maxRounds=choice(settings.maxRounds,0,[0,15,20,50,80],'rondelimiet');
 const starter=count(settings.starter,0,0,names.length-1,'startspeler');
 const state=newMatch(names.map(name=>name.trim()),start,out,target,{game,inMode,scoring,matchMode,legsPerSet,bull,maxRounds,starter});
 state.onlineClassic=true;return state;
}
