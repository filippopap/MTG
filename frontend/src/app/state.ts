import { Injectable, TemplateRef, signal } from '@angular/core';
import {VERSION} from './version';
export const ZONES = {Mazzo:'Main',Sideboard:'Sideboard',Comandante:'Commander',Companion:'Companion',Maybeboard:'Maybeboard'};
export const FORMATS=['Commander','Modern','Standard','Pioneer','Pauper','Legacy','Vintage','Brawl','Casual'];
export const VIEWS=['Elenco dettagliato','Elenco compatto','Griglia','Griglia dettagliata'];
export const LAYOUTS:Record<string,string[]>={view:VIEWS,group:['Default','Tipo','Sottotipo','Mana value','Colore'],sort:['Nome','Mana value','Prezzo','Rarità','Colore'],direction:['Crescente','Decrescente']};
export const COLUMNS=['#0','Q.tà','Nome','Tipo','Possedute','Cardmarket €','Game Changer','Foil €','Stampa','Rarità','MV'];
export const TYPES=['Tutte','Creature','Artefatti','Incantesimi','Istantanei','Stregonerie','Planeswalker','Terre','Battaglie','Altro'];
const typeMap:Record<string,string>={Creature:'Creature',Artefatti:'Artifact',Incantesimi:'Enchantment',Istantanei:'Instant',Stregonerie:'Sorcery',Planeswalker:'Planeswalker',Terre:'Land',Battaglie:'Battle'};
export const SCOPES=['Main + Commander','Tutte le zone','Main','Commander','Sideboard','Companion','Maybeboard'];
export function typeMatch(c:any,t:string){if(t==='Tutte')return true;const heads=(c?.type||'').split(' // ').map(x=>x.split(' — ')[0]).join(' ').split(/\s+/);return t==='Altro'?!Object.values(typeMap).some(x=>heads.includes(x)):heads.includes(typeMap[t])}
export function price(c:any,foil=false){const n=foil?c?.price_foil_eur:c?.price_eur;return n==null||n===''?'—':Number(n).toLocaleString('it-IT',{style:'currency',currency:'EUR'})}
export function params(values:Record<string,any>){const q=new URLSearchParams();for(const [k,v] of Object.entries(values)){if(v==null)continue;for(const x of Array.isArray(v)?v:[v])q.append(k,String(x))}return '?'+q.toString()}
export function matches(e:any,q:string){return (e.card?.name+' '+(e.card?.type||'')).toLowerCase().includes(q.toLowerCase())}
export interface MenuItem {label:string;run:()=>any;disabled?:boolean;danger?:boolean}
export interface Field {key:string;label:string;type?:'text'|'number'|'select'|'checkbox'|'textarea';values?:string[];min?:number;max?:number}
interface Dialog {title:string;kind:'template'|'form'|'detail';template?:TemplateRef<any>;data?:any;fields?:Field[];submit?:(v:any)=>any;submitLabel?:string}
@Injectable({providedIn:'root'})
export class Studio {
 version=signal(VERSION);auth=signal(false); user=signal(""); owner=signal(false); expanded=signal(false); practiceCommanders=signal<string[]>([]); ready=signal(false); busy=signal(0); notice=signal(''); error=signal(false);
 page=signal('dashboard'); deck=signal<any>(null); deckList=signal<any[]>([]); catalog=signal(0);
 dialogs=signal<Dialog[]>([]); menu=signal<{x:number;y:number;title:string;items:MenuItem[]}|null>(null);
 preview=signal<{card:any;x:number;y:number}|null>(null);
 private noticeTimer:any;
 async api(path:string,method='GET',data?:any):Promise<any>{
  this.busy.update(n=>n+1);
  try{
   const res=await fetch('/api'+path,{method,credentials:'same-origin',headers:{'X-MTG-Request':'1',...(method==='GET'?{}:{'Content-Type':'application/json'})},...(method==='GET'?{}:{body:JSON.stringify(data??{})})});
   const result=await res.json().catch(()=>({detail:'Risposta del server non valida.'}));
   if(!res.ok){if(res.status===401&&path!=='/login'&&path!=='/register'){this.auth.set(false);this.dialogs.set([]);this.menu.set(null)}throw Error(result.detail||'Operazione non riuscita')}
   return result;
  }finally{this.busy.update(n=>Math.max(0,n-1))}
 }
 async run(fn:()=>any){try{return await fn()}catch(e:any){this.toast(e?.message||String(e),true);return undefined}}
 toast(message:string,error=false){this.notice.set(message);this.error.set(error);clearTimeout(this.noticeTimer);this.noticeTimer=setTimeout(()=>this.notice.set(''),6000)}
 private session(s:any){if(s.version)this.version.set(s.version);this.auth.set(s.authenticated);this.user.set(s.username||'');this.owner.set(!!s.owner)}
 async init(){await this.run(async()=>{this.session(await this.api('/session'));await this.loadDecks()});this.ready.set(true)}
 async login(username:string,password:string,register=false){this.session(await this.api(register?'/register':'/login','POST',{username,password}));this.deck.set(null);this.navigate('dashboard');await this.loadDecks()}
 async logout(){await this.run(async()=>{this.session(await this.api('/logout','POST'));this.deck.set(null);this.navigate('dashboard');await this.loadDecks()})}
 navigate(page:string){this.expanded.set(false);this.menu.set(null);this.preview.set(null);this.dialogs.set([]);this.page.set(page);window.scrollTo(0,0)}
 async getView(section:string,fallback:string){return (await this.api('/preferences'+params({section}))).view||fallback}
 saveView(section:string,view:string){this.run(()=>this.api('/preferences','PUT',{section,view}))}
 async loadDecks(){const d=await this.api('/decks');this.deckList.set(d.decks);this.catalog.set(d.catalog)}
 async openDeck(id:number){this.deck.set(await this.api('/decks/'+id));this.navigate('editor')}
 async refreshDeck(){if(this.deck())this.deck.set(await this.api('/decks/'+this.deck().id))}
 open(title:string,template:TemplateRef<any>,data?:any){this.preview.set(null);this.menu.set(null);this.dialogs.update(d=>[...d,{title,kind:'template',template,data}])}
 form(title:string,fields:Field[],data:any,submit:(v:any)=>any,submitLabel='Salva'){this.menu.set(null);this.dialogs.update(d=>[...d,{title,kind:'form',fields,data:{...data},submit,submitLabel}])}
 detail(e:any){if(!e.card||e.card.unresolved){this.toast('Dati carta non disponibili',true);return}this.menu.set(null);this.preview.set(null);this.dialogs.update(d=>[...d,{title:e.card.name,kind:'detail',data:e}])}
 close(){this.dialogs.update(d=>d.slice(0,-1));this.menu.set(null)}
 context(ev:any,title:string,items:MenuItem[]){this.preview.set(null);this.menu.set({x:ev.clientX||20,y:ev.clientY||20,title,items})}
 async choose(item:MenuItem){this.menu.set(null);if(!item.disabled)await this.run(item.run)}
 async deckForm(existing?:any){this.form(existing?'Rinomina / formato':'Nuovo mazzo',[{key:'name',label:'Nome'},{key:'format',label:'Formato',type:'select',values:FORMATS}],{name:existing?.name||'',format:existing?.format||'Commander'},async v=>{const d=await this.api('/decks'+(existing?'/'+existing.id:''),existing?'PUT':'POST',v);this.close();await this.openDeck(d.id);await this.loadDecks()})}
 async duplicate(d:any){const r=await this.api('/decks/'+d.id+'/duplicate','POST');await this.openDeck(r.id);await this.loadDecks()}
 deleteDeck(d:any){this.form('Elimina '+d.name,[],{},async()=>{await this.api('/decks/'+d.id,'DELETE');this.navigate('dashboard');await this.loadDecks()},'Elimina definitivamente')}
 async updateCatalog(){const r=await this.api('/catalog/update','POST');this.toast(r.message);const poll=async()=>{try{const d=await this.api('/catalog/status');this.catalog.set(d.count);this.toast(d.message,!!d.error);if(d.running&&this.auth())setTimeout(poll,2000)}catch(e:any){this.toast(e.message,true)}};if(r.running)setTimeout(poll,2000)}
}

export function compactSummary(rows:any[],columns:string[]){let qty=0,known=0,total=0;for(const e of rows){const q=Number(e.quantity??1);qty+=q;const n=e.card?.price_eur;if(n!=null&&n!==''&&Number.isFinite(Number(n))&&Number(n)>=0){known+=q;total+=Number(n)*q}}return String(qty)+(columns.includes('Cardmarket €')?' · '+(known?price({price_eur:total}):'—')+(known>0&&known<qty?' (parz.)':''):'')}
