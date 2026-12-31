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
 <p class="small text-secondary">Scambi valutati sul mazzo reale: qualità delle carte, risorse, interazione, chiusure, sinergia e comandante. Le terre sono escluse dai tagli.</p>
 <div class="toolbar"><label>Sorgente<select class="form-select" [(ngModel)]="source" [disabled]="pending" (ngModelChange)="reset()"><option>Sideboard</option><option>Maybeboard</option>@if(ui.auth()){<option>Collezione</option>}</select></label><button class="btn btn-primary" [disabled]="pending" (click)="calculate()">Analizza scambi</button></div>
 @if(pending){<p class="text-secondary" role="status">Valutazione in corso…</p>}
 @if(result){
 <div class="toolbar swap-summary"><strong>Main · Power locale {{result.base}}</strong>@if(ui.deck()?.analysis?.power_provisional){<span class="power-provisional">Provvisorio</span>}<small class="text-secondary">Le anteprime stimano il mazzo modificato; combo da riconfermare.</small><span>{{remaining}} proposte · {{selected.size}} selezionate</span><span class="swap-legend-add">+ Aggiunte</span><span class="swap-legend-cut">− Tagli</span><select class="form-select compact ms-auto" aria-label="Vista anteprima mazzo" [(ngModel)]="view">@for(v of views;track v){<option>{{v}}</option>}</select></div>
 @if(result.scanned<result.available){<p class="small text-secondary">Scansione limitata a {{result.scanned}} carte per non sovraccaricare il server.</p>}
 <div class="panel batch-swap-controls">
 <div class="toolbar"><button class="btn btn-secondary" [disabled]="pending||!remaining" (click)="acceptAll()">Accetta tutti</button><button class="btn btn-secondary" [disabled]="pending||!remaining" (click)="rejectAll()">Rifiuta tutti</button><button class="btn btn-secondary" [disabled]="pending||!selected.size" (click)="clearSelection()">Deseleziona tutti</button>@if(rejected.size){<button class="btn btn-secondary" [disabled]="pending" (click)="restore()">Ripristina rifiutati</button>}</div>
 <div class="batch-score-grid"><div><small>Power Level</small><strong>{{result.baseline.value}} → {{selected.size?(simulation?.after?.value??'…'):result.baseline.value}}</strong>@if(simulation){<span [class.text-success]="simulation.delta>0" [class.text-warning]="simulation.delta<=0">{{simulation.delta>0?'+':''}}{{simulation.delta}}</span>}</div><div><small>Sinergia /10</small><strong>{{result.baseline.synergy}} → {{selected.size?(simulation?.after?.synergy??'…'):result.baseline.synergy}}</strong></div><div><small>Saltness /10</small><strong>{{result.baseline.saltness}} → {{selected.size?(simulation?.after?.saltness??'…'):result.baseline.saltness}}</strong></div></div>
 @if(previewLoading){<small role="status" class="text-secondary">Simulazione complessiva in corso…</small>}@if(previewError){<small class="text-warning">{{previewError}}</small>}@if(simulation&&!simulation.improves){<small class="text-warning">La combinazione non aumenta il Power locale: seleziona un altro insieme di scambi.</small>}
 <div class="toolbar"><button class="btn btn-primary ms-auto" [disabled]="pending||previewLoading||!simulation?.improves||!selected.size" (click)="apply()">Conferma {{selected.size}} scambi</button></div>
 </div>
 @if(result.protected_combo_cards||result.edhrec_affinity_available){<p class="small text-secondary">@if(result.protected_combo_cards){ {{result.protected_combo_cards}} carte protette da combo complete note. }@if(result.edhrec_affinity_available){Affinità EDHREC del comandante utilizzata a parità di incremento locale (cache).}</p>}
 @if(!remaining){<p>Nessun altro scambio suggerito.</p>}
 @if(selectedSwap;as r){<div class="panel swap-explanation" aria-live="polite"><div class="toolbar"><strong class="swap-legend-add">+ {{r.add.name}}</strong><strong class="swap-legend-cut">− {{r.cut.name}}</strong><b>Singolo: {{r.before}} → {{r.after}} (+{{r.delta}})</b><button class="btn btn-primary btn-sm ms-auto" [disabled]="pending" (click)="toggle(r)">{{selected.has(r.add.id)?'Deseleziona':'Seleziona'}}</button><button class="btn btn-secondary btn-sm" [disabled]="pending" (click)="reject(r)">Scarta proposta</button></div><p>{{r.cut_reason}}</p></div>}
 <div class="compact-groups swap-deck-preview" [class.compact-mode]="view==='Elenco compatto'">@for(g of groups;track g.label){<div class="deck-card-group" [class.long-group]="!g.label||g.rows.length>25">@if(g.label){<div class="group-head"><strong>{{g.label}}</strong><span>{{summary(g.rows)}}</span></div>}<studio-cards [showQuantityBadge]="true" [rows]="g.rows" [navigationRows]="allRows" [columns]="result.preview.columns" [view]="view" [compactSingle]="true" [contextEnabled]="false" [showRefresh]="false" [swapPreview]="true" [swapBusy]="pending" [selected]="selectedId" (pick)="pick($event)" (details)="ui.detail($event)" (swapAction)="act($event)"></studio-cards></div>}</div>
 }
 <p class="small text-secondary">Il risultato è ricalcolato sull'intera selezione, non sommando gli incrementi singoli. Nessuna modifica fino alla conferma; i tagli vanno nella sorgente selezionata (Maybeboard per Collezione).</p>`})
export class ImproveDeck{
 ui=inject(Studio);source='Sideboard';result:any;pending=false;views=VIEWS;view='Elenco compatto';rejected=new Set<string>();selected=new Set<string>();selectedId='';selectedSwap:any;
 simulation:any=null;previewLoading=false;previewError='';previewSeq=0;previewTimer:any;
 ngOnDestroy(){clearTimeout(this.previewTimer);this.previewSeq++}
 reset(){this.result=null;this.rejected=new Set();this.selected=new Set();this.selectedId='';this.selectedSwap=null;this.invalidatePreview()}
 invalidatePreview(){clearTimeout(this.previewTimer);this.previewSeq++;this.simulation=null;this.previewLoading=false;this.previewError=''}
 get available(){return (this.result?.suggestions||[]).filter((r:any)=>!this.rejected.has(r.add.id))}
 get remaining(){return this.available.length}
 get chosen(){return this.available.filter((r:any)=>this.selected.has(r.add.id))}
 get groups(){if(!this.result)return[];const map=new Map(this.result.preview.rows.map((raw:any)=>{const e={...raw};if(e.swap_id&&this.rejected.has(e.swap_id)){delete e.swap_kind;delete e.swap_id;delete e.swap_reason}else if(e.swap_kind){if(e.swap_kind==='add')e.quantity++;e.swap_selected=this.selected.has(e.swap_id)}return [e.card.id,e]}));return this.result.preview.groups.map((g:any)=>({...g,rows:this.ui.sortPriceRows(g.ids.map((id:string)=>map.get(id)).filter((e:any)=>e&&e.quantity>0),this.result.preview.layout)})).filter((g:any)=>g.rows.length)}
 get allRows(){return this.groups.flatMap((g:any)=>g.rows)}
 summary(rows:any[]){return compactSummary(this.ui.pricedRows(rows.filter(e=>e.swap_kind!=='add'||e.quantity>1).map(e=>({...e,quantity:e.swap_kind==='add'?e.quantity-1:e.quantity}))),this.view==='Elenco compatto'?this.result.preview.columns:[])}
 pick(e:any){this.selectedId=e.card.id;this.selectedSwap=e.swap_id?this.result.suggestions.find((r:any)=>r.add.id===e.swap_id):null;if(!this.selectedSwap)this.ui.detail(e,this.allRows)}
 act(x:any){this.pick(x.entry);if(!this.selectedSwap)return;if(x.accept)this.toggle(this.selectedSwap);else this.reject(this.selectedSwap)}
 toggle(r:any){if(this.selected.has(r.add.id))this.selected.delete(r.add.id);else this.selected.add(r.add.id);this.preview()}
 acceptAll(){this.selected=new Set(this.available.map((r:any)=>r.add.id));this.preview()}
 rejectAll(){for(const r of this.available)this.rejected.add(r.add.id);this.clearSelection();this.selectedSwap=null;this.selectedId=''}
 clearSelection(){this.selected=new Set();this.invalidatePreview()}
 restore(){this.rejected=new Set();this.preview()}
 reject(r:any){this.rejected.add(r.add.id);this.selected.delete(r.add.id);this.selectedId='';this.selectedSwap=null;this.ui.preview.set(null);this.preview()}
 body(){return {source:this.source,revision:this.result.revision,swaps:this.chosen.map((r:any)=>({add_id:r.add.id,cut_id:r.cut.id}))}}
 preview(){this.invalidatePreview();if(!this.selected.size)return;const seq=this.previewSeq,did=this.ui.deck().id,body=this.body();this.previewLoading=true;this.previewTimer=setTimeout(async()=>{try{const r=await this.ui.api('/decks/'+did+'/improve/preview','POST',body,true);if(seq===this.previewSeq)this.simulation=r}catch(e:any){if(seq===this.previewSeq)this.previewError=e.message||String(e)}finally{if(seq===this.previewSeq)this.previewLoading=false}},180)}
 private async fetch(did:number){const r=await this.ui.api('/decks/'+did+'/improve','POST',{source:this.source});if(this.ui.deck()?.id!==did)return;this.result=r;this.view=r.preview.layout.view;this.selectedId='';this.selectedSwap=null}
 calculate(){if(this.pending)return;const did=this.ui.deck().id;this.pending=true;this.reset();this.ui.run(async()=>{try{await this.fetch(did)}finally{this.pending=false}})}
 apply(){if(!this.result||this.pending||!this.simulation?.improves||this.previewLoading)return;const n=this.chosen.length,token=this.simulation.preview_token;if(!confirm('Applicare '+n+' scambi? Power stimato '+this.simulation.before.value+' → '+this.simulation.after.value+'.'))return;const did=this.ui.deck().id;this.pending=true;this.ui.preview.set(null);this.ui.run(async()=>{try{const d=await this.ui.api('/decks/'+did+'/improve/apply-batch','POST',{...this.body(),preview_token:token});if(this.ui.deck()?.id!==did)return;this.ui.deck.set(d);const rejected=this.rejected;this.reset();this.rejected=rejected;this.ui.toast(n+' scambi applicati');await this.fetch(did)}finally{this.pending=false}})}
}
