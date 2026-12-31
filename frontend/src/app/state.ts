import { Injectable, TemplateRef, signal, effect } from '@angular/core';
import {VERSION} from './version';
export const ZONES = {Mazzo:'Main',Sideboard:'Sideboard',Comandante:'Commander',Companion:'Companion',Maybeboard:'Maybeboard'};
export const FORMATS=['Commander','Modern','Standard','Pioneer','Pauper','Legacy','Vintage','Brawl','Casual'];
export const VIEWS=['Elenco dettagliato','Elenco compatto','Griglia','Griglia dettagliata'];
export const LAYOUTS:Record<string,string[]>={view:VIEWS,group:['Nessuno','Default','Tipo','Sottotipo','Mana value','Colore','Etichetta'],sort:['Nome','Mana value','Prezzo','Rarità','Colore'],direction:['Crescente','Decrescente']};
export const COLUMNS=['#0','Q.tà','Nome','Tipo','Possedute','Cardmarket €','Game Changer','Foil €','Stampa','Rarità','MV'];
export const TYPES=['Tutte','Creature','Artefatti','Incantesimi','Istantanei','Stregonerie','Planeswalker','Terre','Battaglie','Altro'];
const typeMap:Record<string,string>={Creature:'Creature',Artefatti:'Artifact',Incantesimi:'Enchantment',Istantanei:'Instant',Stregonerie:'Sorcery',Planeswalker:'Planeswalker',Terre:'Land',Battaglie:'Battle'};
export const SCOPES=['Main + Commander','Tutte le zone','Main','Commander','Sideboard','Companion','Maybeboard'];
export function typeMatch(c:any,t:string){if(t==='Tutte')return true;const heads=(c?.type||'').split(' // ').map(x=>x.split(' — ')[0]).join(' ').split(/\s+/);return t==='Altro'?!Object.values(typeMap).some(x=>heads.includes(x)):heads.includes(typeMap[t])}
export function canCommand(c:any){return !!c?.id&&!c.unresolved&&c.legalities?.commander==="legal"&&((c.type||"").split(" // ")[0].includes("Legendary")&&(/Creature|Background/.test((c.type||"").split(" // ")[0]))||/can be your commander/i.test(c.oracle||""))}
export function needsCommanderChoice(c:any){const type=(c?.type||'').split(' // ')[0],kw=(c?.keywords||[]).map((v:string)=>v.toLowerCase()),oracle=(c?.oracle||'').replace(/’/g,"'");return /Legendary Enchantment.*Background|Time Lord Doctor/.test(type)||kw.some((v:string)=>['partner','partner with','friends forever','choose a background',"doctor's companion"].includes(v))||/^(?:Partner(?: with .+)?|Friends forever|Choose a Background|Doctor's companion)(?:\s*\(|\s*$|\s*—)/im.test(oracle)}
export function detailKey(e:any){return String(e?.uid??e?.key??((e?.zone||'')+':'+(e?.card?.id||e?.card?.name||'')))}
export function detailRows(rows:any[]){return rows.flatMap(e=>e.partners?.length?e.partners.map((card:any)=>({card})): [e]).filter(e=>e.card&&!e.card.unresolved)}

export function price(c:any,foil=false){const n=foil?c?.price_foil_eur:c?.price_eur;return n==null||n===''?'—':Number(n).toLocaleString('it-IT',{style:'currency',currency:'EUR'})}
export function params(values:Record<string,any>){const q=new URLSearchParams();for(const [k,v] of Object.entries(values)){if(v==null)continue;for(const x of Array.isArray(v)?v:[v])q.append(k,String(x))}return '?'+q.toString()}
export function matches(e:any,q:string){return (e.card?.name+' '+(e.card?.type||'')).toLowerCase().includes(q.toLowerCase())}
export interface MenuItem {label:string;run?:()=>any;children?:MenuItem[];disabled?:boolean;danger?:boolean}
export interface Field {key:string;label:string;type?:'text'|'number'|'select'|'checkbox'|'textarea'|'password';autocomplete?:string;values?:string[];min?:number;max?:number}
interface Dialog {sequence?:any[];title:string;kind:'template'|'form'|'detail';template?:TemplateRef<any>;data?:any;fields?:Field[];submit?:(v:any)=>any;submitLabel?:string}
@Injectable({providedIn:'root'})
export class Studio {
 version=signal(VERSION);profile=signal("standard");guests=signal(true);registration=signal(true);auth=signal(false); user=signal(""); owner=signal(false); administrator=signal(false); expanded=signal(false); practiceCommanders=signal<string[]>([]); practiceMounted=signal(false); practiceRequest=signal<{deck?:number;commanders?:string[]}|null>(null); ready=signal(false); busy=signal(0); notice=signal(''); error=signal(false);
 visibilityBusy=signal<Set<number>>(new Set());
 deckStats=signal<any>(null);collectionRevision=signal(0);
 page=signal('dashboard'); folders=signal<any[]>([]); researchSeed=signal<any>(null); typicalSeed=signal<any[]>([]); catalogCards=signal<Record<string,any>>({}); tagPatches=signal<Record<string,any>>({}); historyBack=signal<any[]>([]); historyForward=signal<any[]>([]); deck=signal<any>(null); deckList=signal<any[]>([]); catalog=signal(0);
 dialogs=signal<Dialog[]>([]); menu=signal<{x:number;y:number;title:string;items:MenuItem[]}|null>(null);
 preview=signal<{card:any;x:number;y:number;reason?:string}|null>(null);
 constructor(){
  effect(onCleanup=>{
   const d=this.deck();if(this.page()!=='editor'||d?.analysis?.bracket_auto?.state!=='pending')return;
   let stopped=false,timer:any,errors=0;
   const tick=async()=>{try{const r=await this.api('/decks/'+d.id+'/analysis/status','GET',undefined,true);if(stopped)return;if(r.fingerprint!==d.analysis.scores.fingerprint){this.run(()=>this.refreshDeck());return}if(r.state==='pending'){timer=setTimeout(tick,2000);return}if(r.analysis)this.deck.update(current=>current===d&&current.analysis?.scores?.fingerprint===r.fingerprint?{...current,analysis:r.analysis}:current)}catch{if(!stopped){if(++errors<3)timer=setTimeout(tick,5000);else this.deck.update(current=>current===d?{...current,analysis:{...current.analysis,bracket_auto:{state:'failed',error:'Connessione non disponibile. Riapri il mazzo per aggiornare.'}}}:current)}}};
   timer=setTimeout(tick,2000);onCleanup(()=>{stopped=true;clearTimeout(timer)});
  });
  effect(onCleanup=>{if(this.page()!=='my-decks'||!this.deckList().some(d=>d.assessment?.bracket_auto?.state==='pending'))return;let stopped=false,timer:any;const tick=async()=>{try{await this.loadDecks(true)}catch{if(!stopped)timer=setTimeout(tick,7000)}};timer=setTimeout(tick,6000);onCleanup(()=>{stopped=true;clearTimeout(timer)})});
 }
 private noticeTimer:any;
 async api(path:string,method='GET',data?:any,background=false):Promise<any>{
  if(!background)this.busy.update(n=>n+1);
  try{
   const res=await fetch('/api'+path,{method,credentials:'same-origin',headers:{'X-MTG-Request':'1',...(method==='GET'?{}:{'Content-Type':'application/json'})},...(method==='GET'?{}:{body:JSON.stringify(data??{})})});
   const result=await res.json().catch(()=>({detail:'Risposta del server non valida.'}));
   if(!res.ok){if(res.status===401&&path!=='/login'&&path!=='/register'){this.auth.set(false);this.owner.set(false);this.administrator.set(false);this.practiceMounted.set(false);this.practiceRequest.set(null);this.dialogs.set([]);this.menu.set(null);this.deck.set(null);this.deckList.set([]);this.historyBack.set([]);this.historyForward.set([]);if(!this.guests()||['my-decks','admin-decks','editor'].includes(this.page()))this.navigate('login',false)}throw Error(result.detail||'Operazione non riuscita')}
   return result;
  }finally{if(!background)this.busy.update(n=>Math.max(0,n-1))}
 }
 async run(fn:()=>any){try{return await fn()}catch(e:any){this.toast(e?.message||String(e),true);return undefined}}
 toast(message:string,error=false){this.notice.set(message);this.error.set(error);clearTimeout(this.noticeTimer);this.noticeTimer=setTimeout(()=>this.notice.set(''),6000)}
 private session(s:any){this.deckStats.set(null);if(s.version)this.version.set(s.version);this.profile.set(s.profile||"standard");this.guests.set(s.guests!==false);this.registration.set(s.registration!==false);this.auth.set(s.authenticated);this.user.set(s.username||'');this.owner.set(!!s.owner);this.administrator.set(!!s.administrator)}
 async init(){await this.run(async()=>{this.session(await this.api('/session'));if(this.auth()||this.guests())await this.loadDecks();else this.navigate('login',false)});this.ready.set(true)}
 async login(username:string,password:string,register=false){this.session(await this.api(register?'/register':'/login','POST',{username,password}));this.practiceMounted.set(false);this.practiceRequest.set(null);this.deck.set(null);this.catalogCards.set({});this.tagPatches.set({});this.historyBack.set([]);this.historyForward.set([]);this.researchSeed.set(null);this.typicalSeed.set([]);this.navigate('dashboard',false);await this.loadDecks()}
 async logout(){await this.run(async()=>{this.session(await this.api('/logout','POST'));this.practiceMounted.set(false);this.practiceRequest.set(null);this.deck.set(null);this.catalogCards.set({});this.tagPatches.set({});this.historyBack.set([]);this.historyForward.set([]);this.researchSeed.set(null);this.typicalSeed.set([]);this.navigate(this.guests()?'dashboard':'login',false);if(this.guests())await this.loadDecks();else this.deckList.set([])})}
 private snapshot(){return {page:this.page(),deck:this.deck(),research:this.researchSeed(),typical:this.typicalSeed(),practice:this.practiceCommanders()}}
 private detailSequence:any[]=[];
 setDetailSequence(rows:any[],e:any){this.detailSequence=detailRows(rows)}
 sequenceFor(e:any){return this.detailSequence.some(x=>detailKey(x)===detailKey(e))?this.detailSequence:[e]}
 navigate(page:string,record=true){if(!this.auth()&&(!this.guests()||page==='my-decks'||page==='admin-decks'))page='login';else if(page==='admin-decks'&&!this.administrator())page='dashboard';this.detailSequence=[];if(record&&page!==this.page()){this.historyBack.update(a=>[...a,this.snapshot()].slice(-30));this.historyForward.set([])}this.expanded.set(false);this.menu.set(null);this.preview.set(null);this.dialogs.set([]);if(page==='practice')this.practiceMounted.set(true);this.page.set(page);window.scrollTo(0,0)}
 requestPractice(request:{deck?:number;commanders?:string[]}){this.practiceRequest.set(request);this.navigate("practice")}
 back(){this.restore(this.historyBack,this.historyForward)}
 forward(){this.restore(this.historyForward,this.historyBack)}
 private restore(from:any,to:any){const a=from();if(!a.length)return;const x=a[a.length-1];to.update((v:any[])=>[...v,this.snapshot()]);from.set(a.slice(0,-1));this.deck.set(x.deck);this.researchSeed.set(x.research);this.typicalSeed.set(x.typical);this.practiceCommanders.set(x.practice);this.navigate(x.page,false)}
 openResearch(c:any){if(!c?.id||c.unresolved)return;this.researchSeed.set(c);this.navigate("research")}
 openTypical(cards:any[]){if(!cards.length||!cards.every(canCommand))return;this.typicalSeed.set(cards);this.navigate("typical")}
 cardLinks(e:any):MenuItem[]{const c=e.card||e;return [...(c?.id&&!c.unresolved&&!c.is_token?[{label:"Ricerca carta",run:()=>this.openResearch(c)},{label:"Aggiorna dati carta",run:()=>this.refreshCards([e])}]:[]),...(e.partners?.length&&e.partners.every(canCommand)?[{label:"Mazzo tipico (Partner)",run:()=>this.openTypical(e.partners)}]:canCommand(c)?[{label:"Mazzo tipico",run:()=>this.openTypical([c])}]:[])]}
 pricePatches=signal<Record<string,any>>({});
 private watchedPrices=new Map<Element,()=>any[]>();private visiblePrices=new Set<Element>();private priceObserver?:IntersectionObserver;private priceTimer:any;private priceInterval:any;private priceBusy=false;private priceRetry=new Map<string,number>();
 currentCard(c:any){if(!c?.id||c._partner_pair||c.is_token)return c;const n=this.catalogCards()[c.id];const raw=c._deck_art&&n?{...c,...n,...Object.fromEntries(["printing_id","images","face_names","art_crop","set","set_name","collector","artist","released_at","lang","url","rulings_uri","flavor_text","_deck_art"].filter(k=>k in c).map(k=>[k,c[k]]))}:n&&(!c.printing_id||c.printing_id===n.printing_id)?n:c;const tags=this.tagPatches()[c.id];const base=tags?{...raw,...tags}:raw;const p=this.pricePatches()[c.id];return p&&(Number(p.market_checked_at||0)>=Number(base.market_checked_at||0)||base.price_scope!=='oracle_min_positive')?{...base,...p}:base}
 watchPrice(el:Element,cards:()=>any[]){
  if(!this.priceObserver){this.priceObserver=new IntersectionObserver(entries=>{for(const e of entries){if(e.isIntersecting)this.visiblePrices.add(e.target);else this.visiblePrices.delete(e.target)}this.schedulePrices()});this.priceInterval=setInterval(()=>this.schedulePrices(),15000)}
  this.watchedPrices.set(el,cards);this.priceObserver.observe(el);
  return ()=>{this.priceObserver?.unobserve(el);this.watchedPrices.delete(el);this.visiblePrices.delete(el);if(!this.watchedPrices.size){clearInterval(this.priceInterval);clearTimeout(this.priceTimer);this.priceObserver?.disconnect();this.priceObserver=undefined}}
 }
 schedulePrices(){clearTimeout(this.priceTimer);this.priceTimer=setTimeout(()=>void this.flushPrices(),350)}
 private async flushPrices(){
  if(this.priceBusy||document.visibilityState==='hidden'||(!this.guests()&&!this.auth()))return;
  const now=Date.now()/1000,ids=new Set<string>();
  for(const el of this.visiblePrices){const cards=this.watchedPrices.get(el)?.()||[];for(const raw of cards){const c=this.currentCard(raw);if(!c?.id||c.unresolved||c.is_token||c._partner_pair||String(c.type||'').includes('Token'))continue;
   if((this.priceRetry.get(c.id)||0)>now)continue;
   const age=now-Number(c.market_checked_at||0),attempt=now-Number(c.price_attempted_at||0);
   if(attempt<3600)continue;
   if(c.price_scope!=='oracle_min_positive'||(Number(c.price_eur)>0?age>=604800:age>=3600))ids.add(c.id)
  }}
  const batch=[...ids].slice(0,60);if(!batch.length)return;
  this.priceBusy=true;for(const id of batch)this.priceRetry.set(id,now+60);
  try{const r=await this.api('/cards/prices/visible','POST',{ids:batch},true);
   if(r.retry){for(const id of batch)this.priceRetry.set(id,Date.now()/1000+10)}
   else if(r.cards?.length){this.pricePatches.update(old=>({...old,...Object.fromEntries(r.cards.map((p:any)=>[p.id,p]))}));}
  }catch{}finally{this.priceBusy=false;this.schedulePrices()}
 }
 pricedRows(rows:any[]){return rows.map(e=>({...e,card:this.currentCard(e.card)}))}
 sortPriceRows(rows:any[],layout:any){if(layout?.sort!=='Prezzo')return rows;return [...rows].sort((a,b)=>{const pa=this.currentCard(a.card)?.price_eur,pb=this.currentCard(b.card)?.price_eur,ka=pa!=null&&Number(pa)>0,kb=pb!=null&&Number(pb)>0;if(ka!==kb)return ka?-1:1;if(!ka)return String(a.card?.name).localeCompare(String(b.card?.name));return (layout.direction==='Decrescente'?-1:1)*(Number(pa)-Number(pb))||String(a.card?.name).localeCompare(String(b.card?.name))})}

 mergeCatalog(cards:any[]){this.tagPatches.update(old=>{const next={...old};for(const c of cards)if(Array.isArray(c.role_tags))delete next[c.id];return next});this.catalogCards.update(old=>({...old,...Object.fromEntries(cards.map(c=>[c.id,c]))}));this.pricePatches.update(old=>{const next={...old};for(const c of cards)if(Number(c.market_checked_at||0)>=Number(next[c.id]?.market_checked_at||0))delete next[c.id];return next})}
 async refreshCards(rows:any[]){const cards=rows.flatMap(e=>e.partners?.length?e.partners:[e.card||e]).filter(c=>c?.id&&!c.unresolved&&!c.is_token);const ids=[...new Set(cards.map(c=>c.id))];if(!ids.length)return;let n=0,partial=false;try{for(let i=0;i<ids.length;i+=200){const r=await this.api("/cards/refresh","POST",{ids:ids.slice(i,i+200)});this.mergeCatalog(r.cards);for(const c of cards){const fresh=r.cards.find((x:any)=>x.id===c.id&&(!c.printing_id||x.printing_id===c.printing_id));if(fresh)Object.assign(c,fresh)}n+=r.cards.length;partial||=!!r.error}this.toast(n+" / "+ids.length+" carte aggiornate"+(partial?" · parziale":""),partial)}catch(e:any){this.toast(e.message,true)}}
 async getView(section:string,fallback:string){return (await this.api('/preferences'+params({section}))).view||fallback}
 saveView(section:string,view:string){this.run(()=>this.api('/preferences','PUT',{section,view}))}
 async loadDecks(background=false){const page=this.page();const d=await this.api('/decks'+(page==='my-decks'?'?personal_stats=true':''),'GET',undefined,background);if(background&&page!==this.page())return;this.deckList.set(d.decks);this.folders.set(d.folders||[]);this.catalog.set(d.catalog);this.deckStats.set(d.statistics||null)}
 async openDeck(id:number){this.deck.set(await this.api('/decks/'+id));this.navigate('editor')}
 async refreshDeck(){if(this.deck())this.deck.set(await this.api('/decks/'+this.deck().id))}
 open(title:string,template:TemplateRef<any>,data?:any){this.preview.set(null);this.menu.set(null);this.dialogs.update(d=>[...d,{title,kind:'template',template,data}])}
 form(title:string,fields:Field[],data:any,submit:(v:any)=>any,submitLabel='Salva'){this.menu.set(null);this.dialogs.update(d=>[...d,{title,kind:'form',fields,data:{...data},submit,submitLabel}])}
 switchDetail(d:Dialog,e:any){d.data=e;d.title=e.card.name}
 detail(e:any,rows?:any[]){if(!e.card||e.card.unresolved){this.toast('Dati carta non disponibili',true);return}this.menu.set(null);this.preview.set(null);this.dialogs.update(d=>[...d,{title:e.card.name,kind:'detail',data:e,sequence:rows?detailRows(rows):this.sequenceFor(e)}])}
 close(){this.dialogs.update(d=>d.slice(0,-1));this.menu.set(null)}
 context(ev:any,title:string,items:MenuItem[]){this.preview.set(null);this.menu.set({x:ev.clientX||20,y:ev.clientY||20,title,items})}
 async choose(item:MenuItem){if(item.disabled)return;const m=this.menu();if(item.children?.length&&m){this.menu.set({...m,title:item.label,items:[{label:"‹ Indietro",run:()=>this.menu.set(m)},...item.children]});return}this.menu.set(null);if(item.run)await this.run(item.run)}
 canCollect(c:any){return this.auth()&&!!c?.id&&!c.unresolved&&!c.is_token&&!c._partner_pair}
 addToCollection(e:any){const c=e?.card||e;if(!this.canCollect(c))return;this.form('Aggiungi alla collezione · '+c.name,[{key:'quantity',label:'Quantità',type:'number',min:1,max:1000000}],{quantity:1},async v=>{const quantity=Number(v.quantity);if(!Number.isInteger(quantity)||quantity<1||quantity>1000000)throw Error('Quantità non valida.');const r=await this.api('/collection','POST',{card_id:c.id,quantity});if(e.card)e.owned=e.editor_entry?!!r.owned:r.owned;if(this.deck()?.entries?.some((x:any)=>x.card.id===c.id))this.deck.update(d=>({...d,entries:d.entries.map((x:any)=>x.card.id===c.id?{...x,owned:!!r.owned}:x)}));this.collectionRevision.update(n=>n+1);this.close();this.toast(c.name+' · '+quantity+' copie aggiunte alla collezione')},'Aggiungi')}
 accountForm(){this.form('Utente · '+this.user(),[{key:'current_password',label:'Password attuale',type:'password',autocomplete:'current-password'},{key:'new_password',label:'Nuova password (almeno 12 caratteri)',type:'password',autocomplete:'new-password'},{key:'confirm_password',label:'Conferma nuova password',type:'password',autocomplete:'new-password'}],{current_password:'',new_password:'',confirm_password:''},async v=>{if(v.new_password.length<12||v.new_password.length>256)throw Error('Usa da 12 a 256 caratteri.');if(v.new_password!==v.confirm_password)throw Error('Le nuove password non coincidono.');await this.api('/account/password','PUT',{current_password:v.current_password,new_password:v.new_password});this.close();this.toast('Password aggiornata. Le altre sessioni sono state disconnesse.')},'Cambia password')}
 declareBracket(d:any){if(!d.personal||d.format!=='Commander')return;const b=d.analysis?.brackets||d.assessment?.brackets;const choices=['Non dichiarato','1 · Exhibition','2 · Battlecruiser','3 · Clash','4 · High-Power','5 · Unlimited'];this.form('Bracket dichiarato · '+d.name,[{key:'bracket',label:'Scelta del proprietario',type:'select',values:choices}],{bracket:choices[b?.declared??0]},async v=>{const n=choices.indexOf(v.bracket);if(n<0)throw Error('Bracket non valido.');const updated=await this.api('/decks/'+d.id+'/bracket','PUT',{value:n||null});if(this.deck()?.id===d.id)this.deck.set(updated);this.close();await this.loadDecks();this.toast(n?'Bracket dichiarato salvato':'Dichiarazione rimossa')})}
 async deckForm(existing?:any){const fields:Field[]=[{key:'name',label:'Nome'},{key:'format',label:'Formato',type:'select',values:FORMATS}];if(this.auth()&&(!existing||existing.can_publish))fields.push({key:'public',label:'Mostra anche in Ricerca mazzo (pubblico)',type:'checkbox'});this.form(existing?'Rinomina / formato':'Nuovo mazzo',fields,{name:existing?.name||'',format:existing?.format||'Commander',public:!!existing?.public},async v=>{const data={...v};if(!this.auth()||(existing&&!existing.can_publish))delete data.public;const d=await this.api('/decks'+(existing?'/'+existing.id:''),existing?'PUT':'POST',data);this.close();await this.openDeck(d.id);await this.loadDecks()})}
 async visibility(d:any){if(!d.can_publish||this.visibilityBusy().has(d.id))return;const id=d.id;this.visibilityBusy.update(s=>new Set(s).add(id));try{await this.run(async()=>{const updated=await this.api('/decks/'+id+'/visibility','PUT',{public:!d.public});if(this.deck()?.id===id)this.deck.set(updated);await this.loadDecks();this.toast(updated.public?'Mazzo pubblico':'Mazzo privato')})}finally{this.visibilityBusy.update(s=>{const n=new Set(s);n.delete(id);return n})}}
 async duplicate(d:any){const r=await this.api('/decks/'+d.id+'/duplicate','POST');await this.openDeck(r.id);await this.loadDecks()}
 deleteDeck(d:any){this.form('Elimina '+d.name,[],{},async()=>{await this.api('/decks/'+d.id,'DELETE');if(this.deck()?.id===d.id)this.deck.set(null);this.navigate(this.page()==='my-decks'?'my-decks':this.page()==='deck-search'?'deck-search':d.personal?'my-decks':'deck-search');await this.loadDecks()},'Elimina definitivamente')}
 async updateCatalog(){const r=await this.api('/catalog/update','POST');this.toast(r.message);const poll=async()=>{try{const d=await this.api('/catalog/status');this.catalog.set(d.count);this.toast(d.message,!!d.error);if(d.running&&this.auth())setTimeout(poll,2000)}catch(e:any){this.toast(e.message,true)}};if(r.running)setTimeout(poll,2000)}
}

export function compactSummary(rows:any[],columns:string[]){let qty=0,known=0,total=0;for(const e of rows){const q=Number(e.quantity??1);qty+=q;const n=e.card?.price_eur;if(n!=null&&n!==''&&Number.isFinite(Number(n))&&Number(n)>=0){known+=q;total+=Number(n)*q}}return String(qty)+(columns.includes('Cardmarket €')?' · '+(known?price({price_eur:total}):'—')+(known>0&&known<qty?' (parz.)':''):'')}

/** Sum the exact catalog unit prices shown in a list, weighted by its quantities.
 * Unknown prices are excluded, never interpreted as zero. */
export function listValue(rows:any[],quantity:'quantity'|'owned'|'single'='quantity'){
 let copies=0,quoted=0,cents=0;
 for(const e of rows){const qty=quantity==='single'?1:Number(e[quantity]??1);if(!Number.isFinite(qty)||qty<0)continue;copies+=qty;const n=e.card?.price_eur;if(n!=null&&n!==''&&Number.isFinite(Number(n))&&Number(n)>=0){quoted+=qty;cents+=Math.round(Number(n)*100)*qty}}
 return {copies,quoted,amount:quoted?price({price_eur:cents/100}):'—',partial:quoted<copies};
}
