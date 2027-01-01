import { Component, EventEmitter, Input, Output, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Studio } from '@core/services/studio.service';
import { Mana } from '@shared/components/mana/mana.component';
import { CardSearchRequest, cardSearchRequest, newCardSearch } from '@shared/utils/card-search-query';
let nextSearchId=0;
@Component({selector:'studio-advanced-card-search',standalone:true,imports:[FormsModule,Mana],templateUrl:'./advanced-card-search.component.html'})
export class AdvancedCardSearch implements OnInit {
  readonly setListId='card-search-sets-'+(++nextSearchId);
  sets:{code:string;name:string}[]=[];
  private ui=inject(Studio);
  @Input() query = '';
  @Input() order = 'name';
  @Input() direction = 'asc';
  @Output() apply = new EventEmitter<CardSearchRequest>();
  fields = newCardSearch();
  readonly colors = ['W','U','B','R','G','C'];
  readonly numbers = [{label:'Valore di mana',value:'mv',op:'mvOp'},{label:'Forza',value:'power',op:'powerOp'},
    {label:'Costituzione',value:'toughness',op:'toughnessOp'},{label:'Fedeltà',value:'loyalty',op:'loyaltyOp'}] as const;
  readonly operators = [{key:'=',label:'Uguale'},{key:'>=',label:'Almeno'},{key:'<=',label:'Al massimo'},{key:'>',label:'Maggiore'},{key:'<',label:'Minore'},{key:'!=',label:'Diverso'}];
  ngOnInit(){this.fields=newCardSearch(this.query,this.order,this.direction);this.ui.api('/search/sets','GET',undefined,true).then(r=>this.sets=r.sets||[]).catch(()=>{});}
  toggle(field:'colors'|'identity',color:string){
    const value=this.fields[field];
    this.fields[field]=value.includes(color)?value.replace(color,''):color==='C'?'C':[...value.replace('C',''),color].join('');
  }
  reset(){this.fields=newCardSearch();}
  submit(){this.apply.emit(cardSearchRequest(this.fields));}
}
