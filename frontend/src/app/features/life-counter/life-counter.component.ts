import { Component, OnDestroy, inject } from '@angular/core';
import { Studio } from '@core/services/studio.service';
import { LifeCounterService } from '@core/services/life-counter.service';

@Component({
  selector:'studio-life-counter',
  standalone:true,
  imports:[],
  templateUrl:'./life-counter.component.html',
  styleUrl:'./life-counter.component.css'
})
export class LifeCounter implements OnDestroy {
  readonly ui=inject(Studio);
  readonly game=inject(LifeCounterService);
  count=this.game.count();
  startingLife=this.game.startingLife();
  readonly counts=[2,3,4,5,6];
  readonly starts=[20,30,40];
  settings=false;
  get changed() {return this.count!==this.game.count()||this.startingLife!==this.game.startingLife();}
  newGame() {
    if(this.game.players().some(p=>p.life!==this.game.startingLife())&&!confirm('Iniziare una nuova partita? I punti vita verranno azzerati al valore iniziale.'))return;
    this.game.newGame(this.count,this.startingLife);this.settings=false;
  }
  undo() {this.game.undo();this.count=this.game.count();this.startingLife=this.game.startingLife();}
  ngOnDestroy(){this.ui.expanded.set(false);}
}
