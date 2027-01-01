import { Injectable, computed, signal } from '@angular/core';

export interface LifePlayer {
  name: string;
  life: number;
  color: string;
  background: string;
  deckId: number | null;
  commanders: string[];
  commanderArt: string;
  damage: Record<string, number>;
}
interface LifeState { players: LifePlayer[]; startingLife: number; count: number }
const STORAGE_KEY = 'mtg-life-counter-v1';
const HISTORY_KEY = 'mtg-life-counter-undo-v1';
const LEGACY_COLORS = ['#274f60','#6e3d52','#305d49','#765423','#484c83','#3e586e'];
export const LIFE_COLORS = ['#0058db','#c51652','#007e43','#d54d00','#731acc','#008aab','#e9b900','#ef3d8d','#132135','#efefef'];
const newColor = (color:string) => LEGACY_COLORS.includes(color) ? LIFE_COLORS[LEGACY_COLORS.indexOf(color)] : color;
const clamp = (n:number) => Math.max(-9999,Math.min(9999,n));
const makePlayer = (i:number,life:number):LifePlayer => ({name:'Giocatore '+(i+1),life,color:LIFE_COLORS[i],background:'',deckId:null,commanders:[],commanderArt:'',damage:{}});
const initial = ():LifeState => ({count:4,startingLife:40,players:Array.from({length:4},(_,i)=>makePlayer(i,40))});
const validColor = (c:unknown):c is string => typeof c==='string' && /^#[0-9a-f]{6}$/i.test(c);
const validArt = (url:unknown):url is string => typeof url==='string' && (url===''||(/^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/.test(url)&&url.length<=350000)||/^https?:\/\//i.test(url)||/^\/api\/cards\/[^/]+\/image(?:\?.*)?$/.test(url));
function validate(raw:any):LifeState|null {
  try {
    if(Number.isInteger(raw?.count)&&raw.count>=2&&raw.count<=6&&[20,30,40].includes(raw.startingLife)&&Array.isArray(raw.players)&&raw.players.length===raw.count&&raw.players.every((p:any)=>typeof p.name==='string'&&Number.isSafeInteger(p.life)&&Math.abs(p.life)<=9999)) {
      return {count:raw.count,startingLife:raw.startingLife,players:raw.players.map((p:any,i:number)=>({
        ...makePlayer(i,p.life),name:p.name.slice(0,100),color:validColor(p.color)?(raw.paletteVersion===2?p.color:newColor(p.color)):LIFE_COLORS[i],
        background:validArt(p.background)?p.background:'',deckId:Number.isSafeInteger(p.deckId)&&p.deckId>0?p.deckId:null,
        commanders:Array.isArray(p.commanders)?p.commanders.filter((n:unknown)=>typeof n==='string').slice(0,2).map((n:string)=>n.slice(0,160)):[],
        commanderArt:validArt(p.commanderArt)?p.commanderArt:'',
        damage:Object.fromEntries(Object.entries(p.damage||{}).filter(([k,v])=>/^[0-5]:.{1,160}$/.test(k)&&Number.isSafeInteger(v)&&Number(v)>0&&Number(v)<=9999))
      }))};
    }
  } catch {}
  return null;
}
function restore():LifeState {
  try{return validate(JSON.parse(localStorage.getItem(STORAGE_KEY)||'null'))||initial();}catch{return initial();}
}
function stamp(value:string):number {let hash=2166136261;for(let i=0;i<value.length;i++)hash=Math.imul(hash^value.charCodeAt(i),16777619);return hash>>>0;}
function restoreHistory():LifeState[] {
  try{const raw=JSON.parse(localStorage.getItem(HISTORY_KEY)||'null');
    return raw?.stamp===stamp(localStorage.getItem(STORAGE_KEY)||'')&&Array.isArray(raw.history)?raw.history.slice(-20).map(validate).filter((s:LifeState|null):s is LifeState=>!!s):[];
  }catch{return [];}
}

@Injectable({providedIn:'root'})
export class LifeCounterService {
  private state = signal(restore());
  readonly count = computed(()=>this.state().count);
  readonly startingLife = computed(()=>this.state().startingLife);
  readonly players = computed(()=>this.state().players);
  private history:LifeState[]=restoreHistory();
  readonly saved=signal(true);
  readonly canUndo=signal(this.history.length>0);
  constructor(){this.save(this.state());}
  private commit(next:LifeState) {
    this.history.push(this.state());if(this.history.length>100)this.history.shift();
    this.canUndo.set(true);this.save(next);this.saveHistory();
  }
  private save(next:LifeState) {
    this.state.set(next);try{localStorage.setItem(STORAGE_KEY,JSON.stringify({...next,paletteVersion:2}));this.saved.set(true);}catch{this.saved.set(false);}
  }
  private saveHistory(){
    try {
      // Current match always has priority over the optional history quota.
      const list=this.history.slice(-20).map(state=>({...state,paletteVersion:2}));
      while(list.length&&JSON.stringify(list).length>600000)list.shift();
      localStorage.setItem(HISTORY_KEY,JSON.stringify({stamp:stamp(localStorage.getItem(STORAGE_KEY)||''),history:list}));
    } catch {try{localStorage.removeItem(HISTORY_KEY);}catch{}}
  }
  private update(index:number,fn:(p:LifePlayer)=>LifePlayer) {
    const s=this.state();if(!s.players[index])return;
    this.commit({...s,players:s.players.map((p,i)=>i===index?fn(p):p)});
  }
  setLife(index:number,life:number) {
    if(!Number.isSafeInteger(life)||!this.players()[index]||this.players()[index].life===clamp(life))return;
    this.update(index,p=>({...p,life:clamp(life)}));
  }
  changeLife(index:number,delta:number) {
    const p=this.players()[index];if(p&&Number.isSafeInteger(delta))this.setLife(index,p.life+delta);
  }
  setName(index:number,name:string) {
    const clean=name.trim().slice(0,100)||'Giocatore '+(index+1);
    if(this.players()[index]?.name!==clean)this.update(index,p=>({...p,name:clean}));
  }
  setColor(index:number,color:string) {if(validColor(color))this.update(index,p=>({...p,color,background:''}));}
  setBackground(index:number,url:string) {if(validArt(url))this.update(index,p=>({...p,background:url}));}
  replaceArt(index:number,original:string,data:string) {
    if(!validArt(data)||!data.startsWith('data:'))return;
    const state=this.state(),p=state.players[index];if(!p||p.background!==original)return;
    this.save({...state,players:state.players.map((old,i)=>i===index?{...old,background:data,commanderArt:old.commanderArt===original?data:old.commanderArt}:old)});this.saveHistory();
  }
  setDeck(index:number,deck:{id:number;commanders:string[];commander_art?:string}|null) {
    this.update(index,p=>{
      const commanders=deck?.commanders?.slice(0,2)||[], commanderArt=validArt(deck?.commander_art)?deck!.commander_art!:'';
      return {...p,deckId:deck?.id??null,commanders,commanderArt,name:commanders.join(' / ')||'Giocatore '+(index+1),background:commanderArt||p.background};
    });
  }
  setManualCommanders(index:number,names:string[]) {
    const p=this.players()[index];if(!p)return;
    const commanders=names.map(n=>n.trim().slice(0,160)).filter(Boolean).slice(0,2);
    if(new Set(commanders.map(n=>n.toLowerCase())).size!==commanders.length||commanders.some(n=>n.toLowerCase()==='commander'))return;
    if(p.deckId===null&&JSON.stringify(p.commanders)===JSON.stringify(commanders))return;
    const name=commanders.join(' / ')||(p.name===p.commanders.join(' / ')?'Giocatore '+(index+1):p.name);
    this.update(index,old=>({...old,deckId:null,commanders,commanderArt:'',name}));
  }
  sources(victim:number):{key:string;label:string;seat:number;total:number;own:boolean;unassigned:boolean;assignable:number}[] {
    const players=this.players(),target=players[victim];if(!target)return [];
    // The owner identifies the commander; its current controller is irrelevant.
    // Keep the victim's own commander(s) last, after the opponents.
    const order=[...players.keys()].filter(i=>i!==victim).concat(victim);
    const result=order.flatMap(i=>{
      const p=players[i],generic=i+':Commander';
      return (p.commanders.length?p.commanders:['Commander']).map(name=>{
        const key=i+':'+name;
        return {key,label:name==='Commander'?p.name:name,seat:i+1,total:target.damage[key]||0,own:i===victim,unassigned:false,assignable:name==='Commander'?0:target.damage[generic]||0};
      });
    });
    for(const [key,total] of Object.entries(target.damage))if(!result.some(s=>s.key===key)){
      const [seat,...name]=key.split(':'),index=Number(seat),unassigned=name.join(':')==='Commander'&&!!players[index]?.commanders.length;
      result.push({key,seat:index+1,label:unassigned?'Danni non attribuiti':name.join(':')+' (precedente)',total,own:index===victim,unassigned,assignable:0});
    }
    return result;
  }
  // Existing generic damage cannot be guessed when the commander(s) are named later.
  // Transfer it to the correct commander without changing the existing life total.
  attributeCommanderDamage(victim:number,key:string,amount:number) {
    const source=this.sources(victim).find(s=>s.key===key);
    if(!source||!source.assignable||!Number.isSafeInteger(amount)||amount<=0)return;
    const actual=Math.min(amount,source.assignable,9999-source.total);
    if(actual<=0)return;
    const generic=(source.seat-1)+':Commander';
    this.update(victim,p=>{
      const damage={...p.damage};damage[key]=source.total+actual;
      const remaining=source.assignable-actual;if(remaining)damage[generic]=remaining;else delete damage[generic];
      return {...p,damage};
    });
  }
  changeCommanderDamage(victim:number,key:string,delta:number) {
    const source=this.sources(victim).find(s=>s.key===key);
    if(!source||!Number.isSafeInteger(delta)||delta===0||(source.unassigned&&delta>0))return;
    const total=Math.max(0,Math.min(9999,source.total+delta)),actual=total-source.total;
    if(actual===0)return;
    this.update(victim,p=>{
      const damage={...p.damage};if(total)damage[key]=total;else delete damage[key];
      return {...p,life:clamp(p.life-actual),damage};
    });
  }
  commanderDefeat(index:number) {return this.sources(index).some(s=>!s.unassigned&&s.total>=21);}
  newGame(count:number,startingLife:number) {
    if(!Number.isInteger(count)||count<2||count>6||![20,30,40].includes(startingLife))return;
    const old=this.state();
    this.commit({count,startingLife,players:Array.from({length:count},(_,i)=>({...makePlayer(i,startingLife),...old.players[i],life:startingLife,damage:{}}))});
  }
  undo() {const previous=this.history.pop();if(previous)this.save(previous);this.canUndo.set(this.history.length>0);this.saveHistory();}
}
