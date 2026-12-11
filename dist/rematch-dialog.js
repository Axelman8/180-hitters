export function rematchPrompt({current,start,back}){
 const dialog=document.createElement('dialog');dialog.id='rematch-dialog';dialog.className='app-dialog';
 dialog.setAttribute('aria-labelledby','rematch-title');
 dialog.innerHTML='<h2 id="rematch-title">Opnieuw spelen</h2><p>Hetzelfde spel, dezelfde spelers en instellingen. De scores beginnen opnieuw en je vorige partij blijft bewaard.</p><h3>Wie begint?</h3><div id="rematch-starters" class="rematch-starters"></div><p id="rematch-status" role="alert"></p><button id="rematch-cancel" type="button" class="wide">TERUG</button>';
 document.body.append(dialog);
 const options=dialog.querySelector('#rematch-starters'),status=dialog.querySelector('#rematch-status');
 let source=null,starting=false,generation=0;
 function cancel(){generation++;dialog.close();back();}
 dialog.querySelector('#rematch-cancel').onclick=cancel;
 dialog.addEventListener('cancel',event=>{event.preventDefault();cancel();});
 return {
  open(){
   source=structuredClone(current());starting=false;generation++;status.textContent='';options.replaceChildren();
   source.players.forEach((player,index)=>{
    const button=document.createElement('button');button.type='button';button.className='rematch-starter';button.dataset.starter=String(index);
    const name=document.createElement('strong');name.textContent=player.name;
    const note=document.createElement('span');note.textContent=player.bot?`BOT ${player.botLevel||50} · begint`:'Begint';
    button.append(name,note);button.onclick=async()=>{
     if(starting)return;const ticket=generation;starting=true;for(const item of options.children)item.disabled=true;status.textContent='Nieuwe partij starten…';
     try{await start(source,index);if(ticket===generation)dialog.close();}
     catch(error){if(ticket===generation)status.textContent=['TypeError','TimeoutError'].includes(error.name)?'Geen bevestiging van de verbinding. Controleer de verbinding en probeer opnieuw.':error.message||'Starten is niet gelukt. Controleer de verbinding en probeer opnieuw.';}
     finally{if(ticket===generation){starting=false;for(const item of options.children)item.disabled=false;}}
    };
    options.append(button);
   });
   dialog.showModal();dialog.scrollTop=0;
  }
 };
}
