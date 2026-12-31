import { Component, inject } from '@angular/core';
import { Studio } from '@core/services/studio.service';

@Component({
  selector: 'studio-toast-host',
  standalone: true,
  imports: [],
  templateUrl: './toast.component.html',
  styles: [':host { display: contents; }']
})
export class StudioToast {
  readonly ui = inject(Studio);

}
