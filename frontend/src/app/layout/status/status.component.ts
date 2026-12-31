import { Component, inject } from '@angular/core';
import { Studio } from '@core/services/studio.service';

@Component({
  selector: 'studio-status',
  standalone: true,
  imports: [],
  templateUrl: './status.component.html',
  styles: [':host { display: contents; }']
})
export class StudioStatus {
  readonly ui = inject(Studio);

}
