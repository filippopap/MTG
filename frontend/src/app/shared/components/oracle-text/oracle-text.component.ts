import { CommonModule } from '@angular/common';
import { Component, Input } from '@angular/core';
import { Mana } from '@shared/components/mana/mana.component';
@Component({ selector: 'studio-oracle', standalone: true, imports: [CommonModule, Mana], templateUrl: './oracle-text.component.html' })
export class OracleText {
    @Input()
    value = '';
    isSymbol(p: string) { return p.startsWith('{') && p.endsWith('}'); }
    get parts() { return (this.value || '').split(/(\{[^}]+\})/g); }
}
