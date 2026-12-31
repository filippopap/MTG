import { CommonModule } from '@angular/common';
import { Component, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { FORMATS } from '@core/config/studio.constants';
import { Studio } from '@core/services/studio.service';
@Component({ selector: 'studio-moxfield-import', standalone: true, imports: [CommonModule, FormsModule], templateUrl: './moxfield-dialog.component.html' })
export class MoxfieldDialog {
    ui = inject(Studio);
    formats = FORMATS;
    url = '';
    name = '';
    format = 'Commander';
    list = '';
    publicDeck = false;
    pending = false;
    message = '';
    failed = false;
    async fetch() { this.pending = true; this.message = ''; try {
        const r = await this.ui.api('/moxfield/preview', 'POST', { url: this.url });
        this.name = r.name;
        this.format = r.format;
        this.list = r.text;
        this.failed = false;
        this.message = r.cards + ' carte caricate. Verifica nome, formato e lista.';
    }
    catch (e: any) {
        this.failed = true;
        this.message = e.message;
    }
    finally {
        this.pending = false;
    } }
    async create() { this.pending = true; this.message = ''; try {
        const r = await this.ui.api('/decks/import-list', 'POST', { name: this.name, format: this.format, text: this.list, public: this.publicDeck });
        this.ui.close();
        await this.ui.openDeck(r.id);
        await this.ui.loadDecks();
        this.ui.toast('Mazzo importato');
    }
    catch (e: any) {
        this.failed = true;
        this.message = e.message;
    }
    finally {
        this.pending = false;
    } }
}
