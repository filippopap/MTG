import { Component, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Studio } from '@core/services/studio.service';
import { ZONES } from '@core/config/studio.constants';
@Component({selector:'studio-bulk-edit',standalone:true,imports:[FormsModule],templateUrl:'./bulk-edit.component.html'})
export class BulkEdit implements OnInit {
    ui = inject(Studio);
    text = '';
    revision = '';
    id = 0;
    pending = false;
    online = true;
    ngOnInit() {
        const d = this.ui.deck();
        this.id = d.id; this.revision = d.revision;
        this.text = (d.zones || Object.keys(ZONES)).map((z: string) => [
            '[' + (Object.hasOwn(ZONES,z) ? (ZONES as Record<string,string>)[z] : z) + ']',
            ...d.entries.filter(e => e.zone === z).map(e => e.quantity + ' ' + e.card.name)
        ].join('\n')).join('\n\n');
    }
    save() {
        if(this.pending || !confirm('Sostituire tutte le carte del mazzo con questa lista? Potrai annullare la modifica con Undo.')) return;
        this.pending = true;
        this.ui.run(async () => {
            try {
                const d = await this.ui.api('/decks/' + this.id + '/bulk','PUT',{text:this.text, revision:this.revision, online:this.online});
                if(this.ui.deck()?.id === this.id) this.ui.deck.set(d);
                this.ui.close(); this.ui.toast('Bulk edit salvato'); await this.ui.loadDecks();
            } finally { this.pending = false; }
        });
    }
}
