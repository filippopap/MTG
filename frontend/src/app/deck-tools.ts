import {Component,Input,inject} from '@angular/core';
import {CommonModule} from '@angular/common';
import {FormsModule} from '@angular/forms';
import {Studio} from './state';

import {distribution} from './probability';
@Component({selector:'studio-draw-calculator',standalone:true,imports:[CommonModule,FormsModule],template:`
 <div class="deck-advanced">
 <label>Carte nel grimorio<input class="form-control" type="number" min="1" max="10000" [(ngModel)]="size"></label>
 <label>Carte desiderate nel grimorio<input class="form-control" type="number" min="0" [(ngModel)]="targets"></label>
 <label>Carte in mano iniziale<input class="form-control" type="number" min="0" [(ngModel)]="hand"></label>
 <label>Turni di pesca<input class="form-control" type="number" min="0" [(ngModel)]="turns"></label>
 <label>Pesche per turno<input class="form-control" type="number" min="0" [(ngModel)]="perTurn"></label>
 <label>Pesche extra<input class="form-control" type="number" min="0" [(ngModel)]="extra"></label>
 <label>Numero desiderato<input class="form-control" type="number" min="0" [(ngModel)]="wanted"></label>
 <label>Evento<select class="form-select" [(ngModel)]="event"><option value="atLeast">Almeno</option><option value="exact">Esattamente</option><option value="atMost">Al massimo</option></select></label>
 </div>
 <div class="toolbar"><button class="btn btn-secondary" (click)="size=main;targets=lands">Usa Main e terre del mazzo</button><button class="btn btn-secondary" (click)="hand=7;turns=0;perTurn=1;extra=0;wanted=1;event='atLeast'">Ripristina parametri di pesca</button></div>
 @if(valid){<div class="metric-strip"><div><small>Carte osservate</small><strong>{{drawn}}</strong></div><div><small>Probabilità</small><strong>{{probability*100|number:'1.2-2'}}%</strong></div></div>}@else{<p class="text-warning">Inserisci numeri interi coerenti: carte desiderate e osservate non possono superare il grimorio.</p>}
 <p class="small text-secondary">Distribuzione ipergeometrica senza reinserimento, partendo da un grimorio mescolato. Non simula mulligan, tutori, scry o effetti condizionali. Imposta i turni di pesca effettivi.</p>
 `})
export class DrawCalculator{
 @Input() deck:any;size=99;targets=36;hand=7;turns=0;perTurn=1;extra=0;wanted=1;event='atLeast';
 get main(){return (this.deck?.entries||[]).filter((e:any)=>e.zone==='Mazzo').reduce((n:number,e:any)=>n+e.quantity,0)}
 get lands(){return (this.deck?.entries||[]).filter((e:any)=>e.zone==='Mazzo'&&String(e.card.type).split(' // ')[0].split(' — ')[0].includes('Land')).reduce((n:number,e:any)=>n+e.quantity,0)}
 ngOnInit(){this.size=this.main||99;this.targets=Math.min(this.size,this.lands)}
 get drawn(){return this.hand+this.turns*this.perTurn+this.extra}
 get valid(){return [this.size,this.targets,this.hand,this.turns,this.perTurn,this.extra,this.wanted].every(n=>Number.isSafeInteger(n)&&n>=0)&&this.size>=1&&this.size<=10000&&this.targets<=this.size&&this.drawn<=this.size}
 get probability(){return this.valid?distribution(this.size,this.targets,this.drawn).filter(r=>this.event==='exact'?r.k===this.wanted:this.event==='atMost'?r.k<=this.wanted:r.k>=this.wanted).reduce((a,b)=>a+b.p,0):0}
}
@Component({selector:'studio-improve-deck',standalone:true,imports:[CommonModule,FormsModule],template:`
 <p>Propone scambi nel Main, uno alla volta, soltanto quando aumenta la stima locale del Power Level. Non verifica la sinergia reale né usa API a pagamento; le terre non sono candidate al taglio.</p>
 <div class="toolbar"><label>Sorgente<select class="form-select" [(ngModel)]="source" [disabled]="pending" (ngModelChange)="result=null"><option>Sideboard</option><option>Maybeboard</option>@if(ui.auth()){<option>Collezione</option>}</select></label><button class="btn btn-primary" [disabled]="pending" (click)="calculate()">Analizza scambi</button></div>
 @if(pending){<p class="text-secondary">Valutazione in corso…</p>}
 @if(result){<p>Power locale iniziale: <strong>{{result.base}}</strong> · {{result.tested_candidates}} candidati / {{result.eligible}} idonei · {{result.tested_cuts}} possibili tagli</p>@if(result.scanned<result.available){<p class="small text-secondary">Scansione limitata a {{result.scanned}} carte per non sovraccaricare il server.</p>}
 @for(r of result.suggestions;track r.add.id){<div class="panel toolbar"><div class="grow"><strong>+ {{r.add.name}}</strong><div class="text-secondary">− {{r.cut.name}} · {{r.before}} → {{r.after}} (+{{r.delta}})</div></div><button class="btn btn-primary" [disabled]="pending" (click)="apply(r)">Applica scambio</button></div>}@empty{<p>Nessun aumento misurabile trovato tra gli scambi analizzati.</p>}}
 <p class="small text-secondary">Il taglio viene spostato nella sorgente selezionata (in Maybeboard se usi la Collezione). Nessuna modifica viene effettuata senza conferma.</p>`})
export class ImproveDeck{
 ui=inject(Studio);source='Sideboard';result:any;pending=false;
 calculate(){this.pending=true;this.result=null;this.ui.run(async()=>{try{this.result=await this.ui.api('/decks/'+this.ui.deck().id+'/improve','POST',{source:this.source})}finally{this.pending=false}})}
 apply(r:any){if(!this.result||this.pending)return;this.pending=true;this.ui.run(async()=>{try{const d=await this.ui.api('/decks/'+this.ui.deck().id+'/improve/apply','POST',{source:this.source,add_id:r.add.id,cut_id:r.cut.id,revision:this.result.revision});this.ui.deck.set(d);this.result=null;this.ui.toast('Scambio applicato');this.ui.close()}finally{this.pending=false}})}
}
