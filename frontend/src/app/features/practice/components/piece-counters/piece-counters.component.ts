import { CommonModule } from '@angular/common';
import { Component, EventEmitter, Input, Output } from '@angular/core';

export interface CounterChange {
  name: string;
  number: -1 | 1;
}

@Component({
  selector: 'studio-piece-counters',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './piece-counters.component.html',
  styles: [':host { display: contents; }']
})
export class PieceCounters {
  @Input() counters: Record<string, number> = {};
  @Output() counterChange = new EventEmitter<CounterChange>();
}
