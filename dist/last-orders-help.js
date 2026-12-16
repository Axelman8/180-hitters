import {ordersEvents} from './last-orders-rules.js';
import {node,button} from './graphic-board.js';
let dialog;
export function showOrdersRules(){
 dialog=document.getElementById('orders-rules-dialog')||dialog;
 if(!dialog){
  dialog=node('dialog',undefined,'app-dialog orders-rules');dialog.id='orders-rules-dialog';
  const back=button('TERUG',()=>dialog.close());back.id='orders-rules-close';dialog.append(back,node('h2','Last Orders — 180 Hitters-reglement'));
  dialog.append(node('p','Versie 1. Dit is onze eigen variant. De bull-regels, de reset na een dop en deze vijftien gebeurtenissen zijn 180 Hitters-regels.'));
  for(const [title,text] of [
   ['Spelers en doel','2 tot 4 spelers, inclusief BOT 40 en BOT 50. Kies wie begint. Iedereen begint met 0 ml en 0 doppen. Je krijgt per beurt drie darts. Wie als eerste drie gouden doppen heeft wint direct, ook midden in een beurt.'],
   ['Schenken en doppen','Single, dubbel en triple schenken de normale score in ml. Mis schenkt niets. Na een pijl die minimaal 1 ml toevoegt levert 170–200 ml direct een dop op. Daarna wordt je glas 0 ml en gooi je de resterende darts verder. Doppen blijven altijd van jou.'],
   ['Overflow','Meer dan 200 ml geeft geen dop: je glas wordt 100 ml. Je beurt gaat verder en eerdere doppen en aanvallen blijven geldig. Voorbeeld: 160 + T20 wordt 100; daarna T20 wordt 160 en S20 verdient een dop.'],
   ['Bull steelt bier','Single bull geeft 25 ml plus maximaal 15 ml gestolen bier. Bullseye geeft 50 ml plus maximaal 30 ml gestolen bier. De tegenstander met het volste glas is het doel; bij gelijkstand de eerstvolgende van hen in de werpvolgorde. Nooit meer stelen dan er in het glas zit. De basisscore plus het gestolen bier kan ook overflow geven.'],
   ['Modi','Classic heeft geen gebeurtenissen. Party kiest één gebeurtenis voor ronde 1, 3, 5 enzovoort; die geldt voor iedere speler in die ronde. Even rondes hebben geen gebeurtenis. Mayhem kiest elke beurt een nieuwe gebeurtenis. Een ronde is één beurt per speler. Gebeurtenissen stapelen niet en de vorige gekozen gebeurtenis wordt niet meteen opnieuw gekozen.'],
   ['Afhandeling','Eerst eventueel lekken of wisselen aan het begin van de beurt. Per pijl: registratie, basisscore met gebeurtenis, bull stelen, inhoud optellen, dop of overflow, daarna eventueel Spetterfeest. Bij drie doppen stopt het spel direct. Een mis of het wisselen van glazen kan op zichzelf geen dop opleveren.'],
   ['Camera, BOT en online','Iedereen volgt dezelfde regels. Gebeurtenissen worden opgeslagen zodat corrigeren, opnieuw openen en online synchroniseren dezelfde uitkomst geven. Bij opnieuw spelen beginnen glazen en doppen op nul en kies je opnieuw wie begint.']
  ])dialog.append(node('h3',title),node('p',text));
  dialog.append(node('h3','De vijftien gebeurtenissen'));const table=node('table'),head=table.createTHead().insertRow();head.append(node('th','Gebeurtenis'),node('th','Werking'));const body=table.createTBody();
  ordersEvents.forEach((event,index)=>{const row=body.insertRow();row.append(node('td',`${index+1}. ${event.name}`),node('td',event.description));});dialog.append(table);document.body.append(dialog);
 }
 dialog.showModal();
}
