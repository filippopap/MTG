import {Component,Input,Output,EventEmitter,inject,ViewChild,TemplateRef,OnInit} from '@angular/core';
import {CommonModule} from '@angular/common';
import {FormsModule} from '@angular/forms';
import {Studio,COLUMNS,LAYOUTS,ZONES,FORMATS,params,price,VIEWS} from './state';
import {Cards,Details} from './cards';

@Component({selector:'studio-layout',standalone:true,imports:[CommonModule,FormsModule],template:`
 <div class="row g-2">@for(k of keys;track k){<label class="col-6">{{labels[k]}}<select class="form-select" [(ngModel)]="prefs[k]">@for(v of layouts[k];track v){<option>{{v}}</option>}</select></label>}</div>
 <h4 class="mt-3">Informazioni da mostrare</h4><div class="row g-2">@for(c of allColumns;track c){<label class="col-6 form-check"><input class="form-check-input" type="checkbox" [(ngModel)]="visible[c]" [disabled]="c==='Nome'"> {{c==='#0'?'Costo mana (icone)':c}}</label>}</div>
 <p class="small text-secondary mt-2">Elenco compatto: quantità, nome, mana, {{typical?"possedute":"indicatore di collezione"}} e prezzo, secondo le opzioni selezionate.</p>
 <div class="d-flex justify-content-end"><button class="btn btn-primary" (click)="save()">Salva</button></div>
`})
export class LayoutDialog implements OnInit{
 @Input() layout:any;@Input() columns:string[]=[];@Input() typical=false;@Output() saved=new EventEmitter<void>();ui=inject(Studio);layouts=LAYOUTS;keys=Object.keys(LAYOUTS);labels:any={view:'Vista',group:'Suddivisione',sort:'Ordinamento',direction:'Direzione'};prefs:any={};visible:Record<string,boolean>={};get allColumns(){return this.typical?['Zona',...COLUMNS]:COLUMNS.map(c=>c==='Possedute'?'In collezione':c)}
 ngOnInit(){this.prefs={...this.layout};for(const c of this.allColumns)this.visible[c]=c==='Nome'||this.columns.includes(c)}
 save(){this.ui.run(async()=>{await this.ui.api(this.typical?'/typical/layout':'/layout','PUT',{...this.prefs,columns:this.allColumns.filter(c=>this.visible[c])});this.ui.close();this.saved.emit()})}
}
@Component({selector:'studio-import',standalone:true,imports:[CommonModule,FormsModule],template:`
 @if(!result){<label class="form-label">Seleziona file<input type="file" class="form-control" [accept]="mode==='deck'?'.txt,.dec':'.csv'" (change)="file($event)"></label><textarea class="form-control import-text mt-2" [(ngModel)]="text" [placeholder]="mode==='deck'?'Commander\n1 Nome comandante\nMain\n1 Sol Ring':'Incolla il CSV ManaBox'"></textarea>
 <div class="d-flex flex-wrap gap-3 mt-2"><label><input class="form-check-input" type="checkbox" [(ngModel)]="online" [disabled]="!ui.auth()"> Risolvi online</label><label><input class="form-check-input" type="checkbox" [(ngModel)]="replace"> Sostituisci lista attuale</label></div>}
 @else{<p class="accent">{{result.recognized.length}} righe riconosciute · {{result.missing.length}} non risolte</p><div class="import-results">@for(r of result.recognized;track $index){<div class="import-row">{{r.quantity}} × {{r.name}} <small>{{r.zone||r.set}}</small></div>}@for(r of result.missing;track $index){<p class="text-danger">{{r}}</p>}@if(result.unverified?.length){<p class="text-warning">{{result.unverified.length}} stampe non verificate.</p>}</div>}
 <div class="sticky-dialog-footer">@if(!result){<button class="btn btn-primary" [disabled]="pending||!text.trim()" (click)="verify()">Verifica lista</button>}@else{<button class="btn btn-secondary" (click)="result=null" [disabled]="pending">Modifica lista</button><button class="btn btn-primary" [disabled]="pending||!result.recognized.length" (click)="commit()">Importa carte riconosciute</button>}@if(pending){<span class="text-secondary">Operazione in corso…</span>}</div>
`})
export class ImportDialog{
 @Input() mode='deck';@Output() saved=new EventEmitter<void>();ui=inject(Studio);text='';online=true;replace=false;result:any=null;pending=false;snapshot:any;
 get path(){return this.mode==='deck'?'/decks/'+this.ui.deck().id+'/import':'/collection/import'}
 async file(e:Event){const f=(e.target as HTMLInputElement).files?.[0];if(f)this.text=await f.text()}
 verify(){this.pending=true;this.snapshot={text:this.text,online:this.online,replace:this.replace,commit:false};this.ui.run(async()=>{try{this.result=await this.ui.api(this.path,'POST',this.snapshot)}finally{this.pending=false}})}
 commit(){if(this.snapshot.replace&&!confirm('Sostituire le carte attuali?'))return;this.pending=true;this.ui.run(async()=>{try{await this.ui.api(this.path,'POST',{...this.snapshot,commit:true});if(this.mode==='deck')await this.ui.refreshDeck();this.ui.close();this.saved.emit();this.ui.toast('Importazione completata')}finally{this.pending=false}})}
}
@Component({selector:'studio-search',standalone:true,imports:[CommonModule,FormsModule,Cards],template:`
 <div class="toolbar"><input class="form-control grow" placeholder="Sol Ring, t:creature, id:gr…" [(ngModel)]="query" (keydown.enter)="search()"><button class="btn btn-primary" (click)="search()">Cerca</button><label><input type="checkbox" class="form-check-input" [(ngModel)]="online" [disabled]="!ui.auth()"> Online</label>@if(mode==='deck'){<label><input type="checkbox" class="form-check-input" [(ngModel)]="owned" [disabled]="!ui.auth()"> Solo collezione</label>}<select class="form-select compact" [ngModel]="view" (ngModelChange)="view=$event;ui.saveView('search_'+mode,$event)">@for(v of views;track v){<option>{{v}}</option>}</select></div>
 <div class="toolbar"><span class="text-secondary">{{status}}</span>@if(selected){<strong>{{selected.card.name}}</strong><input class="form-control qty" type="number" min="1" max="9999" [(ngModel)]="qty"><button class="btn btn-primary" [disabled]="pending" (click)="add(selected)">+ Aggiungi</button><button class="btn btn-secondary" (click)="ui.detail(selected)">Dettagli</button>}</div>
 <studio-cards [rows]="rows" [view]="view" [columns]="columns" [selected]="selected?.card?.id||''" (pick)="selected=$event" (details)="ui.detail($event)" (menu)="menu($event)"></studio-cards>
 @if(next!==null){<button class="btn btn-secondary mt-2" [disabled]="pending" (click)="search(true)">Altri risultati</button>}
`})
export class SearchDialog{
 ngOnInit(){this.ui.run(async()=>{this.view=await this.ui.getView("search_"+this.mode,this.view)})}
 @Input() mode='deck';@Input() zone='Mazzo';@Output() saved=new EventEmitter<void>();ui=inject(Studio);query='';online=true;owned=false;view='Griglia dettagliata';views=VIEWS;columns=['#0','Nome','Tipo','Possedute','Cardmarket €','Game Changer'];rows:any[]=[];selected:any;qty=1;status='Inserisci una ricerca';next:number|null=null;pending=false;seq=0;
 search(append=false){const seq=++this.seq;this.pending=true;this.status=this.ui.auth()?'Caricamento carte…':'Caricamento carte da Scryfall…';if(!append){this.rows=[];this.selected=null}this.ui.run(async()=>{try{const r=await this.ui.api('/search'+params({q:this.query,online:this.online,owned:this.owned,page:append?this.next:0,...(this.mode==='deck'?{deck_id:this.ui.deck().id,zone:this.zone}:{})}));if(seq!==this.seq)return;this.rows=[...this.rows,...r.cards];this.next=r.next;this.status=this.rows.length+' risultati'}catch(e:any){this.status=e.message;throw e}finally{if(seq===this.seq)this.pending=false}})}
 add(e:any){this.ui.run(async()=>{if(!Number.isInteger(this.qty)||this.qty<1)throw Error('Quantità non valida');this.pending=true;try{if(this.mode==='deck'){const d=this.ui.deck(),old=d.entries.find(x=>x.zone===this.zone&&x.card.id===e.card.id)?.quantity||0;this.ui.deck.set(await this.ui.api('/decks/'+d.id+'/entries','PUT',{card_id:e.card.id,zone:this.zone,quantity:old+this.qty,collection_only:this.owned}))}else await this.ui.api('/collection','POST',{card_id:e.card.id,quantity:this.qty});this.saved.emit();this.ui.toast('Carta aggiunta')}finally{this.pending=false}})}
 menu(x:any){this.selected=x.entry;this.ui.context(x.event,x.entry.card.name,[{label:'Dettagli e ruling',run:()=>this.ui.detail(x.entry)},{label:'Aggiungi '+this.qty+' copia/e',run:()=>this.add(x.entry)}])}
}


@Component({selector:'studio-moxfield-import',standalone:true,imports:[CommonModule,FormsModule],template:`
 <label class="form-label w-100">URL del mazzo Moxfield<input class="form-control" type="url" [(ngModel)]="url" placeholder="https://moxfield.com/decks/…" [disabled]="pending"></label>
 <button class="btn btn-primary" [disabled]="pending||!url.trim()" (click)="fetch()">Carica lista da URL</button>
 <p class="small text-secondary mt-2">Se l'API non è disponibile o non autorizzata, esporta la lista testuale da Moxfield e incollala qui sotto. Il mazzo verrà creato come copia indipendente.</p>
 @if(message){<p [class.text-danger]="failed" [class.accent]="!failed" role="status">{{message}}</p>}
 <div class="row g-2"><label class="col-md-8">Nome mazzo<input class="form-control" [(ngModel)]="name" maxlength="150" [disabled]="pending"></label><label class="col-md-4">Formato<select class="form-select" [(ngModel)]="format" [disabled]="pending">@for(f of formats;track f){<option>{{f}}</option>}</select></label></div>
 <label class="form-label w-100 mt-2">Lista importata / export testuale<textarea class="form-control import-text" [(ngModel)]="list" [disabled]="pending" placeholder="Commander&#10;1 Nome comandante&#10;Main&#10;1 Sol Ring"></textarea></label>
 @if(ui.auth()){<label><input class="form-check-input" type="checkbox" [(ngModel)]="publicDeck" [disabled]="pending"> Rendi pubblico</label>}@else{<p class="small text-secondary">Come ospite il nuovo mazzo appartiene alla Community.</p>}
 <div class="sticky-dialog-footer"><button class="btn btn-primary" [disabled]="pending||!name.trim()||!list.trim()" (click)="create()">Crea mazzo</button>@if(pending){<span class="text-secondary">Operazione in corso…</span>}</div>
`})
export class MoxfieldDialog{
 ui=inject(Studio);formats=FORMATS;url='';name='';format='Commander';list='';publicDeck=false;pending=false;message='';failed=false;
 async fetch(){this.pending=true;this.message='';try{const r=await this.ui.api('/moxfield/preview','POST',{url:this.url});this.name=r.name;this.format=r.format;this.list=r.text;this.failed=false;this.message=r.cards+' carte caricate. Verifica nome, formato e lista.'}catch(e:any){this.failed=true;this.message=e.message}finally{this.pending=false}}
 async create(){this.pending=true;this.message='';try{const r=await this.ui.api('/decks/import-list','POST',{name:this.name,format:this.format,text:this.list,public:this.publicDeck});this.ui.close();await this.ui.openDeck(r.id);await this.ui.loadDecks();this.ui.toast('Mazzo importato')}catch(e:any){this.failed=true;this.message=e.message}finally{this.pending=false}}
}
