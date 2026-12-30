import {Component,Input,inject} from '@angular/core';
import {CommonModule} from '@angular/common';
import {FormsModule} from '@angular/forms';
import {Studio,VIEWS,compactSummary} from './state';
import {Cards} from './cards';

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
@Component({selector:'studio-improve-deck',standalone:true,imports:[CommonModule,FormsModule,Cards],template:`
 <p class="small text-secondary">Scambi singoli che aumentano il Power locale. Le terre sono escluse dai tagli; il modello non certifica la sinergia del mazzo.</p>
 <div class="toolbar"><label>Sorgente<select class="form-select" [(ngModel)]="source" [disabled]="pending" (ngModelChange)="reset()"><option>Sideboard</option><option>Maybeboard</option>@if(ui.auth()){<option>Collezione</option>}</select></label><button class="btn btn-primary" [disabled]="pending" (click)="calculate()">Analizza scambi</button></div>
 @if(pending){<p class="text-secondary" role="status">Valutazione in corso…</p>}
 @if(result){
 <div class="toolbar swap-summary"><strong>Main · Power locale {{result.base}}</strong><span>{{remaining}} scambi proposti</span><span class="swap-legend-add">+ Aggiunte</span><span class="swap-legend-cut">− Tagli</span><select class="form-select compact ms-auto" aria-label="Vista anteprima mazzo" [(ngModel)]="view">@for(v of views;track v){<option>{{v}}</option>}</select></div>
 @if(result.scanned<result.available){<p class="small text-secondary">Scansione limitata a {{result.scanned}} carte per non sovraccaricare il server.</p>}
 @if(!remaining){<p>Nessun altro scambio suggerito.</p>}
 @if(selectedSwap;as r){<div class="panel swap-explanation" aria-live="polite"><div class="toolbar"><strong class="swap-legend-add">+ {{r.add.name}}</strong><strong class="swap-legend-cut">− {{r.cut.name}}</strong><b>{{r.before}} → {{r.after}} (+{{r.delta}})</b><button class="btn btn-primary btn-sm ms-auto" [disabled]="pending" (click)="apply(r)">Applica</button><button class="btn btn-secondary btn-sm" [disabled]="pending" (click)="reject(r)">Scarta proposta</button></div><p>{{r.cut_reason}}</p></div>}
 <div class="compact-groups swap-deck-preview" [class.compact-mode]="view==='Elenco compatto'">@for(g of groups;track g.label){<div class="deck-card-group" [class.long-group]="!g.label||g.rows.length>25">@if(g.label){<div class="group-head"><strong>{{g.label}}</strong><span>{{summary(g.rows)}}</span></div>}<studio-cards [rows]="g.rows" [navigationRows]="allRows" [columns]="result.preview.columns" [view]="view" [compactSingle]="true" [contextEnabled]="false" [showRefresh]="false" [swapPreview]="true" [swapBusy]="pending" [selected]="selectedId" (pick)="pick($event)" (details)="ui.detail($event)" (swapAction)="act($event)"></studio-cards></div>}</div>
 }
 <p class="small text-secondary">Gli incrementi sono indipendenti, non cumulativi. Dopo ogni conferma vengono ricalcolati. Il taglio va nella sorgente selezionata (Maybeboard se usi la Collezione).</p>`})
export class ImproveDeck{
 ui=inject(Studio);source='Sideboard';result:any;pending=false;views=VIEWS;view='Elenco compatto';rejected=new Set<string>();selectedId='';selectedSwap:any;
 reset(){this.result=null;this.rejected=new Set();this.selectedId='';this.selectedSwap=null}
 get remaining(){return (this.result?.suggestions||[]).filter((r:any)=>!this.rejected.has(r.add.id)).length}
 get groups(){if(!this.result)return[];const map=new Map(this.result.preview.rows.map((raw:any)=>{const e={...raw};if(e.swap_id&&this.rejected.has(e.swap_id)){delete e.swap_kind;delete e.swap_id;delete e.swap_reason}else if(e.swap_kind==='add')e.quantity++;return [e.card.id,e]}));return this.result.preview.groups.map((g:any)=>({...g,rows:this.ui.sortPriceRows(g.ids.map((id:string)=>map.get(id)).filter((e:any)=>e&&e.quantity>0),this.result.preview.layout)})).filter((g:any)=>g.rows.length)}
 get allRows(){return this.groups.flatMap((g:any)=>g.rows)}
 summary(rows:any[]){return compactSummary(this.ui.pricedRows(rows.filter(e=>e.swap_kind!=='add'||e.quantity>1).map(e=>({...e,quantity:e.swap_kind==='add'?e.quantity-1:e.quantity}))),this.view==='Elenco compatto'?this.result.preview.columns:[])}
 pick(e:any){this.selectedId=e.card.id;this.selectedSwap=e.swap_id?this.result.suggestions.find((r:any)=>r.add.id===e.swap_id):null;if(!this.selectedSwap)this.ui.detail(e,this.allRows)}
 act(x:any){this.pick(x.entry);if(!this.selectedSwap)return;if(x.accept)this.apply(this.selectedSwap);else this.reject(this.selectedSwap)}
 reject(r:any){this.rejected.add(r.add.id);this.selectedId='';this.selectedSwap=null;this.ui.preview.set(null)}
 private async fetch(did:number){const r=await this.ui.api('/decks/'+did+'/improve','POST',{source:this.source});if(this.ui.deck()?.id!==did)return;this.result=r;this.view=r.preview.layout.view;this.selectedId='';this.selectedSwap=null}
 calculate(){if(this.pending)return;const did=this.ui.deck().id;this.pending=true;this.reset();this.ui.run(async()=>{try{await this.fetch(did)}finally{this.pending=false}})}
 apply(r:any){if(!this.result||this.pending||!confirm('Applicare '+r.add.name+' al posto di '+r.cut.name+'?'))return;const did=this.ui.deck().id;this.pending=true;this.ui.preview.set(null);this.ui.run(async()=>{try{const d=await this.ui.api('/decks/'+did+'/improve/apply','POST',{source:this.source,add_id:r.add.id,cut_id:r.cut.id,revision:this.result.revision});if(this.ui.deck()?.id!==did)return;this.ui.deck.set(d);this.result=null;this.selectedSwap=null;this.selectedId='';this.ui.toast('Scambio applicato');await this.fetch(did)}finally{this.pending=false}})}
}
