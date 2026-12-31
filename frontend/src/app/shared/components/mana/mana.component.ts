import { CommonModule } from '@angular/common';
import { Component, Input } from '@angular/core';
@Component({ selector: 'studio-mana', standalone: true, imports: [CommonModule], templateUrl: './mana.component.html' })
export class Mana {
    @Input()
    value = '';
    @Input()
    identity = false;
    get symbols() { return this.identity ? ([...('WUBRG')].filter(v => this.value?.includes(v)).join('') || 'C').split('') : [...(this.value || '').matchAll(/\{([^}]+)\}|\/\//g)].map(m => m[1] ?? '/'); }
}
