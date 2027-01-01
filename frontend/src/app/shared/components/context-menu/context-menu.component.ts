import { Component, inject } from '@angular/core';
import { Studio } from '@core/services/studio.service';

@Component({
  selector: 'studio-context-menu',
  standalone: true,
  imports: [],
  templateUrl: './context-menu.component.html',
  styles: [':host { display: contents; }']
})
export class ContextMenu {
  readonly ui = inject(Studio);
  menuX(x: number) { return Math.max(8, Math.min(x, innerWidth - 310)); }
  menuY(y: number, n: number) { return Math.max(8, Math.min(y, innerHeight - Math.min(innerHeight * .8, 118 + n * 44) - 8)); }
}
