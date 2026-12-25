"use strict";
function edhrecMetricLines(r,suggest){
 const num=(v,d=1,suffix="")=>v==null?"—":Number(v).toFixed(d)+suffix;
 return ["Inclusione: "+num(r.pct,1,"%"),"Lift: "+num(r.lift,2,"×"),"Sinergia: "+num(r.synergy,1,"%"),
  "Mazzi: "+(r.num??"—"),...(suggest?[]:["Nel mazzo: "+r.in_deck]),"Possedute: "+r.owned,
  r.group||"—",r.card?.type||"—","Cardmarket: "+price(r.card),
  "Game Changer: "+(r.card?.game_changer===true?"Sì":r.card?.game_changer===false?"No":"—")];
}
function renderEdhrecCards(parent,rows,view,suggest,selected,onSelect,onDetails,onAdd){
 parent.replaceChildren();
 parent.className=view==="Elenco"?"list":"cards edhrec-grid";
 if(!rows.length){parent.append(el("p","muted","Nessuna carta da visualizzare"));return}
 for(const r of rows){
  const active=r.name===selected;
  if(view==="Elenco"){
   const line=el("div","list-row edhrec-row"+(active?" edhrec-selected":""));line.dataset.cardName=r.name;
   add(line,add(el("div","grow"),el("strong","",r.name),el("small","",edhrecMetricLines(r,suggest).slice(1,8).join(" · "))),
       el("span","",r.pct==null?"—":Number(r.pct).toFixed(1)+"%"),money(r.card));
   if(suggest&&r.card)line.append(button("+",()=>onAdd(r),"primary"));
   line.onclick=e=>{if(!e.target.closest("button"))onSelect(r)};
   line.ondblclick=()=>onDetails(r);parent.append(line);continue;
  }
  const tile=el("button","card edhrec-tile"+(active?" edhrec-selected":""));tile.type="button";tile.dataset.cardName=r.name;
  tile.setAttribute("aria-label",r.name);tile.setAttribute("aria-pressed",String(active));tile.title=r.name;
  tile.append(r.card?image(r.card):el("div","placeholder",r.name));
  if(view==="Griglia dettagliata"){
   const caption=add(el("div","card-caption edhrec-caption"),el("strong","",r.name));
   for(const line of edhrecMetricLines(r,suggest))caption.append(el("small","",line));
   tile.append(caption);
  }
  tile.onclick=()=>onSelect(r);tile.ondblclick=()=>onDetails(r);
  parent.append(tile);
 }
}
function statsDialog(){
 const current=deck,p=openModal("EDHREC e statistiche"),tabs=el("div","tabs"),container=el("div");
 add(p,tabs,container);let data=null,pending=null,active="local";
 const states={comparison:{query:"",type:"Tutte",presence:"Tutte",view:"Elenco",selected:null},suggestions:{query:"",type:"Tutte",view:"Elenco",selected:null}};
 function local(){active="local";container.replaceChildren();const m=deck.metrics;add(container,add(el("div","metrics"),metric("Carte",m.total),metric("Terre",m.lands),metric("MV medio",m.avg.toFixed(2)),metric("Possedute",m.covered),metric("Valore",deck.value.price)),el("h3","","Curva di mana"));const max=Math.max(1,...Object.values(m.curve));for(let i=0;i<8;i++){const pr=el("progress","bar");pr.max=max;pr.value=m.curve[i]||0;add(container,add(el("div","chartrow"),el("span","",i===7?"7+":String(i)),pr,el("span","",String(pr.value))))}add(container,el("h3","","Distribuzione tipi"));for(const [k,v] of Object.entries(m.types))add(container,el("p","",k+" · "+v))}
 async function edh(mode,force=false){
  active=mode;const st=states[mode],suggest=mode==="suggestions";
  container.replaceChildren(el("p","muted","Caricamento EDHREC e dati carte…"));
  try{
   if(force||!data){
    if(!pending)pending=api("/decks/"+current.id+"/edhrec"+(force?"?force=true":"")).finally(()=>{pending=null});
    data=await pending;
    for(const key of Object.keys(states))states[key].view=data.views?.[key]||states[key].view;
   }
  }catch(err){if(active===mode)container.replaceChildren(el("p","error",err.message),button("Riprova",()=>edh(mode,true)));return}
  if(active!==mode)return;
  container.replaceChildren();
  const q=input("search",st.query,"Filtra nome"),type=select(comparisonTypes,st.type),view=select(layouts.view,st.view);
  const presence=select(["Tutte","Già nel mazzo","Suggerite assenti","Mie carte senza dato EDHREC"],st.presence||"Tutte");
  const rows=el("div"),actions=el("div","toolbar"),info=el("p","muted");
  add(container,el("p","muted",data.source+" · "+(data.total??"—")+" mazzi"),add(el("div","toolbar"),q,type,suggest?null:presence,label("Vista",view),button("Aggiorna",()=>edh(mode,true))),info,actions,rows);
  const choose=r=>{st.selected=r.name;for(const node of rows.children){const selected=node.dataset.cardName===r.name;node.classList.toggle("edhrec-selected",selected);if(node.tagName==="BUTTON")node.setAttribute("aria-pressed",String(selected))}renderActions(r)};
  const details=r=>{if(!r?.card)return;st.selected=r.name;const panel=el("div","details");container.replaceChildren(button("← Torna ai risultati",()=>edh(mode)),panel);renderDetails(panel,{card:r.card,owned:r.owned},true)};
  let adding=false;
  async function addCard(r){
   if(!r?.card||adding)return;adding=true;
   try{deck=await api("/decks/"+current.id+"/entries","PUT",{card_id:r.card.id,zone:"Mazzo",quantity:1});
    data.suggestions=data.suggestions.filter(x=>x.name!==r.name);
    const match=data.comparison.find(x=>x.name===r.name);if(match)match.in_deck=1;
    st.selected=null;renderDeck();if(active===mode)render();toast("Carta aggiunta");
   }finally{adding=false}
  }
  function render(){
   const subset=data[mode].filter(r=>r.name.toLowerCase().includes(st.query.toLowerCase())&&cardTypeMatch(r.card||{},st.type)&&
    (suggest||st.presence==="Tutte"||st.presence==="Già nel mazzo"&&r.in_deck>0||st.presence==="Suggerite assenti"&&!r.in_deck||st.presence==="Mie carte senza dato EDHREC"&&r.in_deck>0&&r.pct==null));
   const chosen=subset.find(r=>r.name===st.selected);
   if(!chosen)st.selected=null;
   info.textContent=subset.length+" carte · — = dato assente, non 0%";
   renderActions(chosen);
   renderEdhrecCards(rows,subset,st.view,suggest,st.selected,choose,details,addCard);
  }
  function renderActions(chosen){
   actions.replaceChildren();
   const detailButton=button("Dettagli carta",()=>details(chosen));detailButton.disabled=!chosen?.card;actions.append(detailButton);
   if(suggest){const b=button("+ Aggiungi al Main",()=>addCard(chosen),"primary");b.disabled=!chosen?.card;actions.append(b)}
  }
  q.oninput=()=>{st.query=q.value;render()};type.onchange=()=>{st.type=type.value;render()};presence.onchange=()=>{st.presence=presence.value;render()};
  view.onchange=async()=>{st.view=view.value;render();try{await api("/edhrec/view","PUT",{mode,view:st.view})}catch(err){toast(err.message,true)}};
  render();
 }
 add(tabs,button("Compare",()=>compareDialog(current)),button("Statistiche",local),button("EDHREC confronto",()=>edh("comparison")),button("EDHREC suggerimenti",()=>edh("suggestions")));local();
}
const comparisonScopes=["Main + Commander","Tutte le zone","Main","Commander","Sideboard","Companion","Maybeboard"];
const comparisonTypes=["Tutte","Creature","Artefatti","Incantesimi","Istantanei","Stregonerie","Planeswalker","Terre","Battaglie","Altro"];
const comparisonTypeMap={Creature:"Creature",Artefatti:"Artifact",Incantesimi:"Enchantment",Istantanei:"Instant",Stregonerie:"Sorcery",Planeswalker:"Planeswalker",Terre:"Land",Battaglie:"Battle"};
function cardTypeMatch(c,t){if(t==="Tutte")return true;const heads=(c.type||"").split(" // ").map(x=>x.split(" — ")[0]).join(" ").split(/\s+/);return t==="Altro"?!Object.values(comparisonTypeMap).some(x=>heads.includes(x)):heads.includes(comparisonTypeMap[t])}
function identityPips(c){const node=el("span","mana identity-pips");const ids=[..."WUBRG"].filter(x=>(c.colors||"").includes(x));if(!ids.length)ids.push("C");node.setAttribute("aria-label","Identità: "+ids.join(" "));for(const x of ids)node.append(el("span","pip "+x,x));return node}
const commanderViews=["Elenco","Griglia","Griglia dettagliata"];
function typicalCmds(source){return source.commanders||source.entries.filter(e=>e.zone==="Comandante").flatMap(e=>Array(e.quantity).fill(e.card.id))}
