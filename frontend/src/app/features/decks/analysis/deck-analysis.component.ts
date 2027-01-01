import { CommonModule } from '@angular/common';
import { Component, EventEmitter, Input, Output, OnDestroy, OnInit, effect, inject, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Studio } from '@core/services/studio.service';
import { CardArt } from '@shared/components/card-art/card-art.component';
import { OracleText } from '@shared/components/oracle-text/oracle-text.component';
@Component({ selector: 'studio-analysis', standalone: true, imports: [CommonModule, FormsModule, CardArt, OracleText], templateUrl: './deck-analysis.component.html' })
export class DeckAnalysis implements OnInit, OnDestroy {
    @Input()
    initialTab = 'power';
    @Output() openCombos = new EventEmitter<void>();
    ui = inject(Studio);
    tab = 'power';
    busy = false;
    query = '';
    limit = 20;
    comboSize = 0;
    missingSize = 0;
    onlyCollection = false;
    providers = [{ key: 'edhpower', name: 'EDH Power Level', scale: 10, url: 'https://edhpowerlevel.com/', setup: 'Esegui InstallaEDHPower.bat sul server.' }, { key: 'scrycheck', name: 'ScryCheck', scale: 10, url: 'https://scrycheck.com/docs/api', setup: 'Configura SCRYCHECK_API_KEY sul server.' }, { key: 'otterly', name: 'Otterly MTG', scale: 10.9, url: 'https://otterly-mtg.com/developers', setup: 'Configura OTTERLY_API_KEY sul server.' }];
    expanded = new Set<string>();
    active = '';
    rule0Error = false;
    revision = 0;
    artCards = signal<Record<string, any>>({});
    artOwned = signal<Record<string, boolean | null>>({});
    private artScope = '';
    completion = signal<Record<string, boolean | null>>({});
    collectionLoading = signal(false);
    collectionError = signal('');
    private completionScope = '';
    private completionSeq = 0;
    artLoading = signal(false);
    artError = signal('');
    private requested = new Set<string>();
    private destroyed = false;
    private artDeck: any = null;
    private artInFlight = 0;
    constructor() { effect(() => { const d = this.ui.deck(); this.ui.collectionRevision(); this.ui.auth(); this.ui.user(); untracked(() => { if (this.tab === 'near' && d) {
        this.refreshCompletion();
        this.loadNearArt();
    } }); }); }
    ngOnInit() { this.selectTab(this.initialTab); }
    ngOnDestroy() { this.destroyed = true; }
    selectTab(tab: string) { this.tab = tab; this.query = ''; this.comboSize = 0; this.missingSize = 0; this.onlyCollection = false; this.limit = 20; if (tab === 'near') {
        this.refreshCompletion();
        this.loadNearArt();
    } }
    filterChanged() { this.limit = 20; if (this.tab === 'near') {
        this.refreshCompletion();
        this.loadNearArt();
    } }
    moreNear() { this.limit += 20; this.loadNearArt(); }
    private cardKey(name: string) { return String(name || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/’/g, "'").toLowerCase().trim(); }
    missingQuantity(c: any, u: any): number { return (c.missing || []).filter((m: any) => this.cardKey(m.name) === this.cardKey(u.name)).reduce((n: number, m: any) => n + Number(m.quantity || 1), 0); }
    retryArt() { this.requested.clear(); this.artError.set(''); this.loadNearArt(); }
    async refreshCompletion(force = false) {
        const d = this.ui.deck();
        if (!d || this.destroyed || this.tab !== 'near')
            return;
        const scope = JSON.stringify([d.id, d.analysis?.scores?.fingerprint, this.ui.auth(), this.ui.user(), this.ui.collectionRevision()]);
        if (!force && scope === this.completionScope)
            return;
        this.completionScope = scope;
        const seq = ++this.completionSeq;
        this.completion.set({});
        this.collectionError.set('');
        if (!this.ui.auth()) {
            this.onlyCollection = false;
            this.collectionLoading.set(false);
            return;
        }
        this.collectionLoading.set(true);
        try {
            const r = await this.ui.api('/decks/' + d.id + '/combo-collection', 'GET', undefined, true);
            if (!this.destroyed && seq === this.completionSeq && this.ui.deck()?.analysis?.scores?.fingerprint === r.fingerprint) {
                this.completion.set(r.completable || {});
                this.loadNearArt();
            }
        }
        catch {
            if (!this.destroyed && seq === this.completionSeq)
                this.collectionError.set('Verifica collezione non riuscita.');
        }
        finally {
            if (!this.destroyed && seq === this.completionSeq)
                this.collectionLoading.set(false);
        }
    }
    missingSizes(combos: any[]): number[] { return [...new Set<number>(combos.map(c => Number(c.missing_count)).filter(n => Number.isInteger(n) && n > 0))].sort((a, b) => a - b); }
    completable(c: any): boolean { return this.ui.auth() && (this.completion()[String(c.id)] ?? c.collection_completable) === true; }
    private async loadNearArt() {
        if (this.destroyed || this.tab !== 'near')
            return;
        const d = this.ui.deck();
        if (!d)
            return;
        const scope = JSON.stringify([d.id, this.ui.auth(), this.ui.user(), this.ui.collectionRevision()]);
        if (this.artDeck !== d.id) {
            this.artDeck = d.id;
            this.artCards.set({});
        }
        if (this.artScope !== scope) {
            this.artScope = scope;
            this.artInFlight = 0;
            this.artLoading.set(false);
            this.requested.clear();
            this.artOwned.set({});
            this.artError.set('');
        }
        const names = [...new Set<string>(this.filtered(d.analysis?.combo_evaluation?.near || []).slice(0, this.limit).flatMap(c => c.uses.filter(u => !this.participant(u) || this.missingQuantity(c, u) > 0).map(u => u.name)))].filter(n => !this.requested.has(this.cardKey(n)));
        if (!names.length)
            return;
        for (const n of names)
            this.requested.add(this.cardKey(n));
        this.artInFlight++;
        this.artLoading.set(true);
        try {
            for (let i = 0; i < names.length; i += 60) {
                const r = await this.ui.api('/decks/' + d.id + '/combo-cards', 'POST', { names: names.slice(i, i + 60) }, true);
                if (this.destroyed || this.artScope !== scope)
                    return;
                const cards = Object.entries(r.cards || {});
                this.artCards.update(old => ({ ...old, ...Object.fromEntries(cards.map(([n, c]) => [this.cardKey(n), c])) }));
                this.artOwned.update(old => ({ ...old, ...Object.fromEntries(Object.entries(r.ownership || {}).map(([n, v]) => [this.cardKey(n), v as boolean | null])) }));
                if (r.error || r.unresolved?.length)
                    this.artError.set(r.error || 'Alcune carte non sono state trovate.');
            }
        }
        catch {
            if (!this.destroyed && this.artScope === scope)
                this.artError.set('Immagini non disponibili. Riprova.');
        }
        finally {
            if (!this.destroyed && this.artScope === scope)
                this.artLoading.set(--this.artInFlight > 0);
        }
    }
    participant(u: any) { return this.entry(u)?.card || this.artCards()[this.cardKey(u.name)]; }
    owned(u: any): boolean | null { if (!this.ui.auth())
        return null; const cached = this.artOwned()[this.cardKey(u.name)]; if (cached != null)
        return cached; const e = this.entry(u); return e?.owned == null ? null : !!e.owned; }
    comboSizes(combos: any[]): number[] { return [...new Set<number>(combos.map(c => Number(c.pieces)).filter(n => Number.isInteger(n) && n >= 2))].sort((a, b) => a - b); }
    pct(v: any) { return v == null ? '—' : v + '%'; }
    toggle(k: string) { this.expanded.has(k) ? this.expanded.delete(k) : this.expanded.add(k); }
    readable(v: any) { return typeof v === 'string' ? v : JSON.stringify(v, null, 2); }
    rule0Url(download: boolean) { return '/api/decks/' + this.ui.deck().id + '/rule0?download=' + download + '&revision=' + this.ui.deck().analysis.scores.fingerprint + '&v=' + this.revision + '&suggested=' + String(this.ui.deck().analysis.brackets?.suggested_at || '') + '&declared=' + encodeURIComponent(this.ui.deck().analysis.brackets?.declared_at || ''); }
    async call(path: string, body: any) { const d = this.ui.deck(); this.busy = true; try {
        const a = await this.ui.api('/decks/' + d.id + '/' + path, 'POST', body);
        const current = this.ui.deck();
        if (current?.id === d.id && current.analysis?.scores?.fingerprint === d.analysis?.scores?.fingerprint) {
            this.ui.deck.set({ ...current, analysis: a });
            return true;
        }
        return false;
    }
    finally {
        this.busy = false;
    } }
    analyze() { this.ui.run(async () => { if (await this.call('analysis', {}))
        this.revision++; }); }
    calculate(key: string) { const p = this.providers.find(x => x.key === key); if (!p || !confirm('Inviare la lista attuale a ' + p.name + '?' + (key === 'scrycheck' ? ' ScryCheck può pubblicare l’analisi.' : '')))
        return; this.active = key; this.ui.run(async () => { try {
        if (await this.call('power', { provider: key, action: 'analyze', consent: true, fingerprint: this.ui.deck().analysis.scores.fingerprint })) {
            this.revision++;
            this.ui.toast('Punteggio calcolato');
        }
    }
    finally {
        this.active = '';
    } }); }
    missingNames(c: any) { return c.missing.map((m: any) => (m.quantity > 1 ? m.quantity + '× ' : '') + m.name).join(' + '); }
    addCombo(c: any, zone: string) { if (zone === 'Mazzo' && !confirm('Aggiungere ' + this.missingNames(c) + ' al Main? Potrebbero essere necessari dei tagli per tornare a 100 carte.'))
        return; const d = this.ui.deck(); this.busy = true; this.ui.run(async () => { try {
        const result = await this.ui.api('/decks/' + d.id + '/combo-add', 'POST', { combo_id: c.id, zone });
        if (this.ui.deck()?.id === d.id)
            this.ui.deck.set(result);
        this.ui.toast('Carte aggiunte · ' + zone);
    }
    finally {
        this.busy = false;
    } }); }
    entry(u: any) { return this.ui.deck()?.entries.find(e => e.card.id === u.card_id || [e.card.name, ...String(e.card.name || '').split(' // '), ...(e.card.aliases || [])].some(n => this.cardKey(n) === this.cardKey(u.name))); }
    show(u: any) { const card = this.participant(u); if (card)
        this.ui.detail({ card }, this.ui.deck()?.entries || []); }
    comboName(c: any) { return c.uses.map(u => (u.quantity > 1 ? u.quantity + '× ' : '') + u.name).join(' + '); }
    hasStates(c: any) { return c.uses.some(u => u.states?.length); }
    filtered(combos: any[]) { const q = this.query.toLowerCase().trim(); return combos.filter(c => (this.tab !== 'near' || ((!this.comboSize || Number(c.pieces) === this.comboSize) && (!this.missingSize || Number(c.missing_count) === this.missingSize) && (!this.onlyCollection || this.completable(c)))) && (!q || (this.comboName(c) + ' ' + c.results.join(' ') + ' ' + (c.templates || []).join(' ')).toLowerCase().includes(q))); }
}
