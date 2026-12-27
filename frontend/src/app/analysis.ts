import {Component,Input,inject,OnInit} from '@angular/core';
import {CommonModule} from '@angular/common';
import {FormsModule} from '@angular/forms';
import {Studio} from './state';
import {CardArt,OracleText} from './cards';

@Component({selector:'studio-analysis',standalone:true,imports:[CommonModule,FormsModule,CardArt,OracleText],template:`
 @if(ui.deck()?.analysis;as a){
 <div class="analysis-panel"><nav class="zone-tabs analysis-tabs" aria-label="Analisi mazzo"><button [class.active]="tab==='power'" (click)="tab='power'">Power level</button><button [class.active]="tab==='bracket'" (click)="tab='bracket'">Bracket {{a.bracket}}</button><button [class.active]="tab==='combos'" (click)="tab='combos'">Combo @if(a.combo_status==='ok'){<span>{{a.combos.length}}</span>}</button><button [class.active]="tab==='rule0'" (click)="tab='rule0'">Rule 0</button></nav>
 @if(tab==='power'){
 <div class="score-compact-list">
 <article class="panel score-compact"><div class="score-compact-head"><div><h3>Power locale</h3><small class="score-source">MTG Deck Studio · stima</small></div><b class="score-number">{{a.power==null?'—':(a.power|number:'1.1-1')}}<small>/10</small></b><button class="btn btn-secondary btn-sm" (click)="toggle('local')" [attr.aria-expanded]="expanded.has('local')">Dettagli {{expanded.has('local')?'▴':'▾'}}</button></div>
 @if(expanded.has('local')){<div class="score-expanded"><p>{{a.method}}</p>@if(a.combo_status!=='ok'){<p class="text-warning">Combo non ancora verificate</p>}@for(w of a.warnings;track w){<p class="text-warning">{{w}}</p>}@for(k of a.components|keyvalue;track k.key){<div class="stat-line"><span>{{k.key}}</span><b>+{{k.value}}</b></div>}</div>}</article>
 <article class="panel score-compact"><div class="score-compact-head"><div><h3>Consistenza iniziale</h3><small class="score-source">MTG Deck Studio · modello probabilistico</small></div><b class="score-number">{{a.scores?.consistency?.value==null?'—':(a.scores.consistency.value|number:'1.1-1')}}<small>/10</small></b><button class="btn btn-secondary btn-sm" (click)="toggle('consistency')" [attr.aria-expanded]="expanded.has('consistency')">Dettagli {{expanded.has('consistency')?'▴':'▾'}}</button></div>
 @if(expanded.has('consistency')){<div class="score-expanded"><p>{{a.scores?.consistency?.method}}</p><div class="stat-line"><span>2–4 terre in 7 carte</span><b>{{pct(a.scores?.consistency?.opening_lands)}}</b></div><div class="stat-line"><span>Ramp ≤2 MV in 9 carte</span><b>{{pct(a.scores?.consistency?.early_ramp)}}</b></div><div class="stat-line"><span>Non terra ≤2 MV in 9 carte</span><b>{{pct(a.scores?.consistency?.early_play)}}</b></div></div>}</article>
 @for(p of providers;track p.key){<article class="panel score-compact"><div class="score-compact-head"><div><h3>{{p.name}}</h3><small class="score-source">Fonte esterna · {{a.scores?.external?.[p.key]?.mode||'Da calcolare'}}</small></div><b class="score-number">{{a.scores?.external?.[p.key]?.value==null?'—':(a.scores.external[p.key].value|number:'1.1-2')}}<small>/{{p.scale}}</small></b><div class="score-compact-actions"><button class="btn btn-primary btn-sm" [disabled]="!ui.deck().editable||!a.scores?.ready?.[p.key]||busy" (click)="calculate(p.key)">{{active===p.key?'Calcolo…':'Calcola'}}</button><button class="btn btn-secondary btn-sm" (click)="toggle(p.key)" [attr.aria-expanded]="expanded.has(p.key)">Dettagli {{expanded.has(p.key)?'▴':'▾'}}</button></div></div>
 @if(expanded.has(p.key)){<div class="score-expanded">@if(a.scores?.external?.[p.key];as s){@if(s.bracket){<div class="stat-line"><span>Bracket</span><b>{{s.bracket}}</b></div>}@if(s.tier){<div>{{s.tier}}</div>}@if(s.win_turn){<div class="stat-line"><span>Turno stimato</span><b>{{s.win_turn}}</b></div>}@if(s.interval?.[0]!=null&&s.interval?.[1]!=null){<div>Intervallo: {{s.interval[0]}}–{{s.interval[1]}}</div>}@if(s.version){<small>Versione: {{s.version}}</small>}@for(v of s.details|keyvalue;track v.key){@if(v.value!=null){<div class="score-metric"><strong>{{v.key}}</strong><pre>{{readable(v.value)}}</pre></div>}}<small class="text-secondary">Calcolato il {{s.at*1000|date:'dd/MM/yyyy HH:mm'}}</small>}
 @else{<p>Nessun punteggio calcolato per questa lista.</p>}
 @if(!a.scores?.ready?.[p.key]){<p class="text-warning">{{a.scores?.allowed?p.setup:'Calcolo riservato al proprietario del server.'}}</p>}
 <div><a [href]="a.scores?.external?.[p.key]?.link||p.url" target="_blank" rel="noopener noreferrer">Fonte / risultato ↗</a></div></div>}</article>}
 </div>
 <p class="small text-secondary mt-2">Punteggi separati, calcolati sulla lista Main + Commander attuale. Se cambia, vengono invalidati. I servizi esterni ricevono nomi e quantità; ScryCheck può pubblicare la lista.</p>
 }@else if(tab==='bracket'){
 <div class="metric-strip"><div><small>Bracket indicativo</small><strong>{{a.bracket}} · {{a.bracket_name}}</strong></div></div><p class="text-secondary small">{{a.method}} Regole: {{a.date}}.</p>
 @for(w of a.warnings;track w){<p class="text-warning">{{w}}</p>}<div class="stats-grid"><div class="panel"><h4>Indicatori</h4>@for(k of a.counts|keyvalue;track k.key){<div class="stat-line"><span>{{k.key}}</span><b>{{k.value}}</b></div>}</div><div class="panel"><h4>Motivi del bracket</h4>@for(r of a.reasons;track r){<p>{{r}}</p>}<p>Game Changer: {{a.gc.join(', ')||'Nessuno'}}</p><p>Mana veloce: {{a.fast.join(', ')||'Nessuno'}}</p><p>Turni extra: {{a.extra_turns.join(', ')||'Nessuno rilevato'}}</p><p>Mass land denial: {{a.mass_land_denial.join(', ')||'Nessuno rilevato'}}</p></div></div>
 }@else if(tab==='rule0'){
 <div class="toolbar rule0-toolbar"><div><h3>Etichetta Rule 0</h3><p class="text-secondary mb-0">Caratteristiche del mazzo per la conversazione prepartita.</p></div><a class="btn btn-primary ms-auto" [href]="rule0Url(true)" download>Scarica PNG</a></div>
 <div class="rule0-preview"><img [src]="rule0Url(false)" alt="Anteprima etichetta Rule 0 del mazzo" (error)="rule0Error=true">@if(rule0Error){<p class="text-warning">Anteprima non disponibile. Riapri la schermata.</p>}</div>
 }@else{
 <div class="toolbar"><button class="btn btn-primary" [disabled]="busy" (click)="analyze()">{{busy?'Analisi in corso…':'Cerca combo online'}}</button><button class="btn btn-secondary" (click)="ui.refreshCards(ui.deck()?.entries||[])">Aggiorna dati carte</button><span class="small text-secondary">Invia solo nomi e quantità a Commander Spellbook.</span></div>
 @if(a.error){<p class="text-warning">{{a.error}}</p>}@if(a.bracket_note){<p class="text-warning">{{a.bracket_note}}</p>}
 @if(a.combo_status==='ok'){@if(!a.combos.length){<p>Nessuna combo completa riconosciuta da Commander Spellbook.</p>}@else{
 <div class="toolbar"><input class="form-control grow" placeholder="Filtra combo per carta o risultato" [(ngModel)]="query" (ngModelChange)="limit=20"><span class="text-secondary">{{filtered(a.combos).length}} combo</span></div>
 @for(c of filtered(a.combos).slice(0,limit);track $index){<article class="panel combo-panel"><header class="combo-heading"><h3>{{comboName(c)}}</h3><span class="score-status">{{c.uses.length}} carte</span></header>
 <div class="combo-layout"><div class="combo-cards">@for(u of c.uses;track $index){<div class="combo-card"><button class="art-button" [disabled]="!entry(u)" (click)="show(u)" [attr.aria-label]="'Dettagli '+u.name"><studio-art [card]="entry(u)?.card||{name:u.name,unresolved:true}"></studio-art></button><strong>{{u.quantity>1?u.quantity+'× ':''}}{{u.name}}</strong>@if(u.zone_labels?.length){<small>{{u.zone_labels.join(' / ')}}</small>}@if(u.must_be_commander){<small>Deve essere il commander</small>}</div>}</div>
 <div class="combo-content"><section class="combo-section"><h4>Prerequisiti</h4>@if(c.mana){<div class="combo-mana"><span>Mana richiesto</span><studio-oracle [value]="c.mana"></studio-oracle></div>}<ul class="combo-list">@for(t of c.templates;track $index){<li><studio-oracle [value]="t"></studio-oracle></li>}@for(line of c.prerequisite_lines;track $index){<li><studio-oracle [value]="line"></studio-oracle></li>}@for(u of c.uses;track $index){@for(state of u.states||[];track $index){<li><b>{{u.name}}:</b> <studio-oracle [value]="state"></studio-oracle></li>}}</ul>@if(!c.mana&&!c.templates.length&&!c.prerequisite_lines.length&&!hasStates(c)){<p class="text-secondary">Nessun prerequisito aggiuntivo specificato.</p>}</section>
 <section class="combo-section"><h4>Passaggi</h4>@if(c.steps.length){<ol class="combo-steps">@for(step of c.steps;track $index){<li><studio-oracle [value]="step"></studio-oracle></li>}</ol>}@else{<p class="text-secondary">Passaggi non disponibili.</p>}</section>
 <section class="combo-section combo-results"><h4>Cosa si ottiene</h4>@if(c.results.length){<ul class="combo-list">@for(r of c.results;track $index){<li><studio-oracle [value]="r"></studio-oracle></li>}</ul>}@else{<p>Risultato non specificato.</p>}</section>
 @if(c.link){<a [href]="c.link" target="_blank" rel="noopener noreferrer">Apri su Commander Spellbook ↗</a>}</div></div></article>}
 @if(filtered(a.combos).length>limit){<button class="btn btn-secondary w-100 mt-2" (click)="limit=limit+20">Mostra altre combo</button>}
 }}@else{<p class="empty-state">Le combo non sono ancora state analizzate.</p>}
 }</div>}
`})
export class DeckAnalysis implements OnInit{
 @Input() initialTab='power';ui=inject(Studio);tab='power';busy=false;query='';limit=20;
 providers=[{key:'edhpower',name:'EDH Power Level',scale:10,url:'https://edhpowerlevel.com/',setup:'Esegui InstallaEDHPower.bat sul server.'},{key:'scrycheck',name:'ScryCheck',scale:10,url:'https://scrycheck.com/docs/api',setup:'Configura SCRYCHECK_API_KEY sul server.'},{key:'otterly',name:'Otterly MTG',scale:10.9,url:'https://otterly-mtg.com/developers',setup:'Configura OTTERLY_API_KEY sul server.'}];
 expanded=new Set<string>();active='';rule0Error=false;revision=0;
 ngOnInit(){this.tab=this.initialTab}
 pct(v:any){return v==null?'—':v+'%'}
 toggle(k:string){this.expanded.has(k)?this.expanded.delete(k):this.expanded.add(k)}
 readable(v:any){return typeof v==='string'?v:JSON.stringify(v,null,2)}
 rule0Url(download:boolean){return '/api/decks/'+this.ui.deck().id+'/rule0?download='+download+'&revision='+this.ui.deck().analysis.scores.fingerprint+'&v='+this.revision}
 async call(path:string,body:any){const d=this.ui.deck();this.busy=true;try{const a=await this.ui.api('/decks/'+d.id+'/'+path,'POST',body);const current=this.ui.deck();if(current?.id===d.id&&current.analysis?.scores?.fingerprint===d.analysis?.scores?.fingerprint){this.ui.deck.set({...current,analysis:a});return true}return false}finally{this.busy=false}}
 analyze(){this.ui.run(async()=>{if(await this.call('analysis',{}))this.revision++})}
 calculate(key:string){const p=this.providers.find(x=>x.key===key);if(!p||!confirm('Inviare la lista attuale a '+p.name+'?'+(key==='scrycheck'?' ScryCheck può pubblicare l’analisi.':'')))return;this.active=key;this.ui.run(async()=>{try{if(await this.call('power',{provider:key,action:'analyze',consent:true,fingerprint:this.ui.deck().analysis.scores.fingerprint})){this.revision++;this.ui.toast('Punteggio calcolato')}}finally{this.active=''}})}
 entry(u:any){return this.ui.deck()?.entries.find(e=>e.card.id===u.card_id)}
 show(u:any){const e=this.entry(u);if(e)this.ui.detail(e,this.ui.deck()?.entries||[])}
 comboName(c:any){return c.uses.map(u=>(u.quantity>1?u.quantity+'× ':'')+u.name).join(' + ')}
 hasStates(c:any){return c.uses.some(u=>u.states?.length)}
 filtered(combos:any[]){const q=this.query.toLowerCase().trim();return q?combos.filter(c=>(this.comboName(c)+' '+c.results.join(' ')+' '+c.templates.join(' ')).toLowerCase().includes(q)):combos}
}
