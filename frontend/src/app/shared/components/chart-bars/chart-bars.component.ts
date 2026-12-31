import { CommonModule } from '@angular/common';
import { Component, Input } from '@angular/core';
@Component({ selector: 'studio-chart-bars', standalone: true, imports: [CommonModule], templateUrl: './chart-bars.component.html' })
export class ChartBars {
    @Input()
    rows: {
        label: string;
        value: number;
        color?: string;
    }[] = [];
    @Input()
    vertical = false;
    @Input()
    scaleMax = 0;
    @Input()
    label = '';
    get max() { return Math.max(1, this.scaleMax, ...this.rows.map(r => r.value)); }
}
