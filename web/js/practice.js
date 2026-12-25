"use strict";
async function startPractice(){toast("Preparazione tavolo di prova…");game=await api("/decks/"+deck.id+"/practice","POST");gameSelected=[];practiceZoom="auto";renderPractice();if(game.loyalty_missing?.length)toast("Loyalty non disponibile: "+game.loyalty_missing.join(", "),true)}
let actionQueue=Promise.resolve();
function action(action,extra={}){const run=async()=>{if(["token","related_token","retry_token"].includes(action))toast("Ricerca immagini pedine…");game=await api("/practice/action","POST",{action,...extra});gameSelected=gameSelected.filter(uid=>Object.values(game.zones).some(z=>z.some(p=>p.uid===uid)));renderPractice();};const pending=actionQueue.then(run);actionQueue=pending.catch(()=>{});return pending}
// Zoom belongs to the current table; visibility preferences are shared with desktop.
let practiceZoom="auto";
const practiceSizes=[100,120,140,160,180,200,240];
function setPracticeZoom(direction){
 const base=practiceZoom==="auto"?2:practiceSizes.indexOf(practiceZoom);
 practiceZoom=direction===0?"auto":practiceSizes[Math.max(0,Math.min(practiceSizes.length-1,base+direction))];
 const board=$(".practice-board"),label=$("#practice-zoom");
 if(board)board.className="board practice-board zoom-"+practiceZoom;
 if(label)label.textContent=practiceZoom==="auto"?"Carte · Auto":"Carte "+practiceZoom+" px";
}
function pieceZone(uid){return Object.keys(game.zones).find(z=>game.zones[z].some(p=>p.uid===uid))}
function cardActionControls(piece,fromMenu=false){
 const uid=piece.uid,z=pieceZone(uid),box=el("div","toolbar card-action-controls");
 const run=async(a,extra={})=>{await action(a,{uid,...extra});if(fromMenu)modal.close()};
 if(game.turn){
   if(z==="Mano"||z==="Comando")box.append(button("Gioca",()=>run("play")));
   if(z==="Campo")add(box,button("TAP / STAP",()=>run("tap")),button("Segnalini",()=>counterDialog(uid)),button("Attacca Ghost",async()=>{const v=prompt("Danni","1");if(v===null)return;const n=Number(v);if(!Number.isInteger(n)||n<0)throw Error("Danni non validi.");await run("attack",{number:n})}));
   const move=select(["Campo","Cimitero","Esilio","Mano","Biblioteca","Comando"],"Campo"),lane=select(game.lanes,game.lanes[0]);
   add(box,move,lane,button("Sposta",()=>run("move",{target:move.value,lane:move.value==="Campo"?lane.value:null})),button("Pedine associate",()=>relatedTokenDialog(uid)));
 }
 box.append(button("Ruling",()=>showCardPopup({card:piece.card})));
 return box;
}
function practiceCardMenu(piece){
 const p=openModal(piece.card.name+" · Azioni carta");
 add(p,cardActionControls(piece,true));
}
function renderPractice(){
 setPage("practice");
 const h=heading("Tavolo di prova",deck.name+" · "+(game.turn?"Turno "+game.turn+" · "+game.phase:"Mano iniziale"));
 add(h,add(el("div","row"),button("Torna al mazzo",()=>openDeck(deck.id,true)),button("Compare",()=>compareDialog(deck)),button("Ricomincia",()=>{if(confirm("Ricominciare la prova?")){gameSelected=[];return action("reset")}})));
 main.append(h);
 const metrics=add(el("div","metrics"),lifeMetric("Tu",game.player_life),lifeMetric("Ghost",game.ghost_life),libraryMetric(),metric("Mulligan",game.mulligans));
 main.append(metrics);
 const controls=el("div","practice-toolbar"),commands=el("div","practice-commands"),tools=el("div","practice-tools");
 const mulligan=button("Mulligan",()=>{gameSelected=[];return action("mulligan")}),keep=button("Tieni mano",()=>action("keep",{selected:gameSelected}),"primary");
 mulligan.disabled=keep.disabled=!!game.turn;add(commands,mulligan,keep);
 for(const [label,fn,cls] of [["Prossimo turno",()=>action("turn"),"primary"],["Pesca",()=>action("draw")],["Pesca N",()=>countAction("draw","Pesca")],["Fase →",()=>action("phase")],["STAP tutti",()=>action("untap")],["+ Pedina",tokenDialog],["Macina",()=>action("mill")],["Macina N",()=>countAction("mill","Macina")],["Dado",diceDialog],["Scarta random",()=>action("discard_random")]]){
   const b=button(label,fn,cls||"");b.disabled=!game.turn&&label!=="Dado";commands.append(b);
 }
 const zoomLabel=el("small","muted",practiceZoom==="auto"?"Carte · Auto":"Carte "+practiceZoom+" px");zoomLabel.id="practice-zoom";
 add(tools,zoomLabel,button("−",()=>setPracticeZoom(-1)),button("+",()=>setPracticeZoom(1)),button("Adatta",()=>setPracticeZoom(0)),button("Opzioni",practiceOptions));
 add(controls,commands,tools);main.append(controls);
 if(!game.turn&&game.bottom_due)main.append(el("p","muted","Seleziona "+game.bottom_due+" carte da mettere in fondo."));
 const board=el("div","board practice-board zoom-"+practiceZoom),actionBar=el("div","panel practice-action-bar"),tiles=[];
 function refreshSelection(){
   const selectedPiece=Object.values(game.zones).flat().find(p=>p.uid===gameSelected.at(-1));
   for(const {piece,b,more} of tiles){
      const selected=gameSelected.includes(piece.uid);b.classList.toggle("selected",selected);more.hidden=!selected||!!game.options.show_actions;
   }
   if(game.options.show_actions){actionBar.replaceChildren();if(selectedPiece)add(actionBar,el("strong","",selectedPiece.card.name),cardActionControls(selectedPiece));else actionBar.append(el("p","muted","Seleziona una carta per usare le azioni."))}
 }
 function lane(name,pieces){
   const panel=el("section","lane"),grid=el("div","cards");add(panel,el("h3","",name+" · "+pieces.length),grid);
   for(const p of pieces){
     const b=button("",()=>{if(!game.turn){if(name!=="Mano")return;gameSelected=gameSelected.includes(p.uid)?gameSelected.filter(x=>x!==p.uid):[...gameSelected,p.uid]}else gameSelected=[p.uid];refreshSelection()},"card");
     if(p.tapped)b.classList.add("tapped");
     b.oncontextmenu=e=>{e.preventDefault();practiceCardMenu(p)};
     b.onkeydown=e=>{if(e.key==="ContextMenu"||(e.shiftKey&&e.key==="F10")){e.preventDefault();practiceCardMenu(p)}};
     b.ondblclick=()=>{if(game.turn){if(name==="Mano"||name==="Comando")action("play",{uid:p.uid}).catch(e=>toast(e.message,true));else if(pieceZone(p.uid)==="Campo")action("tap",{uid:p.uid}).catch(e=>toast(e.message,true))}};
     const retry=button("Ricarica immagine",()=>action("retry_token",{uid:p.uid}),"small");
     retry.hidden=p.card.art_status!=="unavailable";
     add(b,image(p.card,0,p.card.images?.length?"/api/practice/piece/"+p.uid+"/image":null,()=>{if(p.token)retry.hidden=false}),p.card.id?null:el("span","small",p.card.name+" "+(p.card.pt||"")));
     const tile=el("div","practice-tile"),more=button("Azioni carta",()=>practiceCardMenu(p),"small practice-card-more");more.hidden=true;
     tile.append(b);tiles.push({piece:p,b,more});tile.append(more);
     if(game.zones.Campo.some(item=>item.uid===p.uid)){
       for(const [name,value] of Object.entries(p.counters)){
         const row=el("div","counter-row"),minus=button("−",()=>action("counter",{uid:p.uid,name,number:-1}));minus.disabled=value===0;
         const label=el("span","counter-value",name+" "+value);label.title=name+" "+value;
         add(row,minus,label,button("+",()=>action("counter",{uid:p.uid,name,number:1})));tile.append(row);
       }
       if(p.token)tile.append(retry);
     }
     grid.append(tile);
   }
   board.append(panel);
 }
 for(const l of game.lanes)lane(l,game.zones.Campo.filter(p=>p.field_lane===l));
 lane("Mano",game.zones.Mano);lane("Comando",game.zones.Comando);lane("Cimitero",game.zones.Cimitero);lane("Esilio",game.zones.Esilio);
 main.append(board);
 if(game.options.show_actions)main.append(actionBar);
 if(game.options.show_mana){const manaRow=el("div","toolbar practice-mana");manaRow.append(el("strong","","Mana"));for(const [c,v] of Object.entries(game.mana))add(manaRow,el("span","pip "+c,c+" "+v),button("−",()=>action("mana",{target:c,number:-1})),button("+",()=>action("mana",{target:c,number:1})));main.append(manaRow)}
 add(main,add(el("details","panel"),el("summary","","Registro"),...game.log.map(x=>el("p","small",x))));
 refreshSelection();
}
function counterDialog(uid){const p=openModal("Segnalini"),piece=game.zones.Campo.find(x=>x.uid===uid);if(!piece){p.append(el("p","muted","Seleziona un permanente sul campo."));return}const name=input("text","+1/+1"),qty=input("number","1");qty.min=1;qty.max=999;const apply=async sign=>{const n=Number(qty.value);if(!Number.isInteger(n)||n<1||n>999)throw Error("Quantità da 1 a 999.");await action("counter",{uid,name:name.value,number:sign*n});modal.close()};for(const [k,v] of Object.entries(piece.counters)){const r=el("div","counter-row");add(r,button("−",async()=>{await action("counter",{uid,name:k,number:-1});counterDialog(uid)}),el("span","counter-value",k+" "+v),button("+",async()=>{await action("counter",{uid,name:k,number:1});counterDialog(uid)}));p.append(r)}add(p,add(el("div","dialog-form"),label("Tipo di segnalino",name),label("Quantità",qty),add(el("div","row"),button("Rimuovi",()=>apply(-1)),button("Aggiungi",()=>apply(1),"primary"))))}
async function relatedTokenDialog(uid){const p=openModal("Pedine associate");p.append(el("p","muted","Lettura del testo della carta…"));const specs=await api("/practice/tokens?uid="+uid);p.replaceChildren();if(!specs.length){p.append(el("p","muted","Nessuna pedina riconosciuta. Usa + Pedina per crearla manualmente."));return}for(let i=0;i<specs.length;i++){const spec=specs[i],q=input("number",String(spec.qty||1)),pt=input("text",spec.pt||"");q.min=1;add(p,add(el("div","panel stack"),el("strong","",spec.name+" "+spec.pt),el("small","muted",spec.type),add(el("div","row"),label("Quantità",q),label("F/C",pt),button("Crea",async()=>{await action("related_token",{uid,spec:i,number:Number(q.value),pt:pt.value});modal.close()},"primary"))))}}
function tokenDialog(){const p=openModal("Crea pedina"),name=input("text","","Nome"),kind=input("text","Token Creature"),pt=input("text","1/1"),qty=input("number","1");add(p,add(el("div","dialog-form"),label("Nome",name),label("Tipo",kind),label("Forza / costituzione",pt),label("Quantità",qty),button("Crea",async()=>{await action("token",{name:name.value,kind:kind.value,pt:pt.value,number:Number(qty.value)});modal.close()},"primary")))}
function lifeMetric(who,value){return add(el("div","metric"),el("small","muted",who+" · PV"),add(el("div","row"),button("−",()=>action("life",{target:who,number:-1})),el("strong","",String(value)),button("+",()=>action("life",{target:who,number:1})),button("±",()=>lifeDialog(who))))}
function libraryMetric(){const b=button("",()=>action("draw"),"metric library-metric");add(b,el("small","muted","Biblioteca"),el("strong","",String(game.library)),el("small","muted","Clic: pesca"));b.oncontextmenu=e=>{e.preventDefault();libraryMenu()};return add(el("div","stack"),b,button("Azioni biblioteca",libraryMenu,"quiet"))}
function libraryMenu(){const p=openModal("Biblioteca · "+game.library);for(const [title,fn] of [["Pesca",()=>action("draw")],["Macina",()=>action("mill")],["Mescola",()=>action("shuffle")]])p.append(button(title,async()=>{await fn();modal.close()}));p.append(button("Pesca N",()=>countAction("draw","Pesca")),button("Macina N",()=>countAction("mill","Macina")))}
function countAction(a,title){const p=openModal(title+" N"),n=input("number","1");n.min=1;n.max=100;add(p,label("Numero di carte",n),button(title,async()=>{const v=Number(n.value);if(!Number.isInteger(v)||v<1||v>100)throw Error("Inserisci da 1 a 100 carte.");await action(a,{number:v});modal.close()},"primary"))}
function diceDialog(){const p=openModal("Lancia dado"),result=el("h3","",game.last_roll||"Scegli un dado"),row=el("div","toolbar"),n=input("number","30");n.min=2;n.max=1000000;const roll=async sides=>{if(!Number.isInteger(sides)||sides<2||sides>1000000)throw Error("Numero di facce da 2 a 1.000.000.");await action("roll",{sides});result.textContent=game.last_roll};for(const sides of [2,4,6,8,10,12,20,100])row.append(button(sides===2?"Testa / Croce":"D"+sides,()=>roll(sides)));add(p,result,row,label("Facce personalizzate",n),button("Lancia",()=>roll(Number(n.value)),"primary"))}
function lifeDialog(defaultWho="Tu"){const p=openModal("Punti vita"),who=select(["Tu","Ghost"],defaultWho),n=input("number","1");add(p,add(el("div","dialog-form"),who,n,button("Applica variazione",async()=>{await action("life",{target:who.value,number:Number(n.value)});modal.close()},"primary")))}
function practiceOptions(){
 const p=openModal("Opzioni tavolo di prova"),opts={};
 function section(title,entries){p.append(el("h3","",title));for(const [k,l] of Object.entries(entries)){const [lab,c]=check(l,game.options[k]);opts[k]=c;p.append(lab)}}
 section("Automazioni",{draw_first:"Pesca quando tieni la mano",auto_draw:"Pesca ad inizio turno",free_mulligan:"Primo mulligan gratuito"});
 section("Visualizzazione",{show_mana:"Mostra barra mana manuale",show_actions:"Mostra barra azioni carta (Gioca, TAP/STAP, Sposta…)"});
 p.append(el("p","muted","Le azioni sono sempre disponibili con il tasto destro o tramite Azioni carta."));
 p.append(button("Salva",async()=>{await action("options",{options:Object.fromEntries(Object.entries(opts).map(([k,v])=>[k,v.checked]))});modal.close()},"primary"));
}
