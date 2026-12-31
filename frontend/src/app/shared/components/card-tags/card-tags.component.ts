import { CommonModule } from '@angular/common';
import { Component, Input, OnChanges, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Studio } from '@core/services/studio.service';
@Component({ selector: 'studio-card-tags', standalone: true, imports: [CommonModule, FormsModule], templateUrl: './card-tags.component.html' })
export class CardTags implements OnChanges {
    @Input()
    card: any;
    ui = inject(Studio);
    tags: string[] = [];
    auto: string[] = [];
    available: string[] = [];
    history: any[] = [];
    draft = '';
    busy = false;
    showHistory = false;
    seq = 0;
    parse(s: string) { try {
        return JSON.parse(s).join(', ') || '—';
    }
    catch {
        return '—';
    } }
    async ngOnChanges() { const seq = ++this.seq; this.tags = this.card?.role_tags || []; this.auto = this.card?.auto_tags || []; this.history = []; this.draft = ''; this.showHistory = false; this.busy = false; try {
        const r = await this.ui.api('/cards/' + encodeURIComponent(this.card.id) + '/tags', 'GET', undefined, true);
        if (seq === this.seq)
            this.use(r);
    }
    catch { } }
    use(r: any) { this.tags = r.card.role_tags || []; this.auto = r.card.auto_tags || []; this.available = r.available || []; this.history = r.history || []; const { role_tags, auto_tags, tag_added, tag_removed } = r.card; this.ui.tagPatches.update(old => ({ ...old, [r.card.id]: { role_tags, auto_tags, tag_added, tag_removed } })); }
    add() { const t = this.draft.trim(); if (t && !this.tags.some(x => x.toLowerCase() === t.toLowerCase()))
        this.save([...this.tags, t]); this.draft = ''; }
    remove(t: string) { this.save(this.tags.filter(x => x !== t)); }
    async save(tags: string[]) { if (this.busy)
        return; this.busy = true; const seq = this.seq, id = this.card.id; try {
        const r = await this.ui.api('/cards/' + encodeURIComponent(id) + '/tags', 'PUT', { tags });
        if (seq === this.seq) {
            this.use(r);
            if (this.ui.deck()?.entries?.some((e: any) => e.card.id === id))
                await this.ui.refreshDeck();
            this.ui.toast('Etichette aggiornate');
        }
    }
    catch (e: any) {
        this.ui.toast(e.message, true);
    }
    finally {
        if (seq === this.seq)
            this.busy = false;
    } }
}
