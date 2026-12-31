import { CommonModule } from '@angular/common';
import { Component, Input, OnChanges, OnDestroy, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Studio } from '@core/services/studio.service';
@Component({ selector: 'studio-art-gallery', standalone: true, imports: [CommonModule, FormsModule], templateUrl: './art-gallery.component.html' })
export class ArtGallery implements OnChanges, OnDestroy {
    @Input()
    entry: any;
    @Input()
    editable = false;
    ui = inject(Studio);
    groups: any[] = [];
    choices: Record<string, string> = {};
    prints = new Map<string, any>();
    loading = false;
    saving = false;
    query = '';
    error = '';
    private serial = 0;
    private cid = '';
    private alive = true;
    get canEdit() { return !!(this.editable && this.entry?.art_editable && this.entry.deck_id && this.ui.deck()?.id === this.entry.deck_id && this.ui.deck()?.editable); }
    get currentId() { const e = this.entry, d = this.ui.deck(); return (this.editable && e?.deck_id === d?.id ? d?.entries.find((x: any) => x.card.id === e.card.id && x.zone === e.zone)?.card?.printing_id : null) || e?.card?.printing_id; }
    isCurrent(g: any) { return g.editions.some((p: any) => p.printing_id === this.currentId); }
    chosenId(g: any) { return this.choices[g.key] || (this.isCurrent(g) ? this.currentId : g.representative.printing_id); }
    displayed(g: any) { return this.canEdit ? (this.prints.get(this.chosenId(g)) || g.representative) : g.representative; }
    get filteredGroups() { const q = this.query.trim().toLowerCase(); return this.groups.filter(g => !q || g.editions.some((p: any) => [p.set, p.set_name, p.collector, p.artist, p.lang].join(' ').toLowerCase().includes(q))); }
    get filteredPrintCount() { return this.filteredGroups.reduce((n, g) => n + g.count, 0); }
    ngOnChanges() { const id = this.entry?.card?.id || ''; if (id === this.cid)
        return; this.cid = id; this.groups = []; this.choices = {}; this.prints.clear(); this.query = ''; this.error = ''; this.load(); }
    ngOnDestroy() { this.alive = false; this.serial++; }
    async load(force = false) { const cid = this.cid; if (!cid)
        return; const seq = ++this.serial; this.loading = true; this.error = ''; try {
        const r = await this.ui.api('/cards/' + encodeURIComponent(cid) + '/printings' + (force ? '?force=true' : ''), 'GET', undefined, true);
        if (seq === this.serial) {
            this.groups = r.groups || [];
            this.choices = {};
            this.prints = new Map((r.printings || []).map((p: any) => [p.printing_id, p]));
            this.error = r.error ? (r.stale ? 'Cache precedente · ' : '') + r.error : '';
        }
    }
    catch (e: any) {
        if (seq === this.serial)
            this.error = e.message;
    }
    finally {
        if (seq === this.serial)
            this.loading = false;
    } }
    async choose(printing_id: string | null) { const e = this.entry; if (!this.canEdit || this.saving)
        return; this.saving = true; try {
        const d = await this.ui.api('/decks/' + e.deck_id + '/art/' + encodeURIComponent(e.card.id), 'PUT', { printing_id });
        if (this.ui.deck()?.id === d.id)
            this.ui.deck.set(d);
        this.ui.toast('Illustrazione salvata nel mazzo');
        if (this.alive)
            this.ui.close();
    }
    catch (err: any) {
        this.ui.toast(err.message, true);
    }
    finally {
        this.saving = false;
    } }
}
