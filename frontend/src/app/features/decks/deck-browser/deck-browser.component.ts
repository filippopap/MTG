import { CommonModule } from '@angular/common';
import { Component, Input, OnDestroy, OnInit, TemplateRef, ViewChild, effect, inject, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { FORMATS } from '@core/config/studio.constants';
import { Studio } from '@core/services/studio.service';
import { ChartBars } from '@shared/components/chart-bars/chart-bars.component';
import { Compare } from '@shared/components/deck-compare/deck-compare.component';
import { Mana } from '@shared/components/mana/mana.component';
import { MoxfieldDialog } from '@shared/dialogs/moxfield/moxfield-dialog.component';
import { ContextDirective } from '@shared/directives/context.directive';
import { chartRows } from '@shared/utils/chart-utils';
import { params } from '@shared/utils/http-utils';
@Component({ selector: 'studio-deck-browser', standalone: true, imports: [CommonModule, FormsModule, ContextDirective, Compare, MoxfieldDialog, Mana, ChartBars], templateUrl: './deck-browser.component.html' })
export class DeckBrowser implements OnInit, OnDestroy {
    @Input()
    mode: "deck-search" | "my-decks" | "admin-decks" = "deck-search";
    kind = "";
    communityFolder = 0;
    advanced = false;
    ownerQuery = "";
    sortBy = "name";
    direction = "asc";
    sortOptions = [{ key: "name", label: "Nome mazzo" }, { key: "owner", label: "Proprietario" }, { key: "updated_at", label: "Ultima modifica" }, { key: "format", label: "Formato" }, { key: "commanders", label: "Comandante" }, { key: "cards", label: "Numero carte" }, { key: "price", label: "Prezzo" }];
    @ViewChild("moxfieldTpl")
    moxfieldTpl!: TemplateRef<any>;
    @ViewChild("communityFoldersTpl")
    communityFoldersTpl!: TemplateRef<any>;
    ui = inject(Studio);
    formats = FORMATS;
    q = '';
    format = '';
    dashView = 'Griglia';
    adminQ = '';
    adminRows: any[] = [];
    @ViewChild('historyTpl')
    historyTpl!: TemplateRef<any>;
    @ViewChild('adminTpl')
    adminTpl!: TemplateRef<any>;
    @ViewChild('compareTpl')
    compareTpl!: TemplateRef<any>;
    ngOnInit() { if (this.mode === 'my-decks')
        this.pollBatch(); this.ui.run(async () => { if (this.mode === 'admin-decks') {
        await this.reloadAdmin();
        return;
    } await this.ui.loadDecks(false, this.mode); this.dashView = await this.ui.getView(this.mode, 'Griglia'); if(this.mode==='my-decks')await this.restorePreferences(); }); }
    bulkState: any = null;
    bulkStarting = false;
    batchState: any = null;
    batchStarting = false;
    private batchTimer: any;
    private batchAlive = true;
    private batchSeq = 0;
    get provisionalCount() { return this.ui.deckList().filter(d => d.personal && d.assessment?.power_provisional && d.assessment?.power != null).length; }
    get batchRunning() { return ['queued', 'preparing', 'running'].includes(this.batchState?.state); }
    ngOnDestroy() { this.batchAlive = false; this.advancedSeq++; this.statsSeq++;clearTimeout(this.batchTimer); }
    async startBatch() { if (this.batchStarting || this.batchRunning)
        return; this.batchStarting = true; clearTimeout(this.batchTimer); const seq = ++this.batchSeq; try {
        const r = await this.ui.api('/spellbook/batch', 'POST', {}, true);
        if (this.batchAlive && seq === this.batchSeq) {
            this.batchState = r;
            this.pollBatch();
        }
    }
    catch (e: any) {
        this.ui.toast(e.message, true);
    }
    finally {
        this.batchStarting = false;
    } }
    async startBulk() { if (this.bulkStarting || this.bulkState?.running)
        return; this.bulkStarting = true; try {
        this.bulkState = await this.ui.api('/spellbook/catalog', 'POST', {}, true);
        clearTimeout(this.batchTimer);
        this.pollBatch();
    }
    catch (e: any) {
        this.ui.toast(e.message, true);
    }
    finally {
        this.bulkStarting = false;
    } }
    async pollBulk() { try {
        const r = await this.ui.api('/spellbook/catalog', 'GET', undefined, true);
        if (!this.batchAlive)
            return;
        const previous = this.bulkState;
        this.bulkState = r;
        if (previous && r.catalog?.revision !== previous.catalog?.revision)
            await this.ui.loadDecks(true);
    }
    catch { } }
    async pollBatch() { if (!this.batchAlive || !this.ui.auth())
        return; const seq = ++this.batchSeq; try {
        await this.pollBulk();
        const r = await this.ui.api('/spellbook/batch', 'GET', undefined, true);
        if (!this.batchAlive || seq !== this.batchSeq)
            return;
        const previous = this.batchState;
        this.batchState = r;
        if (r.state === 'done' && previous?.state !== 'done' || r.processed !== previous?.processed && r.processed > 0)
            await this.ui.loadDecks(true);
    }
    catch { }
    finally {
        if (this.batchAlive && seq === this.batchSeq)
            this.batchTimer = setTimeout(() => this.pollBatch(), this.batchRunning || this.bulkState?.running ? 2500 : 10000);
    } }
    async reloadAdmin() { this.adminRows = (await this.ui.api('/admin/decks')).decks; }
    get communityFolders() { return this.ui.folders().filter(f => f.community); }
    folderId = 0;
    statsOpen = false;
    statsFormat = '';
    statsFolder = 'all';
    excluded = new Set<number>();
    statsGroup = 'all';
    criteria = this.emptyCriteria();
    appliedCriteria = this.emptyCriteria();
    advancedIds: Set<number> | null = null;
    advancedLoading = false;
    private advancedSeq=0;
    private prefsReady=false;
    private prefQueue=Promise.resolve();
    private emptyCriteria(){return {name:'',commander:'',partner:'',theme:'',card:'',zone:'Mazzo',companion:'',bracket:null as number|null,bracketType:'estimated',bracketOp:'eq'};}
    readonly filterZones=[{key:'all',name:'Tutte le sezioni'},{key:'Mazzo',name:'Main'},{key:'Sideboard',name:'Sideboard'},{key:'Maybeboard',name:'Maybeboard'},{key:'Comandante',name:'Commander'},{key:'Companion',name:'Companion'}];
    get hasDeckCriteria(){const c=this.criteria;return !!(c.name||c.commander||c.partner||c.theme||c.card||c.companion||c.bracket!=null);}
    async restorePreferences(){
        const user=this.ui.user();
        try{
            const pref=await this.ui.api('/preferences/my-decks');
            if(!this.batchAlive||user!==this.ui.user())return;
            this.q=pref.q;this.format=pref.format;this.sortBy=pref.sortBy;this.direction=pref.direction;
            this.statsFormat=pref.statsFormat;this.statsFolder=pref.statsFolder;
            this.excluded=new Set(pref.excluded||[]);this.criteria={...this.emptyCriteria(),...pref.advanced};this.appliedCriteria={...this.criteria};
            if(this.hasDeckCriteria)await this.applyAdvanced(false);
        }finally{this.prefsReady=true;}
    }
    persist(){
        if(this.mode!=='my-decks'||!this.prefsReady||!this.ui.auth())return;
        const user=this.ui.user();
        const value={q:this.q,format:this.format,sortBy:this.sortBy,direction:this.direction,statsFormat:this.statsFormat,statsFolder:this.statsFolder,
            excluded:[...this.excluded],advanced:{...this.appliedCriteria}};
        this.prefQueue=this.prefQueue.catch(()=>{}).then(async()=>{if(user===this.ui.user()&&this.ui.auth())await this.ui.api('/preferences/my-decks','PUT',value,true);}).catch(e=>{this.ui.toast(e.message,true);});
    }
    async applyAdvanced(save=true){
        const seq=++this.advancedSeq;
        const candidate={...(save?this.criteria:this.appliedCriteria)};
        if(!(candidate.name||candidate.commander||candidate.partner||candidate.theme||candidate.card||candidate.companion||candidate.bracket!=null)){this.advancedIds=null;this.appliedCriteria={...candidate};this.advancedLoading=false;if(save)this.persist();return;}
        this.advancedLoading=true;
        try{
            const r=await this.ui.api('/decks/filter','POST',candidate);
            if(seq===this.advancedSeq&&this.batchAlive){this.advancedIds=new Set(r.ids);this.appliedCriteria=candidate;if(save)this.persist();}
        }catch(e:any){this.ui.toast(e.message,true);}
        finally{if(seq===this.advancedSeq)this.advancedLoading=false;}
    }
    get personalDecks(){return this.ui.deckList().filter(d=>d.personal);}
    get statsDecks(){return this.personalDecks.filter(d=>(!this.statsFormat||d.format===this.statsFormat)&&(this.statsFolder==='all'||this.statsFolder==='none'&&!d.folder_id||String(d.folder_id)===this.statsFolder));}
    get includedCount(){return this.statsDecks.filter(d=>!this.excluded.has(d.id)).length;}
    toggleStatsDeck(id:number,checked:boolean){const next=new Set(this.excluded);if(checked)next.delete(id);else next.add(id);this.excluded=next;this.persist();this.refreshStats();}
    get statsGroups(){return [{key:'all',label:'Tutti i mazzi'},{key:'public',label:'Pubblici'},{key:'private',label:'Privati'},{key:'illegal',label:'Non legali'},
        ...this.formats.map(f=>({key:'format:'+f,label:'Formato · '+f})),{key:'folder:none',label:'Senza cartella'},...this.personalFolders.map(f=>({key:'folder:'+f.id,label:'Cartella · '+f.name}))];}
    setStatsGroup(checked:boolean){
        const group=this.statsGroup;
        const rows=this.personalDecks.filter(d=>group==='all'||group==='public'&&d.public||group==='private'&&!d.public||group==='illegal'&&d.legality?.status==='illegal'||group==='format:'+d.format||group==='folder:'+String(d.folder_id??'none'));
        const next=new Set(this.excluded);for(const d of rows){if(checked)next.delete(d.id);else next.add(d.id);}
        this.excluded=next;this.persist();this.refreshStats();
    }
    statsFiltered: any = null;
    statsLoading = false;
    statsSeq = 0;
    chartRows = chartRows;
    colorSymbols = ['W', 'U', 'B', 'R', 'G', 'C', '?'];
    bracketLevels = ['1', '2', '3', '4', '5', '—'];
    bracketTypes = [{ key: 'estimated', label: 'stimato', note: 'Analisi locale' }, { key: 'suggested', label: 'suggerito', note: 'Analisi locale + dati Commander Spellbook in cache' }, { key: 'declared', label: 'dichiarato', note: 'Scelta del proprietario' }];
    @ViewChild('legalityTpl')
    legalityTpl!: TemplateRef<any>;
    get mySortOptions() { return [...this.sortOptions.filter(v => v.key !== 'owner'), { key: 'bracket_estimated', label: 'Bracket stimato' }, { key: 'bracket_suggested', label: 'Bracket suggerito' }, { key: 'bracket_declared', label: 'Bracket dichiarato' }, { key: 'power', label: 'Power level' }, { key: 'synergy', label: 'Sinergia' }, { key: 'saltness', label: 'Saltness' }]; }
    get personalFolders() { return this.ui.folders().filter(f => !f.community); }
    get activeFolder() { return this.personalFolders.find(f => f.id === this.folderId); }
    folderCount(id: number) { return this.ui.deckList().filter(d => d.personal && d.folder_id === id).length; }
    get compact() { return this.mode === 'my-decks' && (this.statsOpen || this.dashView === 'Elenco compatto'); }
    constructor() { effect(() => { this.ui.deckStats(); untracked(() => { if (this.statsOpen && (this.statsFormat || this.statsFolder !== 'all'||this.excluded.size))
        this.refreshStats(); }); }); }
    get statsSummary() { return this.statsFormat || this.statsFolder !== 'all'||this.excluded.size ? this.statsFiltered : this.ui.deckStats(); }
    identityChart(values: any) { return Object.entries(values || {}).map(([label, value]) => ({ label, value: Number(value) })).sort((a, b) => b.value - a.value || a.label.localeCompare(b.label)); }
    powerChart(values: any) { return Array.from({ length: 11 }, (_, i) => ({ label: i === 10 ? '10' : i + '–' + (i + 1), value: Number(values?.[i] || 0) })); }
    showStats(value: boolean) { this.statsOpen = value; this.statsFiltered = null; this.statsLoading = false; this.statsSeq++; if(value)this.refreshStats(); }
    refreshStats() { const seq = ++this.statsSeq; this.statsFiltered = null; if (!this.statsFormat && this.statsFolder === 'all'&&!this.excluded.size) {
        this.statsLoading = false;
        return;
    } this.statsLoading = true; this.ui.run(async () => { try {
        const r = await this.ui.api('/decks' + params({ personal_stats: true, stats_format: this.statsFormat, stats_folder: this.statsFolder,stats_excluded:[...this.excluded].join(',') }));
        if (seq === this.statsSeq)
            this.statsFiltered = r.statistics;
    }
    finally {
        if (seq === this.statsSeq)
            this.statsLoading = false;
    } }); }
    get displayed() { const rows = this.filtered; if (this.mode !== 'my-decks')
        return rows; if (this.statsOpen)
        return this.statsDecks.filter(d=>!this.excluded.has(d.id)); return this.activeFolder ? rows.filter(d => d.folder_id === this.activeFolder.id) : rows.filter(d => !this.personalFolders.some(f => f.id === d.folder_id)); }
    showLegality(d: any) { this.ui.open(d.legality.status === 'illegal' ? 'Mazzo non legale' : 'Legalità da verificare', this.legalityTpl, d); }
    providerName(k: any) { return ({ edhpower: 'EDH Power', scrycheck: 'ScryCheck', otterly: 'Otterly' } as any)[k] || k; }
    newFolder() { this.ui.form('Nuova cartella', [{ key: 'name', label: 'Nome' }], { name: '' }, async (v) => { await this.ui.api('/folders', 'POST', v); await this.ui.loadDecks(); this.ui.close(); }); }
    folderMenu(event: any, f: any) { this.ui.context(event, f.name, [{ label: 'Rinomina cartella', run: () => this.ui.form('Rinomina cartella', [{ key: 'name', label: 'Nome' }], { name: f.name }, async (v) => { await this.ui.api('/folders/' + f.id, 'PUT', v); await this.ui.loadDecks(); this.ui.close(); }) }, { label: 'Elimina cartella (mantieni i mazzi)', danger: true, run: () => this.ui.form('Eliminare ' + f.name + '? I mazzi resteranno disponibili.', [], {}, async () => { await this.ui.api('/folders/' + f.id, 'DELETE'); if (this.communityFolder === f.id)
                this.communityFolder = 0; if (this.folderId === f.id)
                this.folderId = 0; if (this.statsFolder === String(f.id))
                this.statsFolder = 'all'; this.persist(); await this.ui.loadDecks(); this.ui.close(); }, 'Elimina cartella') }]); }
    moveFolder(d: any) { const fs = this.ui.folders().filter(f => f.editable && f.community === d.community); const labels = ['Senza cartella', ...fs.map(f => f.name + ' · #' + f.id)]; this.ui.form('Sposta ' + d.name, [{ key: 'folder', label: 'Cartella', type: 'select', values: labels }], { folder: labels[fs.findIndex(f => f.id === d.folder_id) + 1] }, async (v) => { const f = fs[labels.indexOf(v.folder) - 1]; await this.ui.api('/decks/' + d.id + '/folder', 'PUT', { folder_id: f?.id ?? null }); await this.ui.loadDecks(); this.ui.close(); }); }
    get advancedActive() { return !!(this.ownerQuery || this.format || this.kind || this.communityFolder || this.sortBy !== 'name' || this.direction !== 'asc'||this.advancedIds!==null); }
    resetAdvanced() { this.q=''; this.ownerQuery = ''; this.format = ''; this.kind = ''; this.communityFolder = 0; this.sortBy = 'name'; this.direction = 'asc';this.criteria=this.emptyCriteria();this.appliedCriteria=this.emptyCriteria();this.advancedIds=null;this.advancedLoading=false;this.advancedSeq++;this.persist(); }
    get filtered() {
        const rows = this.ui.deckList().filter(d => (this.mode === 'my-decks' ? d.personal : d.public || d.community) && (!this.kind || (this.kind === 'public' ? d.public : d.community)) && (this.mode !== 'deck-search' || !this.communityFolder || d.community && d.folder_id === this.communityFolder) && (!this.format || d.format === this.format) && (d.name + ' ' + d.commanders.join(' ')).toLowerCase().includes(this.q.trim().toLowerCase()) && (this.mode !== 'deck-search' || String(d.owner || '').toLowerCase().includes(this.ownerQuery.trim().toLowerCase())) && (!this.advancedIds || this.advancedIds.has(d.id)));
        const value = (d: any): any => this.sortBy.startsWith('bracket_') ? d.assessment?.brackets?.[this.sortBy.slice(8)] : ['power', 'synergy', 'saltness'].includes(this.sortBy) ? d.assessment?.[this.sortBy] : this.sortBy === 'commanders' ? (d.commanders.join(' / ') || null) : this.sortBy === 'price' ? d.value?.amount : this.sortBy === 'updated_at' ? (d.updated_at ? Date.parse(d.updated_at) : null) : d[this.sortBy];
        const collator = new Intl.Collator('it', { sensitivity: 'base', numeric: true }), factor = this.direction === 'desc' ? -1 : 1;
        return rows.sort((a, b) => { const x = value(a), y = value(b), missing = (v: any) => v == null || v === '' || (typeof v === 'number' && !Number.isFinite(v)); if (missing(x) !== missing(y))
            return missing(x) ? 1 : -1; const cmp = missing(x) ? 0 : typeof x === 'number' && typeof y === 'number' ? x - y : collator.compare(String(x), String(y)); return factor * cmp || collator.compare(a.name, b.name) || a.id - b.id; });
    }
    open(d: any) { this.ui.run(() => this.ui.openDeck(d.id)); }
    test(d: any) { this.ui.run(async () => { this.ui.deck.set(await this.ui.api('/decks/' + d.id)); this.ui.requestPractice({ deck: d.id }); }); }
    compare(d: any) { this.ui.run(async () => this.ui.open('Compara', this.compareTpl, await this.ui.api('/decks/' + d.id))); }
    history(d: any) { this.ui.run(async () => this.ui.open('Storico · ' + d.name, this.historyTpl, { id: d.id, ...await this.ui.api('/decks/' + d.id + '/history'), loading: false })); }
    moreHistory(data: any) { if (data.loading || data.next_before == null)
        return; data.loading = true; this.ui.run(async () => { try {
        const r = await this.ui.api('/decks/' + data.id + '/history' + params({ before: data.next_before }));
        data.history = [...data.history, ...r.history];
        data.next_before = r.next_before;
    }
    finally {
        data.loading = false;
    } }); }
    get adminFiltered() { return this.adminRows.filter(d => (d.name + ' ' + d.owner + ' ' + d.format).toLowerCase().includes(this.adminQ.toLowerCase())); }
    moderation() { this.ui.run(async () => { this.adminRows = (await this.ui.api('/admin/decks')).decks; this.adminQ = ''; this.ui.open('Tutti i mazzi · Amministratore', this.adminTpl); }); }
    adminDelete(d: any) { this.ui.form('Eliminare definitivamente ' + d.name + ' di ' + d.owner + '?', [], {}, async () => { await this.ui.api('/decks/' + d.id, 'DELETE'); if (this.ui.deck()?.id === d.id)
        this.ui.deck.set(null); this.adminRows = (await this.ui.api('/admin/decks')).decks; await this.ui.loadDecks(); this.ui.close(); }, 'Elimina definitivamente'); }
    menu(event: any, d: any) { this.ui.context(event, d.name, [{ label: 'Apri mazzo', run: () => this.open(d) }, { label: 'Test mazzo', run: () => this.test(d) }, { label: 'Compara', run: () => this.compare(d) }, { label: 'Rinomina / formato', disabled: !d.editable, run: () => this.ui.deckForm(d) }, { label: 'Aggiorna dati carte del mazzo', run: () => this.ui.run(async () => { const r = await this.ui.api('/decks/' + d.id + '/prices', 'POST'); this.ui.mergeCatalog(r.cards || []); await this.ui.loadDecks(); this.ui.toast(r.error || 'Dati carte aggiornati', !!r.error); }) }, ...(d.can_publish ? [{ label: d.public ? 'Rendi privato' : 'Rendi pubblico', run: () => this.ui.visibility(d) }] : []), ...((d.public || d.community || d.personal) ? [{ label: 'Storico modifiche', run: () => this.history(d) }] : []), { label: 'Sposta in cartella', disabled: !d.can_manage_folder, run: () => this.moveFolder(d) }, { label: 'Duplica', disabled: !d.can_duplicate, run: () => this.ui.duplicate(d) }, ...(d.can_delete ? [{ label: 'Elimina', run: () => this.ui.deleteDeck(d), danger: true }] : [])]); }
}
