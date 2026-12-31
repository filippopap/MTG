import { CommonModule } from '@angular/common';
import { Component, Input, inject } from '@angular/core';
import { Studio } from '@core/services/studio.service';
@Component({ selector: 'studio-tag-dots', standalone: true, imports: [CommonModule], templateUrl: './tag-dots.component.html' })
export class TagDots {
    @Input()
    card: any;
    ui = inject(Studio);
    get tags(): string[] { return this.ui.currentCard(this.card)?.role_tags || []; }
}
