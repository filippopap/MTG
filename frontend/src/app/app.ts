import {Component,inject,HostListener,OnInit} from '@angular/core';
import {CommonModule} from '@angular/common';
import {FormsModule} from '@angular/forms';
import {Studio} from './state';
import {Dashboard,Editor} from './decks';
import {Collection} from './collection';
import {Typical} from './typical';
import {Practice} from './practice';
import {Details,CardArt,Mana} from './cards';
@Component({selector:'app-root',standalone:true,imports:[CommonModule,FormsModule,Dashboard,Editor,Collection,Typical,Practice,Details,CardArt,Mana],template:`
 <header class="studio-header"><div class="brand"><div class="brand-mark">M</div><div><strong>MTG Deck Studio</strong><small>WEB</small></div></div>@if(ui.auth()){<div class="header-end"><span class="catalog-count">{{ui.catalog()|number}} carte nel catalogo</span><button class="btn btn-sm btn-secondary catalog-update" (click)="ui.run(ui.updateCatalog.bind(ui))">Aggiorna catalogo</button><button class="btn btn-sm btn-secondary" (click)="ui.logout()">Esci</button></div>}</header>
 @if(ui.auth()){
 <nav class="studio-nav"><button [class.active]="ui.page()==='dashboard'" (click)="ui.navigate('dashboard')">Dashboard</button><button [class.active]="ui.page()==='editor'" [disabled]="!ui.deck()" (click)="ui.navigate('editor')">Editor mazzo</button><button [class.active]="ui.page()==='collection'" (click)="ui.navigate('collection')">Collezione</button><button [class.active]="ui.page()==='typical'" (click)="ui.navigate('typical')">Mazzi tipici</button>@if(ui.deck()){<button [class.active]="ui.page()==='practice'" (click)="ui.navigate('practice')">Tavolo di prova</button>}</nav>}
 <div class="status-line" [class.busy]="ui.busy()>0"><span>@if(ui.busy()){<span class="spinner-border spinner-border-sm me-2"></span>Caricamento in corso…}@else{Pronto}</span>@if(ui.auth()){<span class="text-secondary">Database condiviso</span>}</div>
 <main class="studio-main">
 @if(!ui.ready()){<div class="loading-panel">Avvio applicazione…</div>}
 @else if(!ui.auth()){<div class="login-panel panel"><h1>Accedi</h1><p class="text-secondary">Usa la password del server MTG Deck Studio.</p><form (ngSubmit)="login()"><label class="form-label w-100">Password<input class="form-control" type="password" name="password" autocomplete="current-password" [(ngModel)]="password" required></label><button class="btn btn-primary w-100 mt-2" [disabled]="!password||ui.busy()>0">Accedi</button></form></div>}
 @else{@switch(ui.page()){@case('dashboard'){<studio-dashboard></studio-dashboard>}@case('editor'){<studio-editor></studio-editor>}@case('collection'){<studio-collection></studio-collection>}@case('typical'){<studio-typical></studio-typical>}@case('practice'){<studio-practice></studio-practice>}}}
 </main>
 @for(d of ui.dialogs();track d;let i=$index){<div class="dialog-backdrop" [hidden]="i!==ui.dialogs().length-1" (click)="ui.close()"><section class="studio-dialog" role="dialog" aria-modal="true" [attr.aria-label]="d.title" (click)="$event.stopPropagation()"><header><h2>{{d.title}}</h2><button class="btn btn-secondary close-dialog" (click)="ui.close()" aria-label="Chiudi">×</button></header><div class="dialog-body">
 @switch(d.kind){@case('template'){<ng-container *ngTemplateOutlet="d.template!;context:{$implicit:d.data}"></ng-container>}@case('detail'){<studio-details [entry]="d.data"></studio-details>}@case('form'){<form (ngSubmit)="submit(d)" class="form-stack">
 @for(f of d.fields;track f.key){@if(f.type==='checkbox'){<label class="form-check"><input class="form-check-input" type="checkbox" [(ngModel)]="d.data[f.key]" [name]="f.key"> {{f.label}}</label>}@else{<label class="form-label">{{f.label}}@switch(f.type){@case('select'){<select class="form-select" [(ngModel)]="d.data[f.key]" [name]="f.key">@for(v of f.values;track v){<option>{{v}}</option>}</select>}@case('textarea'){<textarea class="form-control" rows="12" [(ngModel)]="d.data[f.key]" [name]="f.key"></textarea>}@case('number'){<input class="form-control" type="number" [min]="f.min??null" [max]="f.max??null" [(ngModel)]="d.data[f.key]" [name]="f.key" required>}@default{<input class="form-control" type="text" [(ngModel)]="d.data[f.key]" [name]="f.key" [required]="f.key!=='pt'">}}</label>}}
 <div class="sticky-dialog-footer"><button type="button" class="btn btn-secondary" (click)="ui.close()">Annulla</button><button class="btn btn-primary" [disabled]="formPending">{{d.submitLabel}}</button></div></form>}}
 </div></section></div>}
 @if(ui.menu();as m){<div class="context-scrim" (click)="ui.menu.set(null)" (contextmenu)="$event.preventDefault();ui.menu.set(null)"><div class="context-menu" role="menu" [style.left.px]="menuX(m.x)" [style.top.px]="menuY(m.y,m.items.length)" (click)="$event.stopPropagation()"><div class="context-title">{{m.title}}</div>@for(item of m.items;track item.label){<button type="button" role="menuitem" [disabled]="item.disabled" [class.text-danger]="item.danger" (click)="ui.choose(item)">{{item.label}}</button>}<button type="button" class="context-cancel" (click)="ui.menu.set(null)">Annulla</button></div></div>}
 @if(ui.preview();as p){<div class="hover-preview" [style.left.px]="previewX(p.x)" [style.top.px]="previewY(p.y)"><studio-art [card]="p.card"></studio-art><strong>{{p.card.name}}</strong><studio-mana [value]="p.card.mana"></studio-mana></div>}
 @if(ui.notice()){<div class="studio-toast" role="status" [class.error]="ui.error()">{{ui.notice()}} <button class="btn-close" aria-label="Chiudi" (click)="ui.notice.set('')"></button></div>}
`})
export class App implements OnInit{
 ui=inject(Studio);password='';formPending=false;ngOnInit(){this.ui.init()}
 login(){this.ui.run(async()=>{await this.ui.login(this.password);this.password=''})}
 submit(d:any){if(this.formPending)return;this.formPending=true;this.ui.run(async()=>{try{await d.submit(d.data)}finally{this.formPending=false}})}
 menuX(x:number){return Math.max(8,Math.min(x,innerWidth-310))}menuY(y:number,n:number){return Math.max(8,Math.min(y,innerHeight-Math.min(520,65+n*42)))}previewX(x:number){return x+260<innerWidth?x+20:Math.max(4,x-245)}previewY(y:number){return Math.max(4,Math.min(y,innerHeight-370))}
 @HostListener('document:keydown',['$event']) key(e:KeyboardEvent){if(e.key==='Escape'){if(this.ui.menu())this.ui.menu.set(null);else if(this.ui.dialogs().length)this.ui.close();this.ui.preview.set(null)}}
}
