import { Component, HostListener, OnInit, inject } from '@angular/core';
import { RouterOutlet } from '@angular/router';
import { PwaService } from '@core/services/pwa.service';
import { Studio } from '@core/services/studio.service';
import { Practice } from '@features/practice/practice.component';
import { StudioHeader } from '@layout/header/header.component';
import { StudioNavigation } from '@layout/navigation/navigation.component';
import { StudioStatus } from '@layout/status/status.component';
import { DialogHost } from '@shared/dialogs/dialog-host/dialog-host.component';
import { ContextMenu } from '@shared/components/context-menu/context-menu.component';
import { HoverPreview } from '@shared/components/hover-preview/hover-preview.component';
import { StudioToast } from '@shared/components/toast/toast.component';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet, Practice, StudioHeader, StudioNavigation, StudioStatus, DialogHost, ContextMenu, HoverPreview, StudioToast],
  templateUrl: './app.component.html'
})
export class App implements OnInit {
  readonly ui = inject(Studio);
  readonly pwa = inject(PwaService);
  ngOnInit() { this.ui.init(); }
  @HostListener('document:keydown', ['$event'])
  key(event: KeyboardEvent) {
    if (event.key !== 'Escape') return;
    if (this.ui.menu()) this.ui.menu.set(null);
    else if (this.ui.dialogs().length) this.ui.close();
    this.ui.preview.set(null);
  }
}
