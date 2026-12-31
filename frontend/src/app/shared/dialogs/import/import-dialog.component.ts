import { CommonModule } from '@angular/common';
import { Component, EventEmitter, Input, Output, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Studio } from '@core/services/studio.service';
@Component({ selector: 'studio-import', standalone: true, imports: [CommonModule, FormsModule], templateUrl: './import-dialog.component.html' })
export class ImportDialog {
    @Input()
    mode = 'deck';
    @Output()
    saved = new EventEmitter<void>();
    ui = inject(Studio);
    text = '';
    online = true;
    replace = false;
    result: any = null;
    pending = false;
    snapshot: any;
    get path() { return this.mode === 'deck' ? '/decks/' + this.ui.deck().id + '/import' : '/collection/import'; }
    async file(e: Event) { const f = (e.target as HTMLInputElement).files?.[0]; if (f)
        this.text = await f.text(); }
    verify() { this.pending = true; this.snapshot = { text: this.text, online: this.online, replace: this.replace, commit: false }; this.ui.run(async () => { try {
        this.result = await this.ui.api(this.path, 'POST', this.snapshot);
    }
    finally {
        this.pending = false;
    } }); }
    commit() { if (this.snapshot.replace && !confirm('Sostituire le carte attuali?'))
        return; this.pending = true; this.ui.run(async () => { try {
        await this.ui.api(this.path, 'POST', { ...this.snapshot, commit: true });
        if (this.mode === 'deck')
            await this.ui.refreshDeck();
        this.ui.close();
        this.saved.emit();
        this.ui.toast('Importazione completata');
    }
    finally {
        this.pending = false;
    } }); }
}
