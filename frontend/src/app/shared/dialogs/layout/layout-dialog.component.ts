import { CommonModule } from '@angular/common';
import { Component, EventEmitter, Input, OnInit, Output, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { COLUMNS, LAYOUTS } from '@core/config/studio.constants';
import { Studio } from '@core/services/studio.service';
@Component({ selector: 'studio-layout', standalone: true, imports: [CommonModule, FormsModule], templateUrl: './layout-dialog.component.html' })
export class LayoutDialog implements OnInit {
    @Input()
    layout: any;
    @Input()
    columns: string[] = [];
    @Input()
    typical = false;
    @Output()
    saved = new EventEmitter<void>();
    ui = inject(Studio);
    layouts = LAYOUTS;
    keys = Object.keys(LAYOUTS);
    labels: any = { view: 'Vista', group: 'Suddivisione', sort: 'Ordinamento', direction: 'Direzione' };
    prefs: any = {};
    visible: Record<string, boolean> = {};
    get allColumns() { return this.typical ? ['Zona', ...COLUMNS] : COLUMNS.map(c => c === 'Possedute' ? 'In collezione' : c); }
    columnViews(c:string):string {
        if(c==='Nome'||c==='In collezione')return '';
        const detailed='Elenco dettagliato, Griglia dettagliata';
        if(['#0','Q.tà','Possedute','Cardmarket €'].includes(c))return 'solo per ['+detailed+', Elenco compatto]';
        return 'solo per ['+detailed+']';
    }
    ngOnInit() { this.prefs = { ...this.layout }; for (const c of this.allColumns)
        this.visible[c] = c === 'Nome' || this.columns.includes(c); }
    save() { this.ui.run(async () => { await this.ui.api(this.typical ? '/typical/layout' : '/layout', 'PUT', { ...this.prefs, columns: this.allColumns.filter(c => this.visible[c]) }); this.ui.close(); this.saved.emit(); }); }
}
