import { Component, inject, TemplateRef } from '@angular/core';
import { PwaService } from '@core/services/pwa.service';
import { Studio } from '@core/services/studio.service';
import { CommonModule } from '@angular/common';
@Component({
  selector: 'studio-header-shell',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './header.component.html',
  styles: [':host { display: contents; }']
})
export class StudioHeader {
  readonly ui = inject(Studio);
  readonly pwa = inject(PwaService);
  async installApp(template: TemplateRef<any>) {
    if (!await this.pwa.install()) this.ui.open('Installa applicazione', template);
  }
  showServer(template: TemplateRef<any>) {
    this.ui.run(async () => this.ui.open('Stato server', template, await this.ui.api('/server/status')));
  }
}
