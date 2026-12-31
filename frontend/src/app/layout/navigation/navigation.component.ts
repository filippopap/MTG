import { Component, inject } from '@angular/core';
import { Studio } from '@core/services/studio.service';

@Component({
  selector: 'studio-navigation',
  standalone: true,
  imports: [],
  templateUrl: './navigation.component.html',
  styles: [':host { display: contents; }']
})
export class StudioNavigation {
  readonly ui = inject(Studio);

}
