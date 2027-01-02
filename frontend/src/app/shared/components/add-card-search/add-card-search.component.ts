import { Component, EventEmitter, Input, OnDestroy, Output, TemplateRef, ViewChild, inject } from '@angular/core';
import { params } from '@shared/utils/http-utils';
import { ZONES } from '@core/config/studio.constants';
import { FormsModule } from '@angular/forms';
import { Studio } from '@core/services/studio.service';
import { AdvancedCardSearch } from '@shared/components/advanced-card-search/advanced-card-search.component';
import { SearchDialog } from '@shared/dialogs/search/search-dialog.component';
import { CardSearchRequest } from '@shared/utils/card-search-query';

@Component({selector:'studio-add-card-search',standalone:true,imports:[FormsModule,AdvancedCardSearch,SearchDialog],templateUrl:'./add-card-search.component.html'})
export class AddCardSearch implements OnDestroy {
    @Input() mode: 'deck'|'collection' = 'deck';
    @Input() zone = 'Mazzo';
    @Input() disabled = false;
    @Output() saved = new EventEmitter<void>();
    @ViewChild('searchTpl') searchTpl!: TemplateRef<unknown>;
    @ViewChild('advancedTpl') advancedTpl!: TemplateRef<unknown>;
    readonly ui = inject(Studio);
    query = '';
    suggestions:any[]=[];
    suggesting=false;
    suggestionNote='';
    adding=false;
    private seq=0;
    private timer?: ReturnType<typeof setTimeout>;
    dismiss(){clearTimeout(this.timer);this.seq++;this.suggestions=[];this.suggesting=false;this.suggestionNote='';}
    ngOnDestroy(){this.dismiss();}
    updateQuery(q:string){
        this.query=q;this.dismiss();
        if(this.mode!=='deck'||this.disabled||q.trim().length<2)return;
        const seq=this.seq, deck=this.ui.deck()?.id, zone=this.zone;
        if(!deck)return;
        this.suggesting=true;
        this.timer=setTimeout(async()=>{
            try{
                const r=await this.ui.api('/search'+params({q,deck_id:deck,zone,online:false,advanced:/[:<>=()"]/.test(q),include_existing:true,suggest:true}),'GET',undefined,true);
                if(seq===this.seq&&deck===this.ui.deck()?.id&&zone===this.zone){this.suggestions=r.cards;this.suggestionNote=r.cards.length?'':'Nessun risultato rapido · usa Cerca per la ricerca online.';}
            }catch{if(seq===this.seq)this.suggestionNote='Ricerca rapida non disponibile · usa Cerca.';}
            finally{if(seq===this.seq)this.suggesting=false;}
        },350);
    }
    presence(e:any){return (this.ui.deck()?.entries||[]).filter(x=>x.card.id===e.card.id).map(x=>((ZONES as Record<string,string>)[x.zone]||x.zone)+' ×'+x.quantity).join(' · ');}
    addQuick(e:any){
        if(this.adding||this.disabled)return;
        this.adding=true;
        this.ui.run(async()=>{
            try{
                const d=this.ui.deck(),old=d.entries.find(x=>x.zone==='Mazzo'&&x.card.id===e.card.id)?.quantity||0;
                this.ui.deck.set(await this.ui.api('/decks/'+d.id+'/entries','PUT',{card_id:e.card.id,zone:'Mazzo',quantity:old+1}));
                this.saved.emit();this.ui.toast('Carta aggiunta al Main');
            }finally{this.adding=false;}
        });
    }
    open(request:CardSearchRequest, fromAdvanced = false) {
        if(this.disabled)return;
        this.dismiss();
        if(fromAdvanced)this.ui.close();
        this.ui.open(this.mode==='collection'?'Aggiungi alla collezione':'Aggiungi carta',this.searchTpl,request);
    }
    search(){if(this.query.trim())this.open({query:this.query,order:'name',direction:'asc'});}
}
