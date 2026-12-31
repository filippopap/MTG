import { Component, inject } from '@angular/core';
import { Studio } from '@core/services/studio.service';
import { CardArt } from '@shared/components/card-art/card-art.component';
import { Mana } from '@shared/components/mana/mana.component';
@Component({
  selector: 'studio-hover-preview',
  standalone: true,
  imports: [CardArt, Mana],
  templateUrl: './hover-preview.component.html',
  styles: [':host { display: contents; }']
})
export class HoverPreview {
  readonly ui = inject(Studio);
  previewX(x: number) { return x + 260 < innerWidth ? x + 20 : Math.max(4, x - 245); }
  previewY(y: number, reason = false) { return Math.max(4, Math.min(y, innerHeight - (reason ? 530 : 370))); }
}
