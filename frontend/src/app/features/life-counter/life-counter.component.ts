import { Component, HostListener, OnDestroy, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { LIFE_CONTEXT } from '@core/services/life-context';
import { LIFE_COLORS, LifeCounterService } from '@core/services/life-counter.service';
import { LifeDeviceService } from '@core/services/life-device.service';
import { params } from '@shared/utils/http-utils';

type SeatAction = 'minus'|'plus'|'value';
type Panel = 'options'|'life'|'damage'|null;

@Component({
  selector:'studio-life-counter',
  standalone:true,
  imports:[FormsModule],
  providers:[LifeDeviceService],
  templateUrl:'./life-counter.component.html',
  styleUrl:'./life-counter.component.css'
})
export class LifeCounter implements OnDestroy {
  readonly ui=inject(LIFE_CONTEXT);
  readonly savingArt=signal(false);
  artMessage='';
  private artGeneration=0;
  readonly game=inject(LifeCounterService);
  readonly device=inject(LifeDeviceService);
  readonly wakeLabels={active:'Attivo',off:'Disattivato',waiting:'In attesa',unavailable:'Non supportato',denied:'Non consentito dal dispositivo'};
  private withFeedback(action:()=>void, ms=15) {const before=this.game.players();action();if(this.game.players()!==before)this.device.feedback(ms);}
  count=this.game.count();
  startingLife=this.game.startingLife();
  readonly counts=[2,3,4,5,6];
  readonly starts=[20,30,40];
  readonly colors=LIFE_COLORS;
  panel:Panel=null;
  selected=0;
  lifeValue=40;
  damageAmount=1;
  deckOptions:any[]=[];
  decksLoading=false;
  decksError='';
  manualCommander1='';
  manualCommander2='';
  cardQuery='';
  cards:any[]=[];
  cardsLoading=false;
  cardsError='';
  private searchGeneration=0;
  diceSides=20;
  dice:(number|null)[]=[];
  rolling=false;
  rollingSeats:number[]=[];
  winners:number[]=[];
  private rollTimer?:ReturnType<typeof setTimeout>;
  private alive=true;
  private backdropPressed=false;
  private modalTouch?:{x:number;y:number;target:HTMLElement};
  private gesture?:{id:number;seat:number;action:SeatAction;x:number;y:number;at:number};
  get changed() {return this.count!==this.game.count()||this.startingLife!==this.game.startingLife();}
  name(i:number) {return this.game.players()[i]?.name||'Giocatore '+(i+1);}
  openPanel(panel:Panel,index=0) {
    if(this.rolling)return;
    this.selected=index;this.panel=panel;this.gesture=undefined;this.backdropPressed=false;
    this.lifeValue=this.game.players()[index]?.life??40;this.damageAmount=1;
    this.cardQuery='';this.cards=[];this.cardsError='';this.cardsLoading=false;this.searchGeneration++;
    if(panel==='options'){
      this.count=this.game.count();this.startingLife=this.game.startingLife();this.syncManualCommanders();
      if(!this.ui.localOnly&&this.ui.auth())void this.loadDecks();
    }
  }
  closePanel(){this.panel=null;this.searchGeneration++;this.backdropPressed=false;}
  backdropDown(ev:PointerEvent){this.backdropPressed=ev.target===ev.currentTarget;}
  backdropClick(ev:MouseEvent){if(this.backdropPressed&&ev.target===ev.currentTarget)this.closePanel();this.backdropPressed=false;}
  @HostListener('document:keydown.escape') escape(){if(this.panel)this.closePanel();}
  async loadDecks(){
    this.decksLoading=true;this.decksError='';
    try{const r=await this.ui.api('/decks','GET',undefined,true);if(this.alive)this.deckOptions=(r.decks||[]).filter((d:any)=>d.personal);}
    catch(e:any){if(this.alive)this.decksError=e.message||'Mazzi non disponibili';}
    finally{if(this.alive)this.decksLoading=false;}
  }
  selectPlayer(i:number){this.selected=i;this.syncManualCommanders();this.cardQuery='';this.cards=[];this.cardsError='';this.cardsLoading=false;this.searchGeneration++;}
  selectDeck(value:string){
    if(!value){this.game.setDeck(this.selected,null);this.syncManualCommanders();return;}
    const deck=this.deckOptions.find(d=>String(d.id)===value);if(deck){this.game.setDeck(this.selected,deck);this.syncManualCommanders();const art=this.game.players()[this.selected]?.commanderArt;if(art)this.chooseArt(art);}
  }
  private syncManualCommanders(){
    const names=this.game.players()[this.selected]?.commanders||[];
    this.manualCommander1=names[0]||'';this.manualCommander2=names[1]||'';
  }
  get manualCommanderError(){
    const names=[this.manualCommander1.trim(),this.manualCommander2.trim()].filter(Boolean);
    if(names.some(n=>n.toLowerCase()==='commander'))return 'Inserisci il nome effettivo della carta.';
    if(names.length===2&&names[0].toLowerCase()===names[1].toLowerCase())return 'I due comandanti devono essere distinti.';
    return '';
  }
  saveManualCommanders(){
    if(this.manualCommanderError)return;
    this.game.setManualCommanders(this.selected,[this.manualCommander1,this.manualCommander2]);this.syncManualCommanders();
  }
  async searchCards(online=false){
    const query=this.cardQuery.trim();if(!query||this.ui.localOnly)return;
    const generation=++this.searchGeneration;this.cardsLoading=true;this.cardsError='';this.cards=[];
    try{const r=await this.ui.api('/search'+params({q:query,online:online||!this.ui.auth()}),'GET',undefined,true);
      if(this.alive&&generation===this.searchGeneration)this.cards=(r.cards||[]).map((e:any)=>e.card).slice(0,30);
    }catch(e:any){if(generation===this.searchGeneration)this.cardsError=e.message||'Ricerca non riuscita';}
    finally{if(generation===this.searchGeneration)this.cardsLoading=false;}
  }
  cardArt(card:any):string {return card.images?.[0]||'/api/cards/'+encodeURIComponent(card.id)+'/image';}
  selectCard(card:any){this.chooseArt(this.cardArt(card));this.cards=[];}
  // Store only the image explicitly chosen for the local match, never cache API responses.
  chooseArt(url:string) {
    if(this.game.players()[this.selected]?.background!==url)this.game.setBackground(this.selected,url);
    const seat=this.selected, generation=++this.artGeneration;
    this.savingArt.set(true);this.artMessage='';
    void this.downloadArt(url).then(data=>{
      if(this.alive&&generation===this.artGeneration&&this.game.players()[seat]?.background===url)
        this.game.replaceArt(seat,url,data);
    }).catch(()=>{if(this.alive&&generation===this.artGeneration)this.artMessage='Immagine non scaricabile: offline verrà mostrato il colore. Puoi scegliere una foto locale.';})
      .finally(()=>{if(this.alive&&generation===this.artGeneration)this.savingArt.set(false);});
  }
  async localArt(event:Event) {
    const input=event.target as HTMLInputElement,file=input.files?.[0];input.value='';
    if(!file)return;
    const seat=this.selected,generation=++this.artGeneration;
    this.savingArt.set(true);this.artMessage='';
    try {
      if(!['image/jpeg','image/png','image/webp','image/gif'].includes(file.type)||file.size>20_000_000)throw Error('Formato o dimensione non supportati.');
      const data=await this.compressArt(file);
      if(this.alive&&generation===this.artGeneration)this.game.setBackground(seat,data);
    }catch{if(this.alive&&generation===this.artGeneration)this.artMessage='Immagine non valida (JPEG, PNG, WebP o GIF fino a 20 MB).';}
    finally{if(this.alive&&generation===this.artGeneration)this.savingArt.set(false);}
  }
  private async downloadArt(url:string) {
    if(url.startsWith('data:'))return url;
    // CSP allows Scryfall in img-src, not connect-src. Use the actual image
    // loader with anonymous CORS (same-origin cookies still work), then copy
    // pixels only if the remote source allows a readable canvas.
    const image=new Image();image.crossOrigin='anonymous';
    await new Promise<void>((resolve,reject)=>{
      const timer=setTimeout(()=>{image.removeAttribute('src');reject(Error('Timeout immagine'));},10000);
      image.onload=()=>{clearTimeout(timer);resolve();};
      image.onerror=()=>{clearTimeout(timer);reject(Error('Immagine non disponibile'));};
      image.src=url;
    });
    return this.compressArt(image);
  }
  private async compressArt(source:Blob|HTMLImageElement):Promise<string> {
    const bitmap=await createImageBitmap(source);
    try {
      const canvas=document.createElement('canvas'),scale=Math.min(1,720/Math.max(bitmap.width,bitmap.height));
      canvas.width=Math.max(1,Math.round(bitmap.width*scale));canvas.height=Math.max(1,Math.round(bitmap.height*scale));
      const ctx=canvas.getContext('2d');if(!ctx)throw Error('Canvas non disponibile');
      ctx.fillStyle='#111a24';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);
      for(const quality of [.72,.58,.44,.3]){const data=canvas.toDataURL('image/jpeg',quality);if(data.length<=180000)return data;}
      throw Error('Immagine troppo grande');
    }finally{bitmap.close();}
  }
  pointerDown(ev:PointerEvent,index:number,action:SeatAction){
    if(ev.button!==0||!ev.isPrimary||this.panel||this.rolling||this.dice.some(v=>v!=null))return;
    this.gesture={id:ev.pointerId,seat:index,action,x:ev.clientX,y:ev.clientY,at:performance.now()};
    (ev.currentTarget as HTMLElement).setPointerCapture(ev.pointerId);
  }
  pointerUp(ev:PointerEvent){
    const g=this.gesture;if(!g||g.id!==ev.pointerId)return;this.gesture=undefined;
    const distance=Math.hypot(ev.clientX-g.x,ev.clientY-g.y);
    if(distance>=40){this.openPanel('damage',g.seat);return;}
    if(distance>15)return;
    if(g.action==='value'){this.openPanel('life',g.seat);return;}
    this.withFeedback(()=>this.game.changeLife(g.seat,(g.action==='minus'?-1:1)*(performance.now()-g.at>=500?10:1)),performance.now()-g.at>=500?35:15);
  }
  pointerCancel(){this.gesture=undefined;}
  keyboardAction(ev:MouseEvent,index:number,action:SeatAction){
    if(ev.detail!==0||this.rolling||this.panel||this.dice.some(v=>v!=null))return;
    if(action==='value')this.openPanel('life',index);else this.withFeedback(()=>this.game.changeLife(index,action==='minus'?-1:1));
  }
  modalTouchCancel(){this.modalTouch=undefined;}
  modalTouchStart(ev:TouchEvent){
    const t=ev.touches[0];if(!t||ev.touches.length!==1)return;
    const target=(ev.target as HTMLElement).closest<HTMLElement>('button,input');
    this.modalTouch=target?{x:t.clientX,y:t.clientY,target}:undefined;
  }
  modalTouchEnd(ev:TouchEvent){
    const start=this.modalTouch,t=ev.changedTouches[0];this.modalTouch=undefined;
    if(!start||!t||Math.hypot(t.clientX-start.x,t.clientY-start.y)>12)return;
    // Chromium can suppress the first synthesized click following a swipe.
    // Dispatch a single activation on touch end instead; keep native input behavior.
    if(start.target instanceof HTMLButtonElement&&!start.target.disabled){ev.preventDefault();start.target.click();}
    else if(start.target instanceof HTMLInputElement&&start.target.type==='number')start.target.focus();
  }
  applyLife(){if(Number.isSafeInteger(this.lifeValue)&&Math.abs(this.lifeValue)<=9999){this.withFeedback(()=>this.game.setLife(this.selected,this.lifeValue));this.closePanel();}}
  damage(key:string,sign:number){if(Number.isSafeInteger(this.damageAmount)&&this.damageAmount>0&&this.damageAmount<=9999)this.withFeedback(()=>this.game.changeCommanderDamage(this.selected,key,sign*this.damageAmount),30);}
  attributeDamage(key:string){this.withFeedback(()=>this.game.attributeCommanderDamage(this.selected,key,this.damageAmount),30);}
  newGame() {
    if(this.game.players().some(p=>p.life!==this.game.startingLife()||Object.keys(p.damage).length)&&!confirm('Iniziare una nuova partita? Punti vita e danni Commander saranno riportati ai valori iniziali.'))return;
    this.withFeedback(()=>this.game.newGame(this.count,this.startingLife),35);this.dice=[];this.winners=[];this.closePanel();
  }
  undo() {this.withFeedback(()=>this.game.undo());this.count=this.game.count();this.startingLife=this.game.startingLife();this.selected=Math.min(this.selected,this.game.count()-1);this.syncManualCommanders();}
  roll(tiesOnly=false){
    if(this.rolling)return;
    this.device.feedback(25);
    const indices=tiesOnly&&this.winners.length>1?this.winners:[...this.game.players().keys()];
    this.dice=this.game.players().map(()=>null);
    this.rollingSeats=indices;this.closePanel();this.rolling=true;this.winners=[];
    this.rollTimer=setTimeout(()=>{
      if(!this.alive)return;
      this.dice=this.dice.map((v,i)=>indices.includes(i)?1+Math.floor(Math.random()*this.diceSides):v);
      // A tie-break is exclusively between the previous winners.
      const max=Math.max(...indices.map(i=>this.dice[i]||0));this.winners=indices.filter(i=>this.dice[i]===max);
      this.rolling=false;this.rollingSeats=[];
    },950);
  }
  ngOnDestroy(){this.alive=false;clearTimeout(this.rollTimer);this.ui.expanded.set(false);}
}
