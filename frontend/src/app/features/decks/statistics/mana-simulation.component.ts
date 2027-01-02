import { CommonModule } from '@angular/common';
import { Component, Input, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Studio } from '@core/services/studio.service';
import { params } from '@shared/utils/http-utils';

interface ManaRow {
  name:string; zone:string; quantity:number; turn:number; probability:number; baseline:number;
  interval:[number,number]; mana_screw:number; color_screw:number;
  turns:number[]; baseline_turns:number[]; intervals:[number,number][];
  mana_screw_turns:number[]; color_screw_turns:number[];
}
interface CommanderRow {
  name:string; turns:number[]; baseline_turns:number[]; mean_turn:number|null; by_horizon:number;
}
interface Result {
  model:string; trials:number; horizon:number; first_draw:boolean; cached:boolean;
  score:number|null; paired_baseline:number|null; benefit:number|null; covered:number; total:number;
  mana_screw:number|null; color_screw:number|null; flood:number[];
  commanders:CommanderRow[]; recognized:Record<string,number>; activations:Record<string,number>;
  unsupported:string[]; cards:ManaRow[];
}

@Component({
  selector:'studio-mana-simulation', standalone:true, imports:[CommonModule,FormsModule],
  templateUrl:'./mana-simulation.component.html'
})
export class ManaSimulation {
  @Input({required:true}) deckId!:number;
  readonly ui=inject(Studio);
  readonly turns=Array.from({length:12},(_,i)=>i+1);
  readonly labels:Record<string,string>={fetch:'Fetchland',mdfc:'MDFC terra/magia',mdfc_land:'MDFC terra/terra',rock:'Artefatti e altre fonti',dork:'Mana dork',land_search:'Ricerca terre',treasure:'Fonti Treasure',reducer:'Riduttori',ritual:'Rituali',filter:'Signet con costo di attivazione'};
  firstDraw=true;
  turn=0;
  loading=false;
  error='';
  result:Result|null=null;
  get progress(){return this.ui.activity.server().find(t=>t.key==='mana-simulation')?.detail||'';}
  async run(){
    if(this.loading)return;
    const id=this.deckId;this.loading=true;this.error='';this.result=null;
    try{
      const data:Result=await this.ui.api('/decks/'+id+'/mana-simulation'+params({first_draw:this.firstDraw}),'GET',undefined,true);
      if(this.deckId===id)this.result=data;
    }catch(e:any){this.error=e.message||'Simulazione non riuscita.';}
    finally{this.loading=false;}
  }
  changeDraw(){this.result=null;}
  get rows(){
    return [...(this.result?.cards||[])].sort((a,b)=>this.values(a).probability-this.values(b).probability||a.name.localeCompare(b.name));
  }
  values(c:ManaRow){
    const t=this.turn-1;
    return t<0?c:{...c,probability:c.turns[t],baseline:c.baseline_turns[t],interval:c.intervals[t],mana_screw:c.mana_screw_turns[t],color_screw:c.color_screw_turns[t]};
  }
}
