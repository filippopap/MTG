import { Injectable } from '@angular/core';
import { Subject } from 'rxjs';

/** Open the shared header download dialog from other sections. */
@Injectable({ providedIn: 'root' })
export class AndroidDownloadRequest {
  private readonly events = new Subject<void>();
  readonly opened = this.events.asObservable();
  open() { this.events.next(); }
}
