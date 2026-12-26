import {Component,inject,ViewChild,TemplateRef,OnInit} from '@angular/core';
import {CommonModule} from '@angular/common';
import {FormsModule} from '@angular/forms';
import {Studio,params,VIEWS} from './state';
import {Cards} from './cards';
import {SearchDialog,ImportDialog} from './dialogs';
@Component({selector:'studio-collection',standalone:true,imports:[CommonModule,FormsModule,Cards,SearchDialog,ImportDialog],template:`
 <div class="page-heading"><div><h1>Collezione</h1><p class="subtle">{{status}}</p></div><div class="toolbar m-0"><button class="btn btn-primary" [disabled]="!ui.auth()" (click)="ui.open('Aggiungi alla collezione',searchTpl)">+ Aggiungi carta</button><button class="btn btn-secondary" [disabled]="!ui.auth()" (click)="ui.open('Importa CSV ManaBox',importTpl)">Importa ManaBox</button><button class="btn btn-secondary" (click)="openRanking()">Esplora comandanti</button></div></div>
 @if(!ui.auth()){<div class="alert alert-info py-2">Modalità ospite: stai consultando tutte le carte del catalogo, non una collezione personale. Accedi per gestire le tue carte.</div>}<div class="toolbar"><input class="form-control grow" placeholder="Cerca nella collezione" [(ngModel)]="query" (keydown.enter)="load()"><button class="btn btn-primary" (click)="load()">Cerca</button><select class="form-select compact" [ngModel]="view" (ngModelChange)="view=$event;ui.saveView('collection',$event)">@for(v of views;track v){<option>{{v}}</option>}</select></div>
 <studio-cards [rows]="rows" [columns]="columns" [view]="view" (pick)="ui.detail($event)" (details)="lots($event)" (menu)="menu($event)"></studio-cards>
 @if(next!==null){<button class="btn btn-secondary mt-2" (click)="load(true)">Altri risultati</button>}
 <ng-template #searchTpl><studio-search mode="collection" (saved)="load()"></studio-search></ng-template>
 <ng-template #importTpl><studio-import mode="collection" (saved)="load()"></studio-import></ng-template>
 <ng-template #lotTpl let-e><button class="btn btn-secondary mb-2" (click)="ui.detail(e)">Dettagli carta</button>@for(l of e.lots;track l.id){<div class="panel toolbar"><span class="grow">{{l.details.set}} {{l.details.collector}} · {{l.details.foil}}</span><input type="number" min="0" class="form-control qty" [(ngModel)]="l.quantity"><button class="btn btn-primary" (click)="saveLot(l)">Salva</button></div>}</ng-template>
 <ng-template #rankingTpl><div class="toolbar"><input class="form-control grow" placeholder="Nome" [(ngModel)]="rankQ" (keydown.enter)="rank()"><label><input class="form-check-input" type="checkbox" [(ngModel)]="rankOwned" [disabled]="!ui.auth()"> Solo collezione</label><button class="btn btn-primary" (click)="rank()">Cerca</button><select class="form-select compact" [ngModel]="rankView" (ngModelChange)="rankView=$event;ui.saveView('ranking',$event)">@for(v of views;track v){<option>{{v}}</option>}</select></div><p class="text-secondary">{{rankStatus}}</p><studio-cards [rows]="rankRows" [view]="rankView" [columns]="rankCols" (pick)="ui.detail($event)" (details)="ui.detail($event)" (menu)="rankMenu($event)"></studio-cards>@if(rankNext!==null){<button class="btn btn-secondary" (click)="rank(true)">Altri risultati</button>}</ng-template>
`})
export class Collection implements OnInit{
 ui=inject(Studio);query='';view='Elenco';views=VIEWS;rows:any[]=[];next:number|null=null;status='Caricamento…';columns=['#0','Nome','Tipo','Possedute','Cardmarket €','Game Changer'];rankQ='';rankOwned=true;rankView='Elenco';rankRows:any[]=[];rankStatus='';rankNext:number|null=null;rankCols=['Nome','Identità','Mazzi','Tag','Fonte','Cardmarket €'];
 @ViewChild('lotTpl') lotTpl!:TemplateRef<any>;@ViewChild('rankingTpl') rankingTpl!:TemplateRef<any>;
 ngOnInit(){this.rankOwned=this.ui.auth();this.ui.run(async()=>{this.view=await this.ui.getView("collection",this.view);this.rankView=await this.ui.getView("ranking",this.rankView)});this.load()}
 load(append=false){this.ui.run(async()=>{this.status='Caricamento collezione…';const r=await this.ui.api('/collection'+params({q:this.query,page:append?this.next:0}));this.rows=[...(append?this.rows:[]),...r.cards];this.next=r.next;this.status=r.guest?r.stats[0]+' carte nel catalogo':r.stats[0]+' carte diverse · '+r.stats[1]+' copie'})}
 menu(x:any){this.ui.context(x.event,x.entry.card.name,[{label:'Dettagli e ruling',run:()=>this.ui.detail(x.entry)},{label:'Gestisci copie e stampe',disabled:!this.ui.auth(),run:()=>this.lots(x.entry)},{label:'Aggiungi copia',disabled:!this.ui.auth(),run:async()=>{await this.ui.api('/collection','POST',{card_id:x.entry.card.id,quantity:1});this.load()}}])}
 lots(e:any){if(!this.ui.auth()){this.ui.detail(e);return}this.ui.run(async()=>this.ui.open(e.card.name,this.lotTpl,{...e,lots:await this.ui.api('/collection/'+encodeURIComponent(e.card.id)+'/lots')}))}
 saveLot(l:any){this.ui.run(async()=>{await this.ui.api('/collection/lots/'+encodeURIComponent(l.id),'PUT',{quantity:l.quantity});this.ui.close();this.load()})}
 openRanking(){this.ui.open('Esplora comandanti',this.rankingTpl);this.rank()}
 rank(append=false){this.ui.run(async()=>{this.rankStatus='Caricamento classifica EDHREC…';const r=await this.ui.api('/commanders'+params({q:this.rankQ,owned:this.rankOwned,page:append?this.rankNext:0}));this.rankRows=[...(append?this.rankRows:[]),...r.cards];this.rankNext=r.next;this.rankStatus=r.source})}
 rankMenu(x:any){this.ui.context(x.event,x.entry.card.name,[{label:'Dettagli carta',run:()=>this.ui.detail(x.entry)}])}
}
