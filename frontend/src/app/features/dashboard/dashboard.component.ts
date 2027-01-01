import { CommonModule } from '@angular/common';
import { Component, inject } from '@angular/core';
import { AndroidDownloadRequest } from '@core/services/android-download-request.service';
import { Studio } from '@core/services/studio.service';
@Component({ selector: 'studio-dashboard', standalone: true, imports: [CommonModule], templateUrl: './dashboard.component.html' })
export class Dashboard {
    ui = inject(Studio);
    readonly androidDownload = inject(AndroidDownloadRequest);
    get tiles() {
        return [
            { page: 'deck-search', title: 'Ricerca mazzo', icon: '⌕', description: 'Esplora i mazzi pubblici e Community' },
            { page: 'my-decks', title: 'I Miei Mazzi', icon: '▤', description: this.ui.auth() ? 'Gestisci i tuoi mazzi pubblici e privati' : 'Accedi per gestire i tuoi mazzi' },
            { page: 'editor', title: 'Editor mazzo', icon: '✎', description: this.ui.deck()?.name || 'Scegli un mazzo da aprire' },
            { page: 'collection', title: 'Collezione', icon: '▦', description: 'Consulta e gestisci le tue carte' },
            { page: 'research', title: 'Ricerca carte', icon: '◎', description: 'Cerca carte e consulta i dettagli' },
            { page: 'typical', title: 'Mazzi tipici', icon: '◈', description: 'Esplora mazzi e commander' },
            { page: 'practice', title: 'Tavolo di prova', icon: '♟', description: 'Prova i tuoi mazzi' },
            { page: 'life-counter', title: 'Life counter', icon: '♥', description: 'Conta i punti vita da 2 a 6 giocatori' },
            ...(this.ui.administrator() ? [{ page: 'admin-decks', title: 'Gestione mazzi (admin)', icon: '⚙', description: 'Modera tutti i mazzi del server' }] : [])
        ];
    }
    open(page: string) { this.ui.navigate(page === 'editor' && !this.ui.deck() ? (this.ui.auth() ? 'my-decks' : 'deck-search') : page); }
}
