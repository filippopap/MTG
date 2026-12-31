import { CommonModule } from '@angular/common';
import { Component, Input } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { distribution } from '@shared/utils/probability';
@Component({ selector: 'studio-draw-calculator', standalone: true, imports: [CommonModule, FormsModule], templateUrl: './draw-calculator.component.html' })
export class DrawCalculator {
    @Input()
    deck: any;
    size = 99;
    targets = 36;
    hand = 7;
    turns = 0;
    perTurn = 1;
    extra = 0;
    wanted = 1;
    event = 'atLeast';
    get main() { return (this.deck?.entries || []).filter((e: any) => e.zone === 'Mazzo').reduce((n: number, e: any) => n + e.quantity, 0); }
    get lands() { return (this.deck?.entries || []).filter((e: any) => e.zone === 'Mazzo' && String(e.card.type).split(' // ')[0].split(' — ')[0].includes('Land')).reduce((n: number, e: any) => n + e.quantity, 0); }
    ngOnInit() { this.size = this.main || 99; this.targets = Math.min(this.size, this.lands); }
    get drawn() { return this.hand + this.turns * this.perTurn + this.extra; }
    get valid() { return [this.size, this.targets, this.hand, this.turns, this.perTurn, this.extra, this.wanted].every(n => Number.isSafeInteger(n) && n >= 0) && this.size >= 1 && this.size <= 10000 && this.targets <= this.size && this.drawn <= this.size; }
    get probability() { return this.valid ? distribution(this.size, this.targets, this.drawn).filter(r => this.event === 'exact' ? r.k === this.wanted : this.event === 'atMost' ? r.k <= this.wanted : r.k >= this.wanted).reduce((a, b) => a + b.p, 0) : 0; }
}
