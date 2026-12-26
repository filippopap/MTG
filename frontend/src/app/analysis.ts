import {Component,Input,inject,OnInit} from '@angular/core';
import {CommonModule} from '@angular/common';
import {FormsModule} from '@angular/forms';
import {Studio} from './state';
import {CardArt,OracleText} from './cards';

@Component({selector:'studio-analysis',standalone:true,imports:[CommonModule,FormsModule,CardArt,OracleText],template:`
 @if(ui.deck()?.analysis;as a){
 <div class="analysis-panel"><nav class="zone-tabs analysis-tabs" aria-label="Analisi mazzo"><button [class.active]="tab==='power'" (click)="tab='power'">Power level</button><button [class.active]="tab==='bracket'" (click)="tab='bracket'">Bracket {{a.bracket}}</button><button [class.active]="tab==='combos'" (click)="tab='combos'">Combo @if(a.combo_status==='ok'){<span>{{a.combos.length}}</span>}</button></nav>
 @if(tab==='power'){
 <div class="power-score-grid">
 <article class="panel power-score"><small class="score-source">MTG Deck Studio · stima locale</small><h3>Power level generale</h3><div class="score-value">{{a.power==null?'—':(a.power|number:'1.1-1')}}<small>/10</small></div><p class="text-secondary">Ramp, pescata, interazioni, tutor, curva, Game Changer e combo.</p>@if(a.combo_status!=='ok'){<span class="score-status">Combo non ancora verificate</span>}</article>
 <article class="panel power-score"><small class="score-source">MTG Deck Studio · modello probabilistico</small><h3>Consistenza iniziale</h3><div class="score-value">{{a.scores?.consistency?.value==null?'—':(a.scores.consistency.value|number:'1.1-1')}}<small>/10</small></div><div class="score-line"><span>2–4 terre in 7 carte</span><b>{{pct(a.scores?.consistency?.opening_lands)}}</b></div><div class="score-line"><span>Ramp ≤2 MV in 9 carte</span><b>{{pct(a.scores?.consistency?.early_ramp)}}</b></div><div class="score-line"><span>Non terra ≤2 MV in 9 carte</span><b>{{pct(a.scores?.consistency?.early_play)}}</b></div></article>
 @for(p of providers;track p.key){<article class="panel power-score"><small class="score-source">{{p.name}} · fonte esterna</small><h3>{{p.name}}</h3>
 @if(a.scores?.external?.[p.key];as s){<div class="score-value">{{s.value|number:'1.1-2'}}<small>/10</small></div><span class="score-status">{{s.mode}}</span>@if(s.bracket){<div>Bracket: {{s.bracket}}</div>}@if(s.salt!=null){<div>Salt score: {{s.salt}}</div>}@if(s.win_turn){<div>Turno di vittoria stimato: {{s.win_turn}}</div>}@if(s.interval?.[0]!=null&&s.interval?.[1]!=null){<div>Intervallo: {{s.interval[0]}}–{{s.interval[1]}}</div>}@if(s.incomplete){<div class="text-warning">Lista riconosciuta parzialmente</div>}@if(s.version){<small class="text-secondary">Versione: {{s.version}}</small>}<small class="text-secondary">Salvato il {{s.at*1000|date:'dd/MM/yyyy HH:mm'}}</small>@if(s.link){<a [href]="s.link" target="_blank" rel="noopener noreferrer">Apri risultato ↗</a>}}
 @else{<div class="score-value empty">—</div><small class="text-secondary">Nessun punteggio per questa lista.</small>}
 <div class="score-actions">@if(p.key==='salt'){<a class="btn btn-secondary btn-sm" [href]="p.url" target="_blank" rel="noopener noreferrer">Apri Commander Salt ↗</a><button class="btn btn-secondary btn-sm" [disabled]="!ui.deck().editable||busy" (click)="startImport()">Importa risultato</button>}
 @else if(p.key==='edhpower'){<a class="btn btn-secondary btn-sm" [href]="a.scores?.edhpower_url||p.url" target="_blank" rel="noopener noreferrer" title="Invia la lista tramite il link al sito">Analizza la lista ↗</a>}
 @else{<a class="btn btn-secondary btn-sm" [href]="p.url" target="_blank" rel="noopener noreferrer">Apri ScryCheck ↗</a><button class="btn btn-primary btn-sm" [disabled]="!ui.deck().editable||!a.scores?.scrycheck_ready||busy" (click)="scrycheck()">Analizza via API</button>}
 <button class="btn btn-secondary btn-sm" [disabled]="!ui.deck().editable||busy" (click)="startManual(p.key)">Inserisci punteggio</button></div>
 @if(p.key==='scrycheck'&&!a.scores?.scrycheck_ready){<small class="text-secondary">API disponibile dopo configurazione della chiave sul server (proprietario).</small>}
 @if(p.key==='edhpower'){<small class="text-secondary">Il link apre la lista sul sito esterno.</small>}@if(p.key==='salt'){<small class="text-secondary">Importa l'URL di un risultato esistente; lettura non ufficiale, senza ricalcolo.</small>}</article>}
 </div>
 <div class="toolbar"><button class="btn btn-secondary" (click)="copyList()">Copia lista per scorer esterni</button><span class="small text-secondary">I valori esterni non vengono combinati né modificati. Si azzerano al cambio lista.</span></div>
 @if(formMode){<form class="panel score-form" (ngSubmit)="saveScore()"><h4>{{formMode==='import'?'Importa risultato Commander Salt':'Inserisci punteggio · '+providerName(formProvider)}}</h4>@if(formMode==='manual'){<label>Power level (1–10)<input class="form-control" name="score" type="number" step="0.1" min="1" max="10" required [(ngModel)]="score"></label>@if(formProvider==='salt'){<label>Salt score (facoltativo)<input class="form-control" name="salt" type="number" step="0.1" min="0" [(ngModel)]="salt"></label>}<label>Bracket (facoltativo)<input class="form-control" name="bracket" [(ngModel)]="bracket"></label>}<label>{{formMode==='import'?'URL del risultato o ID':'Link del risultato (facoltativo)'}}<input class="form-control" name="link" [required]="formMode==='import'" [(ngModel)]="link" placeholder="https://…"></label><div class="toolbar"><button type="submit" class="btn btn-primary" [disabled]="busy">{{busy?'Caricamento…':'Salva'}}</button><button type="button" class="btn btn-secondary" (click)="formMode=''">Annulla</button></div></form>}
 <div class="stats-grid mt-3"><div class="panel"><h4>Dettaglio power locale</h4>@for(k of a.components|keyvalue;track k.key){<div class="stat-line small"><span>{{k.key}}</span><span>+{{k.value}}</span></div>}</div><div class="panel"><h4>Come viene calcolata la consistenza</h4><p>{{a.scores?.consistency?.method}}</p>@for(w of a.warnings;track w){<p class="text-warning">{{w}}</p>}</div></div>
 }@else if(tab==='bracket'){
 <div class="metric-strip"><div><small>Bracket indicativo</small><strong>{{a.bracket}} · {{a.bracket_name}}</strong></div></div><p class="text-secondary small">{{a.method}} Regole: {{a.date}}.</p>
 @for(w of a.warnings;track w){<p class="text-warning">{{w}}</p>}<div class="stats-grid"><div class="panel"><h4>Indicatori</h4>@for(k of a.counts|keyvalue;track k.key){<div class="stat-line"><span>{{k.key}}</span><b>{{k.value}}</b></div>}</div><div class="panel"><h4>Motivi del bracket</h4>@for(r of a.reasons;track r){<p>{{r}}</p>}<p>Game Changer: {{a.gc.join(', ')||'Nessuno'}}</p><p>Mana veloce: {{a.fast.join(', ')||'Nessuno'}}</p><p>Turni extra: {{a.extra_turns.join(', ')||'Nessuno rilevato'}}</p><p>Mass land denial: {{a.mass_land_denial.join(', ')||'Nessuno rilevato'}}</p></div></div>
 }@else{
 <div class="toolbar"><button class="btn btn-primary" [disabled]="busy" (click)="analyze()">{{busy?'Analisi in corso…':'Cerca combo online'}}</button><span class="small text-secondary">Invia solo nomi e quantità a Commander Spellbook.</span></div>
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
 providers=[{key:'salt',name:'Commander Salt',url:'https://www.commandersalt.com/'},{key:'edhpower',name:'EDH Power Level',url:'https://edhpowerlevel.com/'},{key:'scrycheck',name:'ScryCheck',url:'https://scrycheck.com/'}];
 formMode='';formProvider='';score:number|null=null;salt:number|null=null;bracket='';link='';
 ngOnInit(){this.tab=this.initialTab}
 pct(v:any){return v==null?'—':v+'%'}
 providerName(k:string){return this.providers.find(p=>p.key===k)?.name||k}
 startImport(){this.formMode='import';this.formProvider='salt';this.link=''}
 startManual(k:string){this.formMode='manual';this.formProvider=k;const s=this.ui.deck().analysis.scores.external[k];this.score=s?.value??null;this.salt=s?.salt??null;this.bracket=String(s?.bracket??'');this.link=s?.link??''}
 async call(path:string,body:any){const d=this.ui.deck();this.busy=true;try{const a=await this.ui.api('/decks/'+d.id+'/'+path,'POST',body);const current=this.ui.deck();if(current?.id===d.id&&current.analysis?.scores?.fingerprint===d.analysis?.scores?.fingerprint){this.ui.deck.set({...current,analysis:a});return true}return false}finally{this.busy=false}}
 analyze(){this.ui.run(()=>this.call('analysis',{}))}
 scrycheck(){if(!confirm("ScryCheck riceverà la lista e potrebbe pubblicare l'analisi. Continuare?"))return;this.ui.run(()=>this.call('power',{provider:'scrycheck',action:'analyze',fingerprint:this.ui.deck().analysis.scores.fingerprint}))}
 saveScore(){this.ui.run(async()=>{if(await this.call('power',{provider:this.formProvider,action:this.formMode,fingerprint:this.ui.deck().analysis.scores.fingerprint,value:this.score,salt:this.formProvider==='salt'?this.salt:null,bracket:this.bracket,link:this.link})){this.formMode='';this.ui.toast('Punteggio salvato')}})}
 copyList(){this.ui.run(async()=>{const text=this.ui.deck().analysis.scores.list_text;try{await navigator.clipboard.writeText(text);this.ui.toast('Lista copiata')}catch{this.ui.form('Lista per scorer esterni',[{key:'text',label:'Copia la lista',type:'textarea'}],{text},()=>this.ui.close(),'Chiudi')}})}
 entry(u:any){return this.ui.deck()?.entries.find(e=>e.card.id===u.card_id)}
 show(u:any){const e=this.entry(u);if(e)this.ui.detail(e)}
 comboName(c:any){return c.uses.map(u=>(u.quantity>1?u.quantity+'× ':'')+u.name).join(' + ')}
 hasStates(c:any){return c.uses.some(u=>u.states?.length)}
 filtered(combos:any[]){const q=this.query.toLowerCase().trim();return q?combos.filter(c=>(this.comboName(c)+' '+c.results.join(' ')+' '+c.templates.join(' ')).toLowerCase().includes(q)):combos}
}
