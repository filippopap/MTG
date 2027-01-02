import { Injectable, TemplateRef, signal, effect, inject } from '@angular/core';
import { NavigationEnd, Router } from '@angular/router';
import { RouterHistory } from '@core/routing/router-history.service';
import { isStudioPage, pageUrl, PAGE_PATHS, validReturnUrl } from '@core/routing/route-paths';
import { VERSION } from '@core/config/version';
import { Dialog, MenuItem, Field } from '@core/models/ui.models';
import { detailRows, detailKey, canCommand } from '@shared/utils/card-utils';
import { params } from '@shared/utils/http-utils';
import { FORMATS } from '@core/config/studio.constants';
import { ApiError, ApiService } from '@core/services/api.service';
import { ActivityService } from '@core/services/activity.service';
import { VisiblePriceService } from '@core/services/visible-price.service';
@Injectable({ providedIn: 'root' })
export class Studio {
    private readonly router = inject(Router);
    private readonly navigationHistory = inject(RouterHistory);
    private readonly transport = inject(ApiService);
    private readonly visiblePrices = inject(VisiblePriceService);
    readonly activity = inject(ActivityService);
    version = signal(VERSION);
    profile = signal("standard");
    guests = signal(true);
    registration = signal(true);
    auth = signal(false);
    user = signal("");
    owner = signal(false);
    administrator = signal(false);
    expanded = signal(false);
    practiceCommanders = signal<string[]>([]);
    practiceMounted = signal(false);
    practiceRequest = signal<{
        deck?: number;
        commanders?: string[];
    } | null>(null);
    ready = signal(false);
    busy = signal(0);
    notice = signal('');
    error = signal(false);
    visibilityBusy = signal<Set<number>>(new Set());
    deckStats = signal<any>(null);
    collectionRevision = signal(0);
    page = signal('dashboard');
    folders = signal<any[]>([]);
    researchSeed = signal<any>(null);
    typicalSeed = signal<any[]>([]);
    catalogCards = signal<Record<string, any>>({});
    tagPatches = signal<Record<string, any>>({});
    readonly historyBack = this.navigationHistory.backEntries;
    readonly historyForward = this.navigationHistory.forwardEntries;
    deck = signal<any>(null);
    deckList = signal<any[]>([]);
    catalog = signal(0);
    dialogs = signal<Dialog[]>([]);
    menu = signal<{
        x: number;
        y: number;
        title: string;
        items: MenuItem[];
    } | null>(null);
    preview = signal<{
        card: any;
        x: number;
        y: number;
        reason?: string;
    } | null>(null);
    constructor() {
        this.router.events.subscribe(event => {
            if (!(event instanceof NavigationEnd)) return;
            const page = this.router.routerState.snapshot.root.firstChild?.data['page'];
            if (typeof page !== 'string' || !isStudioPage(page)) return;
            this.resetTransientNavigation();
            if (page === 'practice') this.practiceMounted.set(true);
            this.page.set(page);
            if (page === 'life-counter') this.expanded.set(true);
            window.scrollTo(0, 0);
        });
        this.visiblePrices.configure({
            enabled: () => this.guests() || this.auth(),
            currentCard: card => this.currentCard(card),
            request: ids => this.api('/cards/prices/visible', 'POST', { ids }, true)
        });
        effect(onCleanup => {
            const enabled = this.ready() && (this.auth() || this.guests());
            this.user();
            this.activity.clearServer();
            if (!enabled) return;
            let stopped = false, timer: ReturnType<typeof setTimeout>;
            const tick = async () => {
                try {
                    if (document.visibilityState !== 'hidden') {
                        const result = await this.api('/activity', 'GET', undefined, true);
                        if (!stopped) {
                            const previous = this.activity.server();
                            this.activity.server.set(result.tasks || []);
                            this.activity.unavailable.set(false);
                            // Refresh after a tracked batch/catalog finishes while the editor is open.
                            const activeKeys = new Set((result.tasks || []).map((t:any)=>t.key));
                            if (this.page()==='editor' && this.deck()?.analysis?.power_provisional &&
                                previous.some(t=>['spellbook-batch','spellbook-catalog'].includes(t.key)&&!activeKeys.has(t.key)))
                                await this.run(()=>this.refreshDeck());
                        }
                    }
                } catch { if (!stopped) this.activity.unavailable.set(true); }
                finally { if (!stopped) timer=setTimeout(tick, 4000); }
            };
            timer=setTimeout(tick, 0);
            onCleanup(()=>{ stopped=true;clearTimeout(timer); });
        });
        effect(onCleanup => {
            const d = this.deck();
            if (this.page() !== 'editor' || d?.analysis?.bracket_auto?.state !== 'pending')
                return;
            let stopped = false, timer: any, errors = 0;
            const tick = async () => { try {
                const r = await this.api('/decks/' + d.id + '/analysis/status', 'GET', undefined, true);
                if (stopped)
                    return;
                if (r.fingerprint !== d.analysis.scores.fingerprint) {
                    this.run(() => this.refreshDeck());
                    return;
                }
                if (r.state === 'pending') {
                    timer = setTimeout(tick, 2000);
                    return;
                }
                if (r.analysis)
                    this.deck.update(current => current === d && current.analysis?.scores?.fingerprint === r.fingerprint ? { ...current, analysis: r.analysis } : current);
            }
            catch {
                if (!stopped) {
                    if (++errors < 3)
                        timer = setTimeout(tick, 5000);
                    else
                        this.deck.update(current => current === d ? { ...current, analysis: { ...current.analysis, bracket_auto: { state: 'failed', error: 'Connessione non disponibile. Riapri il mazzo per aggiornare.' } } } : current);
                }
            } };
            timer = setTimeout(tick, 2000);
            onCleanup(() => { stopped = true; clearTimeout(timer); });
        });
        effect(onCleanup => { if (this.page() !== 'my-decks' || !this.deckList().some(d => d.assessment?.bracket_auto?.state === 'pending'))
            return; let stopped = false, timer: any; const tick = async () => { try {
            await this.loadDecks(true);
        }
        catch {
            if (!stopped)
                timer = setTimeout(tick, 7000);
        } }; timer = setTimeout(tick, 6000); onCleanup(() => { stopped = true; clearTimeout(timer); }); });
    }
    private noticeTimer: any;
    async api(path: string, method = 'GET', data?: any, background = false): Promise<any> {
        const finish = this.activity.start(path, method, background);
        if (!background)
            this.busy.update(n => n + 1);
        try {
            return await this.transport.request(path, method, data);
        }
        catch (error) {
            if (error instanceof ApiError && error.status === 401 && path !== '/login' && path !== '/register') {
                this.auth.set(false);
                this.owner.set(false);
                this.administrator.set(false);
                this.practiceMounted.set(false);
                this.practiceRequest.set(null);
                this.dialogs.set([]);
                this.menu.set(null);
                this.deck.set(null);
                this.deckList.set([]);
                this.navigationHistory.clear();
                if (!this.guests() || ['my-decks', 'admin-decks', 'editor'].includes(this.page()))
                    this.navigate('login', false);
            }
            throw error;
        }
        finally {
            finish();
            if (!background)
                this.busy.update(n => Math.max(0, n - 1));
        }
    }
    async run(fn: () => any) { try {
        return await fn();
    }
    catch (e: any) {
        this.toast(e?.message || String(e), true);
        return undefined;
    } }
    toast(message: string, error = false) { this.notice.set(message); this.error.set(error); clearTimeout(this.noticeTimer); this.noticeTimer = setTimeout(() => this.notice.set(''), 6000); }
    private session(s: any) { this.deckStats.set(null); if (s.version)
        this.version.set(s.version); this.profile.set(s.profile || "standard"); this.guests.set(s.guests !== false); this.registration.set(s.registration !== false); this.auth.set(s.authenticated); this.user.set(s.username || ''); this.owner.set(!!s.owner); this.administrator.set(!!s.administrator); }
    private initPromise?: Promise<void>;
    init(): Promise<void> {
        if (!this.initPromise) {
            this.initPromise = (async () => {
                try {
                    this.session(await this.api('/session'));
                    if (this.auth() || this.guests()) await this.run(() => this.loadDecks());
                } catch (error: any) {
                    this.guests.set(false);
                    this.registration.set(false);
                    this.toast(error?.message || 'Connessione non disponibile', true);
                } finally {
                    this.ready.set(true);
                }
            })();
        }
        return this.initPromise;
    }
    async login(username: string, password: string, register = false, remember = false) {
        const requested = this.router.parseUrl(this.router.url).queryParamMap.get('returnUrl');
        this.session(await this.api(register ? '/register' : '/login', 'POST', { username, password, remember }));
        this.resetAccountState();
        await this.router.navigateByUrl(validReturnUrl(requested) ? requested : PAGE_PATHS.dashboard, { replaceUrl: true });
        await this.loadDecks();
    }
    async logout() {
        await this.run(async () => {
            this.session(await this.api('/logout', 'POST'));
            this.resetAccountState();
            await this.navigate(this.guests() ? 'dashboard' : 'login', false);
            if (this.guests()) await this.loadDecks();
            else this.deckList.set([]);
        });
    }
    private resetAccountState() {
        this.practiceMounted.set(false);
        this.practiceRequest.set(null);
        this.deck.set(null);
        this.catalogCards.set({});
        this.tagPatches.set({});
        this.navigationHistory.clear();
        this.researchSeed.set(null);
        this.typicalSeed.set([]);
    }
    private detailSequence: any[] = [];
    setDetailSequence(rows: any[], e: any) { this.detailSequence = detailRows(rows); }
    sequenceFor(e: any) { return this.detailSequence.some(x => detailKey(x) === detailKey(e)) ? this.detailSequence : [e]; }
    private resetTransientNavigation() {
        this.detailSequence = [];
        this.expanded.set(false);
        this.menu.set(null);
        this.preview.set(null);
        this.dialogs.set([]);
    }
    navigate(page: string, record = true): Promise<boolean> {
        if (!isStudioPage(page)) page = 'dashboard';
        const destination = isStudioPage(page) ? page : 'dashboard';
        this.resetTransientNavigation();
        return this.router.navigateByUrl(pageUrl(destination, this.deck()?.id), { replaceUrl: !record });
    }
    requestPractice(request: { deck?: number; commanders?: string[] }) {
        this.practiceRequest.set(request);
        return this.navigate('practice');
    }
    back() { this.navigationHistory.back(); }
    forward() { this.navigationHistory.forward(); }
    openResearch(c: any) { if (!c?.id || c.unresolved)
        return; this.researchSeed.set(c); this.navigate("research"); }
    openTypical(cards: any[]) { if (!cards.length || !cards.every(canCommand))
        return; this.typicalSeed.set(cards); this.navigate("typical"); }
    cardLinks(e: any): MenuItem[] { const c = e.card || e; return [...(c?.id && !c.unresolved && !c.is_token ? [{ label: "Ricerca carta", run: () => this.openResearch(c) }, { label: "Aggiorna dati carta", run: () => this.refreshCards([e]) }] : []), ...(e.partners?.length && e.partners.every(canCommand) ? [{ label: "Mazzo tipico (Partner)", run: () => this.openTypical(e.partners) }] : canCommand(c) ? [{ label: "Mazzo tipico", run: () => this.openTypical([c]) }] : [])]; }
    readonly pricePatches = this.visiblePrices.pricePatches;
    currentCard(c: any) { if (!c?.id || c._partner_pair || c.is_token)
        return c; const n = this.catalogCards()[c.id]; const raw = c._deck_art && n ? { ...c, ...n, ...Object.fromEntries(["printing_id", "images", "face_names", "art_crop", "set", "set_name", "collector", "artist", "released_at", "lang", "url", "rulings_uri", "flavor_text", "_deck_art"].filter(k => k in c).map(k => [k, c[k]])) } : n && (!c.printing_id || c.printing_id === n.printing_id) ? n : c; const tags = this.tagPatches()[c.id]; const base = tags ? { ...raw, ...tags } : raw; const p = this.pricePatches()[c.id]; return p && (Number(p.market_checked_at || 0) >= Number(base.market_checked_at || 0) || base.price_scope !== 'oracle_min_positive') ? { ...base, ...p } : base; }
    watchPrice(el: Element, cards: () => any[]) { return this.visiblePrices.watchPrice(el, cards); }
    schedulePrices() { this.visiblePrices.schedulePrices(); }
    pricedRows(rows: any[]) { return rows.map(e => ({ ...e, card: this.currentCard(e.card) })); }
    sortPriceRows(rows: any[], layout: any) { if (layout?.sort !== 'Prezzo')
        return rows; return [...rows].sort((a, b) => { const pa = this.currentCard(a.card)?.price_eur, pb = this.currentCard(b.card)?.price_eur, ka = pa != null && Number(pa) > 0, kb = pb != null && Number(pb) > 0; if (ka !== kb)
        return ka ? -1 : 1; if (!ka)
        return String(a.card?.name).localeCompare(String(b.card?.name)); return (layout.direction === 'Decrescente' ? -1 : 1) * (Number(pa) - Number(pb)) || String(a.card?.name).localeCompare(String(b.card?.name)); }); }
    mergeCatalog(cards: any[]) { this.tagPatches.update(old => { const next = { ...old }; for (const c of cards)
        if (Array.isArray(c.role_tags))
            delete next[c.id]; return next; }); this.catalogCards.update(old => ({ ...old, ...Object.fromEntries(cards.map(c => [c.id, c])) })); this.pricePatches.update(old => { const next = { ...old }; for (const c of cards)
        if (Number(c.market_checked_at || 0) >= Number(next[c.id]?.market_checked_at || 0))
            delete next[c.id]; return next; }); }
    async refreshCards(rows: any[]) { const cards = rows.flatMap(e => e.partners?.length ? e.partners : [e.card || e]).filter(c => c?.id && !c.unresolved && !c.is_token); const ids = [...new Set(cards.map(c => c.id))]; if (!ids.length)
        return; let n = 0, partial = false; try {
        for (let i = 0; i < ids.length; i += 200) {
            const r = await this.api("/cards/refresh", "POST", { ids: ids.slice(i, i + 200) });
            this.mergeCatalog(r.cards);
            for (const c of cards) {
                const fresh = r.cards.find((x: any) => x.id === c.id && (!c.printing_id || x.printing_id === c.printing_id));
                if (fresh)
                    Object.assign(c, fresh);
            }
            n += r.cards.length;
            partial ||= !!r.error;
        }
        this.toast(n + " / " + ids.length + " carte aggiornate" + (partial ? " · parziale" : ""), partial);
    }
    catch (e: any) {
        this.toast(e.message, true);
    } }
    async getView(section: string, fallback: string) { return (await this.api('/preferences' + params({ section }))).view || fallback; }
    saveView(section: string, view: string) { this.run(() => this.api('/preferences', 'PUT', { section, view })); }
    async loadDecks(background = false, page = this.page()) { const d = await this.api('/decks' + (page === 'my-decks' ? '?personal_stats=true' : ''), 'GET', undefined, background); if (background && page !== this.page())
        return; this.deckList.set(d.decks); this.folders.set(d.folders || []); this.catalog.set(d.catalog); this.deckStats.set(d.statistics || null); }
    async ensureDeck(id: number) { if (this.deck()?.id !== id) this.deck.set(await this.api('/decks/' + id)); }
    async openDeck(id: number) { this.deck.set(await this.api('/decks/' + id)); await this.navigate('editor'); }
    async refreshDeck() { const current=this.deck(); if (current) { const result=await this.api('/decks/' + current.id); if(this.deck()?.id===current.id)this.deck.set(result); } }
    powerLabel(a: any) {
        if (a?.bracket_auto?.state === 'pending') return 'Provvisorio · analisi in corso';
        if (a?.bracket_auto?.state === 'failed') return 'Provvisorio · analisi fallita';
        return 'Provvisorio · da verificare';
    }
    powerHelp(a: any) {
        if (a?.bracket_auto?.state === 'pending') return 'Analisi automatica in coda o in corso: attendi il risultato.';
        const reason = a?.power_status || 'Combo non ancora analizzate';
        if (reason === 'Aggiorna catalogo Spellbook') return reason + ': usa Aggiorna catalogo Spellbook in I Miei Mazzi (amministratore).';
        if (a?.bracket_auto?.state === 'failed') return (a.bracket_auto.error || reason) + ' Usa Ricalcola analisi combo per riprovare.';
        return reason + '. Nessuna analisi automatica in corso; usa Ricalcola analisi combo.';
    }
    open(title: string, template: TemplateRef<any>, data?: any) { this.preview.set(null); this.menu.set(null); this.dialogs.update(d => [...d, { title, kind: 'template', template, data }]); }
    form(title: string, fields: Field[], data: any, submit: (v: any) => any, submitLabel = 'Salva') { this.menu.set(null); this.dialogs.update(d => [...d, { title, kind: 'form', fields, data: { ...data }, submit, submitLabel }]); }
    switchDetail(d: Dialog, e: any) { d.data = e; d.title = e.card.name; }
    detail(e: any, rows?: any[]) { if (!e.card || e.card.unresolved) {
        this.toast('Dati carta non disponibili', true);
        return;
    } this.menu.set(null); this.preview.set(null); this.dialogs.update(d => [...d, { title: e.card.name, kind: 'detail', data: e, sequence: rows ? detailRows(rows) : this.sequenceFor(e) }]); }
    close() { this.dialogs.update(d => d.slice(0, -1)); this.menu.set(null); }
    context(ev: any, title: string, items: MenuItem[]) { this.preview.set(null); this.menu.set({ x: ev.clientX || 20, y: ev.clientY || 20, title, items }); }
    async choose(item: MenuItem) { if (item.disabled)
        return; const m = this.menu(); if (item.children?.length && m) {
        this.menu.set({ ...m, title: item.label, items: [{ label: "‹ Indietro", run: () => this.menu.set(m) }, ...item.children] });
        return;
    } this.menu.set(null); if (item.run)
        await this.run(item.run); }
    canCollect(c: any) { return this.auth() && !!c?.id && !c.unresolved && !c.is_token && !c._partner_pair; }
    addToCollection(e: any) { const c = e?.card || e; if (!this.canCollect(c))
        return; this.form('Aggiungi alla collezione · ' + c.name, [{ key: 'quantity', label: 'Quantità', type: 'number', min: 1, max: 1000000 }], { quantity: 1 }, async (v) => { const quantity = Number(v.quantity); if (!Number.isInteger(quantity) || quantity < 1 || quantity > 1000000)
        throw Error('Quantità non valida.'); const r = await this.api('/collection', 'POST', { card_id: c.id, quantity }); if (e.card)
        e.owned = e.editor_entry ? !!r.owned : r.owned; if (this.deck()?.entries?.some((x: any) => x.card.id === c.id))
        this.deck.update(d => ({ ...d, entries: d.entries.map((x: any) => x.card.id === c.id ? { ...x, owned: !!r.owned } : x) })); this.collectionRevision.update(n => n + 1); this.close(); this.toast(c.name + ' · ' + quantity + ' copie aggiunte alla collezione'); }, 'Aggiungi'); }
    accountForm() { this.form('Utente · ' + this.user(), [{ key: 'current_password', label: 'Password attuale', type: 'password', autocomplete: 'current-password' }, { key: 'new_password', label: 'Nuova password (almeno 12 caratteri)', type: 'password', autocomplete: 'new-password' }, { key: 'confirm_password', label: 'Conferma nuova password', type: 'password', autocomplete: 'new-password' }], { current_password: '', new_password: '', confirm_password: '' }, async (v) => { if (v.new_password.length < 12 || v.new_password.length > 256)
        throw Error('Usa da 12 a 256 caratteri.'); if (v.new_password !== v.confirm_password)
        throw Error('Le nuove password non coincidono.'); await this.api('/account/password', 'PUT', { current_password: v.current_password, new_password: v.new_password }); this.close(); this.toast('Password aggiornata. Le altre sessioni sono state disconnesse.'); }, 'Cambia password'); }
    declareBracket(d: any) { if (!d.personal || d.format !== 'Commander')
        return; const b = d.analysis?.brackets || d.assessment?.brackets; const choices = ['Non dichiarato', '1 · Exhibition', '2 · Battlecruiser', '3 · Clash', '4 · High-Power', '5 · Unlimited']; this.form('Bracket dichiarato · ' + d.name, [{ key: 'bracket', label: 'Scelta del proprietario', type: 'select', values: choices }], { bracket: choices[b?.declared ?? 0] }, async (v) => { const n = choices.indexOf(v.bracket); if (n < 0)
        throw Error('Bracket non valido.'); const updated = await this.api('/decks/' + d.id + '/bracket', 'PUT', { value: n || null }); if (this.deck()?.id === d.id)
        this.deck.set(updated); this.close(); await this.loadDecks(); this.toast(n ? 'Bracket dichiarato salvato' : 'Dichiarazione rimossa'); }); }
    async deckForm(existing?: any) { const fields: Field[] = [{ key: 'name', label: 'Nome' }, { key: 'format', label: 'Formato', type: 'select', values: FORMATS }]; if (this.auth() && (!existing || existing.can_publish))
        fields.push({ key: 'public', label: 'Mostra anche in Ricerca mazzo (pubblico)', type: 'checkbox' }); this.form(existing ? 'Rinomina / formato' : 'Nuovo mazzo', fields, { name: existing?.name || '', format: existing?.format || 'Commander', public: !!existing?.public }, async (v) => { const data = { ...v }; if (!this.auth() || (existing && !existing.can_publish))
        delete data.public; const d = await this.api('/decks' + (existing ? '/' + existing.id : ''), existing ? 'PUT' : 'POST', data); this.close(); await this.openDeck(d.id); await this.loadDecks(); }); }
    async visibility(d: any) { if (!d.can_publish || this.visibilityBusy().has(d.id))
        return; const id = d.id; this.visibilityBusy.update(s => new Set(s).add(id)); try {
        await this.run(async () => { const updated = await this.api('/decks/' + id + '/visibility', 'PUT', { public: !d.public }); if (this.deck()?.id === id)
            this.deck.set(updated); await this.loadDecks(); this.toast(updated.public ? 'Mazzo pubblico' : 'Mazzo privato'); });
    }
    finally {
        this.visibilityBusy.update(s => { const n = new Set(s); n.delete(id); return n; });
    } }
    async duplicate(d: any) { const r = await this.api('/decks/' + d.id + '/duplicate', 'POST'); await this.openDeck(r.id); await this.loadDecks(); }
    deleteDeck(d: any) { this.form('Elimina ' + d.name, [], {}, async () => { await this.api('/decks/' + d.id, 'DELETE'); if (this.deck()?.id === d.id)
        this.deck.set(null); this.navigate(this.page() === 'my-decks' ? 'my-decks' : this.page() === 'deck-search' ? 'deck-search' : d.personal ? 'my-decks' : 'deck-search'); await this.loadDecks(); }, 'Elimina definitivamente'); }
    async updateCatalog() { const r = await this.api('/catalog/update', 'POST'); this.toast(r.message); const poll = async () => { try {
        const d = await this.api('/catalog/status','GET',undefined,true);
        this.catalog.set(d.count);
        this.toast(d.message, !!d.error);
        if (d.running && this.auth())
            setTimeout(poll, 2000);
    }
    catch (e: any) {
        this.toast(e.message, true);
    } }; if (r.running)
        setTimeout(poll, 2000); }
}
