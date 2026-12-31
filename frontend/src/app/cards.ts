import {Component,Input,Output,EventEmitter,OnChanges,SimpleChanges,inject,effect,Directive,ElementRef,AfterViewInit,OnDestroy} from '@angular/core';
import {CommonModule} from '@angular/common';
import {FormsModule} from '@angular/forms';
import {Studio,price,COLUMNS,ZONES,canCommand,detailKey} from './state';
import {ContextDirective} from './gesture';
@Directive({selector:'[studioPrice]',standalone:true})
export class PriceWatch implements AfterViewInit,OnChanges,OnDestroy{
 @Input() studioPrice:any[]=[];private ui=inject(Studio);private element=inject(ElementRef);private stop?:()=>void;private inputKey="";
 ngAfterViewInit(){this.stop=this.ui.watchPrice(this.element.nativeElement,()=>this.studioPrice||[])}
 ngOnChanges(){const key=this.studioPrice?.map(c=>[c?.id,c?.price_scope,c?.price_eur,c?.market_checked_at,c?.price_attempted_at].join(":")).join("|")||"";if(key!==this.inputKey){this.inputKey=key;this.ui.schedulePrices()}}
 ngOnDestroy(){this.stop?.()}
}

@Component({selector:'studio-art',standalone:true,imports:[CommonModule,ContextDirective],template:`<div [studioContext]="false" studioHold (holdAction)="hold()">
 @if(src&&!failed){<img [src]="src" [alt]="card?.name||'Carta'" loading="lazy" decoding="async" draggable="false" (error)="fail()">}
 @else{<div class="art-placeholder"><span>{{card?.name||'Carta'}}</span><small>Immagine non disponibile</small></div>}
 @if(card?.game_changer===true||quantity>1){<span class="art-side-badges">@if(card?.game_changer===true){<span class="gc-overlay" title="Game Changer" aria-label="Game Changer">⚡</span>}@if(quantity>1){<span class="quantity-overlay" [attr.aria-label]="quantity+' copie'" [title]="quantity+' copie'">x{{quantity}}</span>}</span>}
</div>`})
export class CardArt implements OnChanges,AfterViewInit,OnDestroy{
 @Input() card:any;@Input() quantity=1;@Input() face=0;@Input() pieceUid?:number;@Input() version=0;src='';failed=false;fallback='';
 ui=inject(Studio);private element=inject(ElementRef);private stopPrice?:()=>void;private sourceKey='';private priceInputKey='';
 ngAfterViewInit(){this.stopPrice=this.ui.watchPrice(this.element.nativeElement,()=>this.pieceUid===undefined?[this.card]:[])}
 ngOnDestroy(){this.stopPrice?.()}
 constructor(){effect(()=>{this.ui.catalogCards();this.updateSource()})}
 ngOnChanges(){this.updateSource();const c=this.card,key=[c?.id,c?.price_scope,c?.price_eur,c?.market_checked_at,c?.price_attempted_at].join(":");if(key!==this.priceInputKey){this.priceInputKey=key;this.ui.schedulePrices()}}
 updateSource(){const c=this.ui.currentCard(this.card);const v=c?.catalog_revision||0;const local=this.pieceUid!==undefined?'/api/practice/piece/'+this.pieceUid+'/image?face='+this.face+'&v='+this.version+'-'+v:c?.id&&!c.unresolved?'/api/cards/'+encodeURIComponent(c.id)+'/image?face='+this.face+'&v='+v+(c._deck_art&&c.printing_id?'&printing_id='+encodeURIComponent(c.printing_id):''):'';const r=c?.images?.[this.face]||'';const remote=r&&v?r+(r.includes('?')?'&':'?')+'v='+v:r;const key=remote+'|'+local;if(key===this.sourceKey)return;this.sourceKey=key;this.src=remote||local;this.fallback=remote?local:'';this.failed=false}
 hold(){if(this.card&&!this.card.unresolved&&!this.element.nativeElement.closest("studio-details,.hover-preview"))this.ui.detail({card:this.card,uid:this.pieceUid})}
 fail(){if(this.fallback&&this.src!==this.fallback){this.src=this.fallback;this.fallback=''}else this.failed=true}
}
@Component({selector:'studio-mana',standalone:true,imports:[CommonModule],template:`<span class="mana" [attr.aria-label]="identity?'Identità '+value:'Mana '+value">@for(p of symbols;track $index){@if(p==='/'){<span class="mana-divider">/</span>}@else{<span class="mana-pip" [ngClass]="'mana-'+p">{{p}}</span>}}</span>`})
export class Mana { @Input() value='';@Input() identity=false;get symbols(){return this.identity?([...('WUBRG')].filter(v=>this.value?.includes(v)).join('')||'C').split(''):[...(this.value||'').matchAll(/\{([^}]+)\}|\/\//g)].map(m=>m[1]??'/')}}
@Component({selector:'studio-oracle',standalone:true,imports:[CommonModule,Mana],template:`<span class="oracle">@for(part of parts;track $index){@if(isSymbol(part)){<studio-mana [value]="part"></studio-mana>}@else{<span>{{part}}</span>}}</span>`})
export class OracleText{@Input() value='';isSymbol(p:string){return p.startsWith('{')&&p.endsWith('}')}get parts(){return (this.value||'').split(/(\{[^}]+\})/g)}}
import {TagSelection,matchesTags} from './tag-selection';
export {TagSelection,matchesTags} from './tag-selection';
@Component({selector:'studio-tag-filter',standalone:true,imports:[CommonModule,FormsModule],template:`
 <details class="role-filter-menu"><summary class="btn btn-secondary btn-sm">Etichette @if(value.labels.length){({{value.labels.length}} · {{value.mode}})} ▾</summary><div class="role-filter-panel">
 <div class="toolbar"><label class="small"><input type="radio" [name]="radioName" [checked]="value.mode==='OR'" (change)="mode('OR')"> OR</label><label class="small"><input type="radio" [name]="radioName" [checked]="value.mode==='AND'" (change)="mode('AND')"> AND</label><button class="btn btn-sm btn-secondary ms-auto" (click)="clear()">Azzera</button></div>
 <input class="form-control form-control-sm" placeholder="Cerca etichetta" [(ngModel)]="query">
 <div class="role-filter-options">@for(t of visible;track t){<label><input type="checkbox" class="form-check-input" [checked]="value.labels.includes(t)" (change)="toggle(t)"> {{t}}</label>}@empty{<small class="text-secondary">Nessuna etichetta</small>}</div>
 <small class="text-secondary">{{value.mode==='AND'?'Tutte le etichette selezionate':'Almeno una delle etichette selezionate'}}</small>@if(loadedOnly){<small class="text-secondary d-block">Risultati caricati</small>}
 </div></details>`})
export class TagFilter{
 private static serial=0;radioName='tag-mode-'+ ++TagFilter.serial;
 @Input() options:string[]=[];@Input() loadedOnly=false;@Input() value:TagSelection={labels:[],mode:'OR'};@Output() valueChange=new EventEmitter<TagSelection>();query='';
 get visible(){return [...new Set([...this.options,...this.value.labels])].filter(t=>t.toLocaleLowerCase().includes(this.query.toLocaleLowerCase())).sort((a,b)=>a.localeCompare(b))}
 mode(mode:'AND'|'OR'){this.valueChange.emit({...this.value,mode})}
 toggle(t:string){this.valueChange.emit({...this.value,labels:this.value.labels.includes(t)?this.value.labels.filter(x=>x!==t):[...this.value.labels,t]})}
 clear(){this.valueChange.emit({...this.value,labels:[]});this.query=''}
}
@Component({selector:'studio-tag-dots',standalone:true,imports:[CommonModule],template:`<span class="role-dots">@for(tag of tags;track tag){<span class="role-dot" [attr.title]="tag" [attr.aria-label]="tag" tabindex="0" (mouseenter)="ui.preview.set(null)"><span class="role-tooltip">{{tag}}</span></span>}</span>`})
export class TagDots{@Input() card:any;ui=inject(Studio);get tags():string[]{return this.ui.currentCard(this.card)?.role_tags||[]}}
@Component({selector:'studio-card-tags',standalone:true,imports:[CommonModule,FormsModule],template:`
 <section class="card-tag-editor"><h4>Etichette</h4><div class="role-chips">@for(tag of tags;track tag){<span class="role-chip" [title]="auto.includes(tag)?'Automatica':'Manuale'">{{tag}} @if(ui.auth()){<button type="button" [disabled]="busy" (click)="remove(tag)" [attr.aria-label]="'Rimuovi '+tag">×</button>}</span>}@empty{<small class="text-secondary">Nessuna etichetta</small>}</div>
 @if(ui.auth()){<div class="toolbar mt-2"><input class="form-control grow" list="role-label-options" placeholder="Scegli o scrivi un'etichetta" [(ngModel)]="draft" (keydown.enter)="add()"><datalist id="role-label-options">@for(t of available;track t){<option [value]="t"></option>}</datalist><button class="btn btn-sm btn-secondary" [disabled]="busy||!draft.trim()" (click)="add()">+ Etichetta</button><button class="btn btn-sm btn-secondary" [disabled]="busy" (click)="save(auto)">Ripristina automatiche</button></div>}@else{<small class="text-secondary">Accedi per modificare le etichette.</small>}
 <button type="button" class="btn btn-sm btn-secondary mt-2" (click)="showHistory=!showHistory">{{showHistory?'Nascondi storico':'Storico etichette'}}</button>
 @if(showHistory){<div class="tag-history">@for(h of history;track h.id){<p><small>{{h.created|date:'dd/MM/yy HH:mm'}} · {{h.actor}}</small><br>{{parse(h.before_tags)}} → {{parse(h.after_tags)}}</p>}@empty{<p class="text-secondary">Nessuna modifica manuale.</p>}</div>}
 </section>`})
export class CardTags implements OnChanges{
 @Input() card:any;ui=inject(Studio);tags:string[]=[];auto:string[]=[];available:string[]=[];history:any[]=[];draft='';busy=false;showHistory=false;seq=0;
 parse(s:string){try{return JSON.parse(s).join(', ')||'—'}catch{return '—'}}
 async ngOnChanges(){const seq=++this.seq;this.tags=this.card?.role_tags||[];this.auto=this.card?.auto_tags||[];this.history=[];this.draft='';this.showHistory=false;this.busy=false;try{const r=await this.ui.api('/cards/'+encodeURIComponent(this.card.id)+'/tags','GET',undefined,true);if(seq===this.seq)this.use(r)}catch{}}
 use(r:any){this.tags=r.card.role_tags||[];this.auto=r.card.auto_tags||[];this.available=r.available||[];this.history=r.history||[];const {role_tags,auto_tags,tag_added,tag_removed}=r.card;this.ui.tagPatches.update(old=>({...old,[r.card.id]:{role_tags,auto_tags,tag_added,tag_removed}}))}
 add(){const t=this.draft.trim();if(t&&!this.tags.some(x=>x.toLowerCase()===t.toLowerCase()))this.save([...this.tags,t]);this.draft=''}
 remove(t:string){this.save(this.tags.filter(x=>x!==t))}
 async save(tags:string[]){if(this.busy)return;this.busy=true;const seq=this.seq,id=this.card.id;try{const r=await this.ui.api('/cards/'+encodeURIComponent(id)+'/tags','PUT',{tags});if(seq===this.seq){this.use(r);if(this.ui.deck()?.entries?.some((e:any)=>e.card.id===id))await this.ui.refreshDeck();this.ui.toast('Etichette aggiornate')}}catch(e:any){this.ui.toast(e.message,true)}finally{if(seq===this.seq)this.busy=false}}
}
@Component({selector:'studio-ownership',standalone:true,template:`@if(owned!=null){<span class="ownership-check" [class.owned]="!!owned" role="img" [attr.aria-label]="owned?'In collezione':'Non in collezione'" [title]="owned?'In collezione':'Non in collezione'">{{owned?'✓':'○'}}</span>}`})
export class Ownership{@Input() owned:any;}
@Component({selector:'studio-art-gallery',standalone:true,imports:[CommonModule,FormsModule],template:`
 <section class="printing-gallery" [class.embedded-gallery]="!editable">
  <div class="toolbar">
   <input class="form-control grow" placeholder="Filtra per espansione, artista o lingua" aria-label="Filtra illustrazioni" [(ngModel)]="query">
   <button class="btn btn-sm btn-secondary" [disabled]="loading||saving" (click)="load(true)">Aggiorna stampe</button>
   @if(canEdit&&entry.card._deck_art){<button class="btn btn-sm btn-secondary" [disabled]="saving" (click)="choose(null)">Ripristina art predefinita</button>}
  </div>
  @if(loading){<p class="text-secondary" role="status">Caricamento delle illustrazioni…</p>}
  @if(error){<p class="text-warning small">{{error}}</p>}
  @if(groups.length){
   <div class="small text-secondary mb-2">{{filteredGroups.length}} illustrazioni · {{filteredPrintCount}} stampe</div>
   <div class="printing-grid">@for(g of filteredGroups;track g.key){<article class="printing-tile" [class.chosen]="isCurrent(g)">
    @let p = displayed(g);<div class="printing-faces">@for(url of (p.thumbnails?.length?p.thumbnails:p.images);track $index){<img [src]="url" [alt]="entry.card.name+' · '+p.artist" loading="lazy" decoding="async">}</div>
    <b>{{p.artist||'Artista non disponibile'}}</b>
    <small>{{p.set_name}} · {{p.collector}} · {{(p.lang||'').toUpperCase()}}</small>
    <details class="printing-editions"><summary>{{g.count}} {{g.count===1?'stampa':'stampe'}} {{isCurrent(g)?'· Art attuale':''}}</summary>@for(p of g.editions;track p.printing_id){<a [href]="p.url" target="_blank" rel="noopener noreferrer" [title]="p.set_name">{{p.set}} · {{p.collector}} · {{(p.lang||'').toUpperCase()}}</a>}</details>
    @if(canEdit){@if(g.count>1){<label class="small">Stampa<select class="form-select form-select-sm" [attr.aria-label]="'Stampa di '+p.artist" [ngModel]="chosenId(g)" (ngModelChange)="choices[g.key]=$event">@for(e of g.editions;track e.printing_id){<option [value]="e.printing_id">{{e.set_name||e.set}} · {{e.collector}} · {{(e.lang||'').toUpperCase()}}{{e.printing_id===currentId?' ✓':''}}</option>}</select></label>}<button type="button" class="btn btn-sm btn-primary" [disabled]="saving||chosenId(g)===currentId" (click)="choose(chosenId(g))">{{chosenId(g)===currentId?'Stampa attuale':'Usa questa stampa'}}</button>}
   </article>}@empty{<p class="text-secondary">Nessuna illustrazione corrisponde al filtro.</p>}</div>
  }@else if(!loading&&!error){<p class="text-secondary">Nessuna illustrazione disponibile.</p>}
 </section>
`})
export class ArtGallery implements OnChanges,OnDestroy{
 @Input() entry:any;@Input() editable=false;
 ui=inject(Studio);groups:any[]=[];choices:Record<string,string>={};prints=new Map<string,any>();loading=false;saving=false;query='';error='';private serial=0;private cid='';private alive=true;
 get canEdit(){return !!(this.editable&&this.entry?.art_editable&&this.entry.deck_id&&this.ui.deck()?.id===this.entry.deck_id&&this.ui.deck()?.editable)}
 get currentId(){const e=this.entry,d=this.ui.deck();return (this.editable&&e?.deck_id===d?.id?d?.entries.find((x:any)=>x.card.id===e.card.id&&x.zone===e.zone)?.card?.printing_id:null)||e?.card?.printing_id}
 isCurrent(g:any){return g.editions.some((p:any)=>p.printing_id===this.currentId)}
 chosenId(g:any){return this.choices[g.key]|| (this.isCurrent(g)?this.currentId:g.representative.printing_id)}
 displayed(g:any){return this.canEdit?(this.prints.get(this.chosenId(g))||g.representative):g.representative}
 get filteredGroups(){const q=this.query.trim().toLowerCase();return this.groups.filter(g=>!q||g.editions.some((p:any)=>[p.set,p.set_name,p.collector,p.artist,p.lang].join(' ').toLowerCase().includes(q)))}
 get filteredPrintCount(){return this.filteredGroups.reduce((n,g)=>n+g.count,0)}
 ngOnChanges(){const id=this.entry?.card?.id||'';if(id===this.cid)return;this.cid=id;this.groups=[];this.choices={};this.prints.clear();this.query='';this.error='';this.load()}
 ngOnDestroy(){this.alive=false;this.serial++}
 async load(force=false){const cid=this.cid;if(!cid)return;const seq=++this.serial;this.loading=true;this.error='';try{const r=await this.ui.api('/cards/'+encodeURIComponent(cid)+'/printings'+(force?'?force=true':''),'GET',undefined,true);if(seq===this.serial){this.groups=r.groups||[];this.choices={};this.prints=new Map((r.printings||[]).map((p:any)=>[p.printing_id,p]));this.error=r.error?(r.stale?'Cache precedente · ':'')+r.error:''}}catch(e:any){if(seq===this.serial)this.error=e.message}finally{if(seq===this.serial)this.loading=false}}
 async choose(printing_id:string|null){const e=this.entry;if(!this.canEdit||this.saving)return;this.saving=true;try{const d=await this.ui.api('/decks/'+e.deck_id+'/art/'+encodeURIComponent(e.card.id),'PUT',{printing_id});if(this.ui.deck()?.id===d.id)this.ui.deck.set(d);this.ui.toast('Illustrazione salvata nel mazzo');if(this.alive)this.ui.close()}catch(err:any){this.ui.toast(err.message,true)}finally{this.saving=false}}
}

@Component({selector:'studio-details',standalone:true,imports:[CommonModule,FormsModule,CardArt,Mana,OracleText,CardTags,Ownership,ArtGallery],template:`
 @if(ui.currentCard(shownEntry?.card);as c){<div class="detail-navigation"><button class="btn btn-sm btn-secondary" aria-label="Carta precedente" [disabled]="index<=0" (click)="step(-1)" (touchend)="navTap($event,-1)">‹ Precedente</button><span>{{index<0?1:index+1}} / {{sequence.length||1}}</span><button class="btn btn-sm btn-secondary" aria-label="Carta successiva" [disabled]="index<0||index>=sequence.length-1" (click)="step(1)" (touchend)="navTap($event,1)">Successiva ›</button></div><div class="details-layout" (touchstart)="touchStart($event)" (touchend)="touchEnd($event)" (touchcancel)="touch=null"><div class="detail-art"><studio-art [card]="c" [pieceUid]="entry.uid" [face]="face"></studio-art><div class="price-line">{{price(c)}} <small>Cardmarket</small></div>@if(c.id&&!c.unresolved&&!c.is_token){<div class="market-links"><a class="btn btn-sm btn-secondary" [href]="market||marketFallback(c)" target="_blank" rel="noopener noreferrer">CardMarket ↗</a><button type="button" class="btn btn-sm btn-secondary" (click)="cardtrader(c)" [disabled]="marketBusy">CardTrader ↗</button></div><div class="market-links">@if(ui.canCollect(c)&&!entry?.token){<button class="btn btn-sm btn-primary" (click)="ui.addToCollection(entry)">+ Collezione</button>}<button class="btn btn-sm btn-secondary" (click)="ui.openResearch(c)">Ricerca carta</button>@if(canCommand(c)){<button class="btn btn-sm btn-primary" (click)="ui.openTypical([c])">Mazzo tipico</button>}<button class="btn btn-sm btn-secondary" (click)="refresh()">Aggiorna dati carta</button><button class="btn btn-sm btn-secondary" (click)="toggleArt()">Illustrazioni alternative</button></div>}@if((c.images?.length||0)>1){<button class="btn btn-sm btn-secondary w-100" (click)="face=(face+1)%c.images.length">Altra faccia</button>}</div><div><h3>{{c.name}}</h3><studio-mana [value]="c.mana"></studio-mana><p class="text-secondary">{{c.type}} · MV {{c.cmc??'—'}}</p><div class="oracle"><studio-oracle [value]="c.oracle"></studio-oracle></div><p class="small text-secondary mt-2">@if(entry.editor_entry){@if(entry.show_collection&&entry.owned!=null){<studio-ownership [owned]="entry.owned"></studio-ownership> · }}@else{Possedute: {{entry.owned??'—'}} · }Game Changer: {{c.game_changer===true?'Sì':c.game_changer===false?'No':'—'}}</p>@if(c.id&&!c.unresolved&&!c.is_token){<studio-card-tags [card]="entry.card"></studio-card-tags>}<div class="stat-line"><span>Salt score · EDHREC</span><b>{{saltLoading?'…':saltData?.salt==null?'—':(saltData.salt|number:'1.2-2')}} @if(saltData?.stale){<small> (cache precedente)</small>}</b></div>@if(saltData?.local_weight!=null){<small class="text-secondary" [title]="saltData.local_reasons.join(' · ')">Peso Salt nel modello locale: {{saltData.local_weight}}</small>}<h4>Ruling</h4>@if(loading){<p class="text-secondary">Caricamento ruling…</p>}@else if(rulings===null){<p class="text-secondary">Ruling non disponibili.</p>}@else if(!rulings.length){<p class="text-secondary">Nessun ruling registrato.</p>}@else{@for(r of rulings;track $index){<p class="small"><span class="text-secondary">{{r.date}}</span> · {{r.text}}</p>}}</div></div>@if(artOpen){<div class="toolbar mt-3"><h4 class="grow">Illustrazioni alternative</h4><button class="btn btn-sm btn-secondary" (click)="artOpen=false">Chiudi</button></div><studio-art-gallery [entry]="shownEntry"></studio-art-gallery>}}
`})
export class Details implements OnChanges{
 canCommand=canCommand;async refresh(){await this.ui.refreshCards([this.entry]);await this.ngOnChanges()}
 @Input() entry:any;@Input() sequence:any[]=[];@Output() navigateEntry=new EventEmitter<any>();
 get shownEntry(){const e=this.entry,d=this.ui.deck();return e?.deck_id&&d?.id===e.deck_id?d.entries.find((x:any)=>x.card.id===e.card.id&&x.zone===e.zone)||e:e}
 get index(){return this.sequence.findIndex(e=>detailKey(e)===detailKey(this.entry))}
 step(n:number){const i=this.index+n;if(this.index>=0&&i>=0&&i<this.sequence.length)this.navigateEntry.emit(this.sequence[i])}
 navTap(e:TouchEvent,n:number){if(e.cancelable)e.preventDefault();this.step(n)}
 touch:{x:number,y:number}|null=null;
 touchStart(e:TouchEvent){const t=e.touches[0];this.touch=e.touches.length===1?{x:t.clientX,y:t.clientY}:null}
 touchEnd(e:TouchEvent){const t=e.changedTouches[0],start=this.touch;this.touch=null;if(!start||!t)return;const x=t.clientX-start.x,y=t.clientY-start.y;if(Math.abs(x)>60&&Math.abs(x)>Math.abs(y)*1.5)this.step(x<0?1:-1)}
 artOpen=false;saltData:any=null;saltLoading=false;
 toggleArt(){this.artOpen=!this.artOpen}
 async loadSalt(cid:string,seq:number){this.saltLoading=true;try{const r=await this.ui.api('/cards/'+encodeURIComponent(cid)+'/salt','GET',undefined,true);if(seq===this.seq)this.saltData=r}catch{}finally{if(seq===this.seq)this.saltLoading=false}}
 price=price;face=0;loading=false;rulings:any[]|null=null;private seq=0;ui=inject(Studio);market="";marketBusy=false;
 marketFallback(c:any){return "https://www.cardmarket.com/en/Magic/Products/Search?searchString="+encodeURIComponent(c.name)}
 async cardtrader(c:any){this.marketBusy=true;const tab=window.open("about:blank","_blank");if(tab)tab.opener=null;try{const r=await this.ui.api("/cards/"+encodeURIComponent(c.id)+"/cardtrader");if(tab)tab.location.href=r.url;else window.location.href=r.url}catch(e:any){tab?.close();this.ui.toast(e.message||"CardTrader non disponibile",true)}finally{this.marketBusy=false}}
 async ngOnChanges(changes?:SimpleChanges){if(changes&&!changes['entry'])return;const seq=++this.seq;this.face=0;this.rulings=null;this.market="";this.saltData=null;this.saltLoading=false;this.artOpen=false;const c=this.entry?.card;if(!c?.id||c.unresolved||(c.is_token||this.entry?.token)&&!c.copy_of){this.loading=false;return}this.loading=true;this.loadSalt(c.id,seq);try{const r=await this.ui.api('/cards/'+encodeURIComponent(c.id)+'/details');if(seq===this.seq){this.rulings=r.rulings;this.market=r.markets?.cardmarket||""}}catch{}finally{if(seq===this.seq)this.loading=false}}
}
// Generic card list/grid, shared by editor, search, collection, EDHREC and typical.
@Component({selector:'studio-cards',standalone:true,imports:[CommonModule,FormsModule,CardArt,Mana,ContextDirective,PriceWatch,TagDots,TagFilter,Ownership],template:`
 @if(!compactSingle&&(tagOptions.length||tagFilter.labels.length)){<div class="role-filter"><studio-tag-filter [options]="tagOptions" [(value)]="tagFilter" [loadedOnly]="true"></studio-tag-filter></div>}
 @if(rows.length&&!compactSingle&&showRefresh){<div class="text-end mb-2"><button class="btn btn-sm btn-secondary" (click)="ui.refreshCards(rows)">Aggiorna dati carte</button></div>}
 @if(view==='Elenco dettagliato'){
 <div class="table-responsive card-list"><table class="table table-sm table-hover align-middle mb-0"><thead><tr>@for(col of orderedColumns;track col){<th>{{col==='#0'?'Mana':col}}</th>}@if(contextEnabled){<th></th>}@if(swapPreview){<th>Scambio</th>}</tr></thead><tbody>
 @for(e of visibleRows;track key(e)){<tr [studioPrice]="e.partners?.length?e.partners:[e.card]" tabindex="0" [class.table-active]="key(e)===selected" [class.revision-add]="e.revision_kind==='add'" [class.revision-remove]="e.revision_kind==='remove'" [class.swap-add]="e.swap_kind==='add'" [class.swap-cut]="e.swap_kind==='cut'" [class.swap-selected]="e.swap_selected===true" [studioContext]="contextEnabled" studioHold (holdAction)="holdDetails(e)" (contextAction)="openMenu($event,e)" (click)="choose(e)" (keydown.enter)="choose(e)" (dblclick)="showDetails(e)" (mouseenter)="hover($event,e)" (mouseleave)="ui.preview.set(null)">
 @for(col of orderedColumns;track col){<td [class.card-name]="col==='Nome'">@if(col==='#0'){<studio-mana [value]="ui.currentCard(e.card)?.mana"></studio-mana>}@else if(col==='Identità'){<studio-mana [value]="ui.currentCard(e.card)?.colors" [identity]="true"></studio-mana>}@else if(col==='In collezione'){<studio-ownership [owned]="e.owned"></studio-ownership>}@else{ {{cell(e,col)}} @if(col==='Nome'){<studio-tag-dots [card]="e.card"></studio-tag-dots>} @if(col==='Nome'&&e.swap_kind){<span class="swap-mark">{{e.swap_kind==='add'?'+1':'−1'}}</span>} @if(col==='Nome'&&ui.currentCard(e.card)?.game_changer===true){<span class="gc-inline" title="Game Changer" aria-label="Game Changer">⚡</span>} }</td>}
 @if(contextEnabled){<td class="text-end"><button class="btn btn-sm action-dots" type="button" aria-label="Azioni carta" (click)="$event.stopPropagation();openMenu($event,e)">⋯</button></td>}@if(swapPreview){<td class="swap-actions-cell"><ng-container *ngTemplateOutlet="swapActions;context:{$implicit:e}"></ng-container></td>}</tr>}
 </tbody></table></div>
 }@else if(view==='Elenco compatto'){
 <div class="compact-card-list" [class.single]="compactSingle">
 @for(e of visibleRows;track key(e)){<div class="compact-card-row" [studioPrice]="e.partners?.length?e.partners:[e.card]" tabindex="0" [class.selected]="key(e)===selected" [class.revision-add]="e.revision_kind==='add'" [class.revision-remove]="e.revision_kind==='remove'" [class.swap-add]="e.swap_kind==='add'" [class.swap-cut]="e.swap_kind==='cut'" [class.swap-selected]="e.swap_selected===true" [studioContext]="contextEnabled" studioHold (holdAction)="holdDetails(e)" (contextAction)="openMenu($event,e)" (click)="choose(e)" (keydown.enter)="choose(e)" (dblclick)="showDetails(e)" (mouseenter)="hover($event,e)" (mouseleave)="ui.preview.set(null)" [attr.title]="cell(e,'Nome')">
 @if(columns.includes('Q.tà')){<span class="compact-qty">{{e.quantity??'—'}}</span>}
 <span class="compact-name-block"><span class="compact-name">{{shortName(e)}} @if(e.swap_kind){<span class="swap-mark">{{e.swap_kind==='add'?'+1':'−1'}}</span>}</span><studio-tag-dots [card]="e.card"></studio-tag-dots></span><span class="compact-flags"> @if(e.card?.name?.includes(' // ')&&!e.partners?.length){<span title="Carta a più facce">↻</span>} @if(ui.currentCard(e.card)?.game_changer===true){<span class="gc-inline" title="Game Changer" aria-label="Game Changer">⚡</span>}</span>
 @if(columns.includes('#0')){<studio-mana [value]="ui.currentCard(e.card)?.mana"></studio-mana>}
 @if(columns.includes('Identità')){<studio-mana [value]="ui.currentCard(e.card)?.colors" [identity]="true"></studio-mana>}
 @for(col of compactFields;track col){@if(col==='In collezione'){<studio-ownership [owned]="e.owned"></studio-ownership>}@else{<span class="compact-meta" [attr.title]="col+': '+cell(e,col)">{{cell(e,col)}}</span>}}
 @if(columns.includes('Cardmarket €')){<span class="compact-price">{{price(ui.currentCard(e.card))}}</span>}
 @if(contextEnabled){<button class="btn action-dots compact-more" type="button" aria-label="Azioni carta" (click)="$event.stopPropagation();openMenu($event,e)">⋯</button>}@if(swapPreview){<ng-container *ngTemplateOutlet="swapActions;context:{$implicit:e}"></ng-container>}
 </div>}
 </div>
 }@else {
 <div class="art-grid" [class.detailed]="view==='Griglia dettagliata'">@for(e of visibleRows;track key(e)){<div class="art-tile" [class.selected]="key(e)===selected" [class.revision-add]="e.revision_kind==='add'" [class.revision-remove]="e.revision_kind==='remove'" [class.swap-add]="e.swap_kind==='add'" [class.swap-cut]="e.swap_kind==='cut'" [class.swap-selected]="e.swap_selected===true"><button type="button" class="art-button" [attr.aria-label]="e.card?.name||e.name" [studioContext]="contextEnabled" studioHold (holdAction)="holdDetails(e)" (contextAction)="openMenu($event,e)" (click)="choose(e)" (dblclick)="showDetails(e)" (mouseenter)="e.swap_kind&&hover($event,e)" (mouseleave)="ui.preview.set(null)">
 @if(e.partners?.length){<div class="partner-mini">@for(p of e.partners;track p.id){<studio-art [card]="p"></studio-art>}</div>}@else{<studio-art [card]="e.card||{name:e.name,unresolved:true}" [quantity]="showQuantityBadge?(e.quantity??1):1"></studio-art>}
 @if(view==='Griglia'&&columns.includes('In collezione')&&e.owned!=null){<span class="ownership-overlay"><studio-ownership [owned]="e.owned"></studio-ownership></span>}
 @if(view==='Griglia dettagliata'){<div class="art-caption"><strong>{{cell(e,'Nome')}} <studio-tag-dots [card]="e.card"></studio-tag-dots></strong>@for(col of columns;track col){@if(col!=='Nome'){@if(col==='#0'){<span class="caption-line"><studio-mana [value]="ui.currentCard(e.card)?.mana"></studio-mana></span>}@else if(col==='Identità'){<span class="caption-line"><studio-mana [value]="ui.currentCard(e.card)?.colors" [identity]="true"></studio-mana></span>}@else if(col==='In collezione'){<studio-ownership [owned]="e.owned"></studio-ownership>}@else{<small [title]="col+': '+cell(e,col)">{{col}}: {{cell(e,col)}}</small>}}}</div>}</button>
 @if(contextEnabled){<button class="btn btn-sm tile-more" aria-label="Azioni carta" (click)="openMenu($event,e)">⋯</button>}@if(e.swap_kind){<div class="swap-tile-label">{{e.swap_kind==='add'?'+1 Aggiunta':'−1 Taglio'}}</div>}@if(swapPreview){<ng-container *ngTemplateOutlet="swapActions;context:{$implicit:e}"></ng-container>}</div>}</div>
 }
 <ng-template #swapActions let-e><span class="swap-row-actions" [class.swap-empty-actions]="!e.swap_kind">@if(e.swap_kind){<button type="button" class="btn btn-sm swap-accept" [title]="e.swap_selected?'Deseleziona scambio':'Seleziona scambio'" [attr.aria-label]="e.swap_selected?'Deseleziona scambio':'Seleziona scambio'" [attr.aria-pressed]="!!e.swap_selected" [class.active]="e.swap_selected" [disabled]="swapBusy" (click)="$event.stopPropagation();swapAction.emit({entry:e,accept:true})">✓</button><button type="button" class="btn btn-sm swap-reject" title="Scarta questo suggerimento" aria-label="Scarta questo suggerimento" [disabled]="swapBusy" (click)="$event.stopPropagation();swapAction.emit({entry:e,accept:false})">×</button>}</span></ng-template>
 @if(!rows.length){<p class="empty-state">Nessuna carta da visualizzare.</p>}
`})
export class Cards{
 @Input() rows:any[]=[];@Input() navigationRows:any[]|null=null;@Input() columns:string[]=COLUMNS;@Input() view='Elenco dettagliato';@Input() selected='';@Input() contextEnabled=true;@Input() compactSingle=false;@Input() showRefresh=true;@Input() showQuantityBadge=false;@Input() swapPreview=false;@Input() swapBusy=false;@Output() swapAction=new EventEmitter<{entry:any;accept:boolean}>();
 price=price;
 shortName(e:any){return e.partners?.length?e.partners.map((p:any)=>p.name).join(" + "):String(this.cell(e,'Nome')||'').split(' // ')[0]}
 tagFilter:TagSelection={labels:[],mode:'OR'};get tagOptions():string[]{return [...new Set<string>(this.rows.flatMap(e=>this.ui.currentCard(e.card)?.role_tags||[]))].sort((a,b)=>a.localeCompare(b))}
 get visibleRows(){return this.compactSingle?this.rows:this.rows.filter(e=>matchesTags(this.ui.currentCard(e.card),this.tagFilter))}
 get orderedColumns(){const cols=[...this.columns];const i=cols.indexOf('#0'),n=cols.indexOf('Nome');if(i>=0&&n>=0&&i<n){cols.splice(i,1);cols.splice(cols.indexOf('Nome')+1,0,'#0')}return cols}
 get compactFields(){return ['In collezione','Possedute','Inclusione %','Affinità','Sinergia %'].filter(c=>this.columns.includes(c))}
 @Output() pick=new EventEmitter<any>();@Output() details=new EventEmitter<any>();@Output() menu=new EventEmitter<{event:any;entry:any}>(); ui=inject(Studio);
 choose(e:any){this.ui.setDetailSequence(this.navigationRows||this.rows,e);this.pick.emit(e)}
 holdDetails(e:any){const rows=this.navigationRows||this.rows;if(e.partners?.length){this.ui.detail({card:e.partners[0]},e.partners.map((card:any)=>({card})));return}this.ui.detail(e,rows)}
 showDetails(e:any){this.ui.setDetailSequence(this.navigationRows||this.rows,e);this.details.emit(e)}
 openMenu(event:any,e:any){this.ui.setDetailSequence(this.navigationRows||this.rows,e);this.menu.emit({event,entry:e});const m=this.ui.menu();const links=this.ui.cardLinks(e);if(m){this.ui.menu.set({...m,items:[...m.items,...links.filter(i=>!m.items.some(x=>x.label===i.label))]})}else if(links.length)this.ui.context(event,e.card?.name||e.name,links)}
 key(e:any){return String(e.key??e.card?.id??e.name)}
 cell(e:any,col:string){const c=this.ui.currentCard(e.card)||{};switch(col){case 'Nome':return c.name||e.name;case 'Q.tà':return e.quantity??'—';case 'Tipo':return c.type||'—';case 'Possedute':return e.owned??'—';case 'Cardmarket €':return price(c);case 'Foil €':return price(c,true);case 'Game Changer':return c.game_changer===true?'Sì':c.game_changer===false?'No':'—';case 'Stampa':return [c.set,c.collector].filter(Boolean).join(' ')||'—';case 'Rarità':return c.rarity||'—';case 'MV':return c.cmc??'—';case 'Zona':return ZONES[e.zone]||e.zone;case 'Inclusione %':return e.pct==null?'—':Number(e.pct).toFixed(1)+'%';case 'Lift ×':return e.lift==null?'—':Number(e.lift).toFixed(2)+'×';case 'Sinergia %':return e.synergy==null?'—':Number(e.synergy).toFixed(1)+'%';case 'Mazzi':return e.num??e.rank?.num_decks??'—';case 'Nel mazzo':return e.in_deck??0;case 'Categoria':return e.group||'—';case 'Tag':return (e.tags||e.shared||[]).join(' · ')||'—';case 'Fonte':return e.tag_source||(e.edhrec?'EDHREC':'Stimata dal testo');case 'Affinità':return e.score==null?'—':e.score+'%';default:return e[col]??'—'}}
 hover(ev:MouseEvent,e:any){if(window.matchMedia('(hover: hover) and (pointer: fine)').matches&&e.card&&!e.card.unresolved&&!e.partners?.length&&!this.ui.menu())this.ui.preview.set({card:e.card,x:ev.clientX,y:ev.clientY,reason:e.swap_reason})}
}
