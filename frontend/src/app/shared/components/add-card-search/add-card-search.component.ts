import { Component, EventEmitter, Input, Output, TemplateRef, ViewChild, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Studio } from '@core/services/studio.service';
import { AdvancedCardSearch } from '@shared/components/advanced-card-search/advanced-card-search.component';
import { SearchDialog } from '@shared/dialogs/search/search-dialog.component';
import { CardSearchRequest } from '@shared/utils/card-search-query';

@Component({selector:'studio-add-card-search',standalone:true,imports:[FormsModule,AdvancedCardSearch,SearchDialog],templateUrl:'./add-card-search.component.html'})
export class AddCardSearch {
    @Input() mode: 'deck'|'collection' = 'deck';
    @Input() zone = 'Mazzo';
    @Input() disabled = false;
    @Output() saved = new EventEmitter<void>();
    @ViewChild('searchTpl') searchTpl!: TemplateRef<unknown>;
    @ViewChild('advancedTpl') advancedTpl!: TemplateRef<unknown>;
    readonly ui = inject(Studio);
    query = '';
    open(request:CardSearchRequest, fromAdvanced = false) {
        if(this.disabled)return;
        if(fromAdvanced)this.ui.close();
        this.ui.open(this.mode==='collection'?'Aggiungi alla collezione':'Aggiungi carta',this.searchTpl,request);
    }
    search(){if(this.query.trim())this.open({query:this.query,order:'name',direction:'asc'});}
}
