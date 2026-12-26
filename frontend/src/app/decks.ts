import {Component,inject,ViewChild,TemplateRef,OnInit,OnDestroy,effect} from '@angular/core';
import {CommonModule} from '@angular/common';
import {FormsModule} from '@angular/forms';
import {Studio,FORMATS,ZONES,VIEWS,price,matches,COLUMNS,params} from './state';
import {Cards,CardArt,Details,Mana} from './cards';
import {ContextDirective} from './gesture';
import {LayoutDialog,SearchDialog,ImportDialog} from './dialogs';
import {Statistics} from './statistics';
import {Compare} from './compare';

@Component({selector:'studio-dashboard',standalone:true,imports:[CommonModule,FormsModule,ContextDirective,Compare],template:`
 <div class="page-heading"><div><h1>Mazzi</h1><p class="subtle">{{ui.auth()? "I miei mazzi e mazzi comuni":"I nuovi mazzi vengono salvati nei mazzi comuni; visibili a tutti."}}</p></div><button class="btn btn-primary" (click)="ui.deckForm()">+ Nuovo mazzo</button></div>
 <div class="metric-strip"><div><small>Mazzi</small><strong>{{ui.deckList().length}}</strong></div><div><small>Carte nei mazzi</small><strong>{{total}}</strong></div><div><small>{{ui.auth()?"Catalogo locale":"Catalogo carte"}}</small><strong>{{ui.auth()?(ui.catalog()|number):"Scryfall online"}}</strong></div></div>
 <div class="toolbar"><input class="form-control grow" placeholder="Cerca mazzo o comandante" [(ngModel)]="q"><select class="form-select compact" [(ngModel)]="format"><option value="">Tutti i formati</option>@for(f of formats;track f){<option>{{f}}</option>}</select><button class="btn btn-secondary" (click)="ui.run(ui.loadDecks.bind(ui))">Aggiorna</button></div>
 @for(common of sections;track common){<div class="group-head"><strong>{{common?'Mazzi comuni':'I miei mazzi'}}</strong><span>{{filtered.filter(isCommon(common)).length}}</span></div><div class="deck-grid">@for(d of filtered.filter(isCommon(common));track d.id){<article class="deck-item" studioContext (contextAction)="menu($event,d)">
  <div class="deck-item-head" (click)="open(d)" tabindex="0" (keydown.enter)="open(d)">@if(d.commander_art){<div class="deck-art" [style.background-image]="'url('+d.commander_art+')'"></div>}<div class="deck-info"><span class="format-label">{{d.format}}</span><h2>{{d.name}}</h2><p>{{d.commanders.join(' / ')||'Nessun comandante'}}</p></div></div>
  <div class="deck-meta"><span>{{d.cards}} carte</span><strong>{{d.value.price}}</strong><button class="btn btn-sm action-dots" (click)="menu($event,d)" aria-label="Azioni mazzo">⋯</button></div>
  <div class="deck-actions"><button class="btn btn-primary" (click)="open(d)">Apri</button><button class="btn btn-secondary" (click)="test(d)">Test mazzo</button><button class="btn btn-secondary" (click)="compare(d)">Compare</button></div>
 </article>}@if(!filtered.filter(isCommon(common)).length){<p class="empty-state">Nessun mazzo trovato.</p>}</div>}
 <ng-template #compareTpl let-source><studio-compare [source]="source"></studio-compare></ng-template>
`})
export class Dashboard implements OnInit{
 ui=inject(Studio);formats=FORMATS;q='';format='';@ViewChild('compareTpl') compareTpl!:TemplateRef<any>;
 ngOnInit(){this.ui.run(()=>this.ui.loadDecks())}
 get sections(){return this.ui.auth()?[false,true]:[true]}
 isCommon(common:boolean){return (d:any)=>!!d.community===common}
 get total(){return this.ui.deckList().reduce((n,d)=>n+d.cards,0)}
 get filtered(){return this.ui.deckList().filter(d=>(!this.format||d.format===this.format)&&(d.name+' '+d.commanders.join(' ')).toLowerCase().includes(this.q.toLowerCase()))}
 open(d:any){this.ui.run(()=>this.ui.openDeck(d.id))}
 test(d:any){this.ui.run(async()=>{this.ui.deck.set(await this.ui.api('/decks/'+d.id));this.ui.navigate('practice')})}
 compare(d:any){this.ui.run(async()=>this.ui.open('Compare',this.compareTpl,await this.ui.api('/decks/'+d.id)))}
 menu(event:any,d:any){this.ui.context(event,d.name,[{label:'Apri mazzo',run:()=>this.open(d)},{label:'Test mazzo',run:()=>this.test(d)},{label:'Compare',run:()=>this.compare(d)},{label:'Rinomina / formato',disabled:!d.editable,run:()=>this.ui.deckForm(d)},{label:'Duplica',run:()=>this.ui.duplicate(d)},{label:'Elimina',disabled:!d.editable,run:()=>this.ui.deleteDeck(d),danger:true}])}
}
@Component({selector:'studio-editor',standalone:true,imports:[CommonModule,FormsModule,Cards,Details,Mana,LayoutDialog,SearchDialog,ImportDialog,Statistics,Compare],template:`
 @if(ui.deck();as d){
 <div class="page-heading"><div><div class="breadcrumb-line"><button class="link-button" (click)="ui.navigate('dashboard')">Dashboard</button> / {{d.format}}</div><h1>{{d.name}}</h1><div class="deck-summary"><span>{{d.metrics.total}} carte</span><span>{{d.metrics.zones.Comandante||0}} Commander <studio-mana [value]="identity" [identity]="true"></studio-mana></span><span>{{d.metrics.lands}} terre</span><span>{{d.metrics.types.Creature||0}} creature</span><span>{{d.metrics.nonland-(d.metrics.types.Creature||0)}} non creature</span><span>MV {{d.metrics.avg|number:'1.2-2'}}</span><span>{{d.metrics.zones.Sideboard||0}} side</span><span>⚡ {{gc}} GC</span>@if(ui.auth()){<span>{{d.metrics.covered}}/{{d.metrics.total}} possedute</span>}<span>{{d.value.price}}</span></div>@if(!d.editable){<small class="text-warning">Mazzo comune in sola lettura · Duplica per modificarlo.</small>}</div><button class="btn btn-primary" (click)="ui.navigate('practice')">Test mazzo</button></div>
 <div class="toolbar editor-actions"><button class="btn btn-primary" [disabled]="!d.editable" (click)="ui.open('Aggiungi carta',searchTpl)">+ Aggiungi carta</button><button class="btn btn-secondary" (click)="importExport($event)">Importa/esporta ▾</button><button class="btn btn-secondary" (click)="ui.open('EDHREC e statistiche',statsTpl)">EDHREC e statistiche</button><button class="btn btn-secondary" (click)="ui.open('Compare',compareTpl,d)">Compare</button><button class="btn btn-secondary ms-md-auto" (click)="ui.open('Opzioni visualizzazione',layoutTpl)">Opzioni visualizzazione</button><button class="btn btn-secondary" (click)="market()">Aggiorna prezzi</button><button class="btn btn-secondary" (click)="manage($event)">Gestisci ▾</button></div>
 <div class="zone-tabs">@for(z of zones;track z){<button [class.active]="zone===z" (click)="zone=z;selected=null">{{names[z]}} <span>{{count(z)}}</span></button>}</div>
 <div class="toolbar"><input class="form-control grow" placeholder="Filtra mazzo · t:creature o:flying mv:5 c:R" [ngModel]="q" (ngModelChange)="filter($event)"><select class="form-select compact" [ngModel]="d.layout.view" (ngModelChange)="view($event)">@for(v of views;track v){<option>{{v}}</option>}</select><span class="text-secondary">{{d.layout.group}} · {{d.layout.sort}}</span></div>
 @if(filterError){<p class="text-warning small">{{filterError}}</p>}<div class="editor-split"><section>@for(g of groups;track g.label){<div class="group-head"><strong>{{g.label}}</strong><span>{{g.quantity}}</span></div><studio-cards [rows]="g.rows" [columns]="d.columns" [view]="d.layout.view" [selected]="selected?.card?.id||''" (pick)="select($event)" (details)="ui.detail($event)" (menu)="menu($event)"></studio-cards>}@if(!groups.length){<div class="empty-state">Nessuna carta in questa zona.</div>}</section>
 <aside class="card-detail panel">@if(selected){<h4>Dettagli carta</h4><studio-details [entry]="selected"></studio-details>@if(d.editable){<div class="toolbar mt-2"><button class="btn btn-secondary" (click)="qty(selected,selected.quantity+1)">+1</button><button class="btn btn-secondary" (click)="qty(selected,selected.quantity-1)">−1</button><button class="btn btn-secondary" (click)="move(selected)">Sposta</button><button class="btn btn-outline-danger" (click)="remove(selected)">Rimuovi</button></div>}}@else{<p class="text-secondary">Seleziona una carta.</p>}</aside></div>
 <ng-template #searchTpl><studio-search [zone]="zone"></studio-search></ng-template>
 <ng-template #importTpl><studio-import mode="deck"></studio-import></ng-template>
 <ng-template #layoutTpl><studio-layout [layout]="d.layout" [columns]="d.columns" (saved)="ui.run(ui.refreshDeck.bind(ui))"></studio-layout></ng-template>
 <ng-template #statsTpl><studio-statistics [deck]="d"></studio-statistics></ng-template>
 <ng-template #compareTpl let-source><studio-compare [source]="source"></studio-compare></ng-template>
 }
`})
export class Editor implements OnDestroy{
 ui=inject(Studio);names:any=ZONES;zones=Object.keys(ZONES);views=VIEWS;zone='Mazzo';q='';selected:any;filterIds:Set<string>|null=null;filterError='';filterTimer:any;filterSeq=0;
 @ViewChild('importTpl') importTpl!:TemplateRef<any>;
 constructor(){effect(()=>{this.ui.deck();if(this.q.trim())this.filter(this.q)})}
 ngOnDestroy(){clearTimeout(this.filterTimer);this.filterSeq++}
 get identity(){return this.ui.deck().entries.filter(e=>e.zone==='Comandante').map(e=>e.card.colors||'').join('')}
 get gc(){return this.ui.deck().entries.filter(e=>['Mazzo','Comandante'].includes(e.zone)&&e.card.game_changer===true).reduce((n,e)=>n+e.quantity,0)}
 filter(q:string){this.q=q;clearTimeout(this.filterTimer);const seq=++this.filterSeq;this.filterError='';if(!q.trim()){this.filterIds=null;return}this.filterTimer=setTimeout(async()=>{try{const r=await this.ui.api('/decks/'+this.ui.deck().id+'/filter'+params({q}));if(seq===this.filterSeq)this.filterIds=new Set(r.ids)}catch(e:any){if(seq===this.filterSeq){this.filterError=e.message;this.filterIds=new Set()}}},180)}
 importExport(ev:any){this.ui.context(ev,'Importa/esporta',[{label:'Incolla lista',disabled:!this.ui.deck().editable,run:()=>this.ui.open('Importa lista',this.importTpl)},{label:'Copia lista',run:()=>this.copy()},{label:'Esporta TXT',run:()=>this.export()}])}
 get groups(){const d=this.ui.deck();if(!d)return[];const map=new Map(d.entries.filter(e=>e.zone===this.zone).map(e=>[e.card.id,e]));return (d.groups[this.zone]||[]).map(g=>({...g,rows:g.ids.map(id=>map.get(id)).filter(e=>e&&(!this.filterIds||this.filterIds.has(e.card.id)))})).filter(g=>g.rows.length)}
 count(z:string){return this.ui.deck().entries.filter(e=>e.zone===z).reduce((n,e)=>n+e.quantity,0)}
 select(e:any){this.selected=e;if(matchMedia('(max-width: 899px)').matches)this.ui.detail(e)}
 menu(x:any){const e=x.entry;this.selected=e;this.ui.context(x.event,e.card.name,[{label:'Dettagli e ruling',run:()=>this.ui.detail(e)},{label:'+1 copia',disabled:!this.ui.deck().editable,run:()=>this.qty(e,e.quantity+1)},{label:'−1 copia',disabled:!this.ui.deck().editable,run:()=>this.qty(e,e.quantity-1)},{label:'Sposta in…',disabled:!this.ui.deck().editable,run:()=>this.move(e)},{label:'Rimuovi',disabled:!this.ui.deck().editable,run:()=>this.remove(e),danger:true}])}
 qty(e:any,quantity:number){return this.ui.run(async()=>{const d=await this.ui.api('/decks/'+this.ui.deck().id+'/entries','PUT',{card_id:e.card.id,zone:e.zone,quantity:Math.max(0,quantity)});this.ui.deck.set(d);this.selected=d.entries.find(x=>x.card.id===e.card.id&&x.zone===e.zone)||null})}
 remove(e:any){this.ui.form('Rimuovi '+e.card.name,[],{},async()=>{await this.qty(e,0);this.ui.close()},'Rimuovi')}
 move(e:any){this.ui.form('Sposta '+e.card.name,[{key:'target',label:'Zona',type:'select',values:this.zones}],{target:e.zone},async v=>{this.ui.deck.set(await this.ui.api('/decks/'+this.ui.deck().id+'/move','POST',{card_id:e.card.id,source:e.zone,target:v.target}));this.zone=v.target;this.selected=null;this.ui.close()})}
 manage(ev:any){const d=this.ui.deck();this.ui.context(ev,d.name,[{label:'Rinomina / formato',disabled:!d.editable,run:()=>this.ui.deckForm(d)},{label:'Duplica',run:()=>this.ui.duplicate(d)},{label:'Elimina',disabled:!d.editable,danger:true,run:()=>this.ui.deleteDeck(d)}])}
 view(view:string){this.ui.run(async()=>{const d=this.ui.deck();await this.ui.api('/layout','PUT',{...d.layout,view,columns:d.columns});await this.ui.refreshDeck()})}
 market(){this.ui.run(async()=>{const r=await this.ui.api('/decks/'+this.ui.deck().id+'/prices','POST');this.ui.deck.set(r.deck);this.ui.toast(r.error?'Aggiornamento parziale':'Prezzi aggiornati',!!r.error)})}
 text(){return this.zones.map(z=>[this.names[z],...this.ui.deck().entries.filter(e=>e.zone===z).map(e=>e.quantity+' '+e.card.name)].join('\n')).join('\n\n')}
 copy(){this.ui.run(async()=>{try{await navigator.clipboard.writeText(this.text());this.ui.toast('Lista copiata')}catch{this.ui.form('Copia lista',[{key:'text',label:'Seleziona e copia',type:'textarea'}],{text:this.text()},()=>this.ui.close(),'Chiudi')}})}
 export(){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([this.text()],{type:'text/plain'}));a.download=this.ui.deck().name+'.txt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}
}
