import { Component, inject } from '@angular/core';
import { Studio } from '@core/services/studio.service';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Details } from '@shared/components/card-details/card-details.component';
@Component({
  selector: 'studio-dialog-host',
  standalone: true,
  imports: [CommonModule, FormsModule, Details],
  templateUrl: './dialog-host.component.html',
  styles: [':host { display: contents; }']
})
export class DialogHost {
  readonly ui = inject(Studio);
  formPending = false;
  submit(d: any) {
    if (this.formPending) return;
    this.formPending = true;
    this.ui.run(async () => {
      try { await d.submit(d.data); }
      finally { this.formPending = false; }
    });
  }
}
