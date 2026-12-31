import { Component, Input } from '@angular/core';
@Component({ selector: 'studio-ownership', standalone: true, templateUrl: './ownership.component.html' })
export class Ownership {
    @Input()
    owned: any;
}
