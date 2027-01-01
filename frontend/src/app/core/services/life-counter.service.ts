import { Injectable, computed, signal } from '@angular/core';

interface LifePlayer { name: string; life: number }
interface LifeState { players: LifePlayer[]; startingLife: number; count: number }
const STORAGE_KEY = 'mtg-life-counter-v1';
const makePlayers = (count: number, life: number) => Array.from({length:count}, (_,i)=>({name:'Giocatore '+(i+1),life}));
const initial = ():LifeState => ({count:4,startingLife:40,players:makePlayers(4,40)});

function restore():LifeState {
  try {
    const raw=JSON.parse(localStorage.getItem(STORAGE_KEY)||'null');
    if(Number.isInteger(raw?.count)&&raw.count>=2&&raw.count<=6&&[20,30,40].includes(raw.startingLife)&&
       Array.isArray(raw.players)&&raw.players.length===raw.count&&raw.players.every((p:any)=>typeof p.name==='string'&&Number.isSafeInteger(p.life)&&Math.abs(p.life)<=9999))
      return {count:raw.count,startingLife:raw.startingLife,players:raw.players.map((p:LifePlayer)=>({name:p.name.slice(0,30),life:p.life}))};
  } catch {}
  return initial();
}

@Injectable({providedIn:'root'})
export class LifeCounterService {
  private state = signal(restore());
  readonly count = computed(()=>this.state().count);
  readonly startingLife = computed(()=>this.state().startingLife);
  readonly players = computed(()=>this.state().players);
  private history:LifeState[]=[];
  readonly canUndo=signal(false);
  private commit(next:LifeState) {
    this.history.push(this.state());if(this.history.length>100)this.history.shift();
    this.canUndo.set(true);this.save(next);
  }
  private save(next:LifeState) {
    this.state.set(next);try{localStorage.setItem(STORAGE_KEY,JSON.stringify(next));}catch{}
  }
  changeLife(index:number,delta:number) {
    const s=this.state();if(!s.players[index]||!Number.isInteger(delta))return;
    this.commit({...s,players:s.players.map((p,i)=>i===index?{...p,life:Math.max(-9999,Math.min(9999,p.life+delta))}:p)});
  }
  setName(index:number,name:string) {
    const s=this.state();const clean=name.trim().slice(0,30)||'Giocatore '+(index+1);
    if(!s.players[index]||clean===s.players[index].name)return;
    this.commit({...s,players:s.players.map((p,i)=>i===index?{...p,name:clean}:p)});
  }
  newGame(count:number,startingLife:number) {
    if(!Number.isInteger(count)||count<2||count>6||![20,30,40].includes(startingLife))return;
    const old=this.state();
    this.commit({count,startingLife,players:makePlayers(count,startingLife).map((p,i)=>({...p,name:old.players[i]?.name||p.name}))});
  }
  undo() {const previous=this.history.pop();if(previous)this.save(previous);this.canUndo.set(this.history.length>0);}
}
