import { CommonModule } from '@angular/common';
import { Component, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Studio } from '@core/services/studio.service';
import { CardArt } from '@shared/components/card-art/card-art.component';
@Component({selector:'studio-deck-cuts',standalone:true,imports:[CommonModule,FormsModule,CardArt],templateUrl:'./deck-cuts.component.html'})
export class DeckCuts implements OnInit {
    ui = inject(Studio);
    result: any;
    pending = false;
    quantities = new Map<string,number>();
    ngOnInit() { this.calculate(); }
    get chosen() { return [...this.quantities.values()].reduce((a,b)=>a+b,0); }
    setQuantity(r: any, value: any) { this.quantities.set(r.card.id, Math.min(r.quantity, Math.max(0, Math.trunc(Number(value)||0)))); }
    calculate() {
        this.pending=true;
        const id=this.ui.deck().id;
        this.ui.run(async()=>{
            try {
                this.result=await this.ui.api('/decks/'+id+'/cuts');
                this.quantities=new Map(this.result.suggestions.map((r:any)=>[r.card.id,r.quantity]));
            } finally { this.pending=false; }
        });
    }
    apply() {
        if(this.pending||!this.chosen||this.chosen>this.result.excess||!confirm('Spostare '+this.chosen+' carte nel Maybeboard?')) return;
        const id=this.ui.deck().id;
        const items=this.result.suggestions.filter((r:any)=>this.quantities.get(r.card.id)).map((r:any)=>({card_id:r.card.id,source:'Mazzo',quantity:this.quantities.get(r.card.id)}));
        this.pending=true;
        this.ui.run(async()=>{
            try {
                const deck=await this.ui.api('/decks/'+id+'/move-batch','POST',{target:'Maybeboard',items,revision:this.result.revision});
                if(this.ui.deck()?.id===id)this.ui.deck.set(deck);
                this.ui.close();this.ui.toast('Carte spostate nel Maybeboard');await this.ui.loadDecks();
            } finally {this.pending=false;}
        });
    }
}
