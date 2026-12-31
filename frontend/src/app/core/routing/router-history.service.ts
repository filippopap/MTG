import { Location } from '@angular/common';
import { Injectable, computed, inject, signal } from '@angular/core';
import { NavigationCancel, NavigationEnd, NavigationError, NavigationStart, Router } from '@angular/router';

interface HistoryEntry { id: number; url: string }
interface PendingNavigation { id: number; restoredId?: number; replace: boolean }

/** App toolbar uses the same browser history as Angular Router, not a second stack. */
@Injectable({ providedIn: 'root' })
export class RouterHistory {
  private readonly router = inject(Router);
  private readonly location = inject(Location);
  private readonly entries = signal<HistoryEntry[]>([]);
  private readonly cursor = signal(-1);
  private pending?: PendingNavigation;
  readonly backEntries = computed(() => this.entries().slice(0, Math.max(0, this.cursor())));
  readonly forwardEntries = computed(() => this.entries().slice(this.cursor() + 1));

  constructor() {
    this.router.events.subscribe(event => {
      if (event instanceof NavigationStart) {
        this.pending = {
          id: event.id,
          restoredId: event.navigationTrigger === 'popstate' ? event.restoredState?.navigationId : undefined,
          replace: !!this.router.getCurrentNavigation()?.extras.replaceUrl
        };
      } else if (event instanceof NavigationEnd) {
        this.record(event);
      } else if ((event instanceof NavigationCancel || event instanceof NavigationError) && this.pending?.id === event.id) {
        this.pending = undefined;
      }
    });
  }

  private record(event: NavigationEnd) {
    const pending = this.pending;
    this.pending = undefined;
    const state = this.location.getState() as { navigationId?: number };
    const entry = { id: state?.navigationId ?? event.id, url: event.urlAfterRedirects };
    const entries = [...this.entries()];
    let cursor = this.cursor();
    if (pending?.restoredId !== undefined) {
      cursor = entries.findIndex(item => item.id === pending.restoredId);
      // A history entry predating this app instance is not safe for our toolbar.
      if (cursor === -1) { this.entries.set([entry]); this.cursor.set(0); return; }
      entries[cursor] = entry;
    } else if (cursor >= 0 && (pending?.replace || entries[cursor].url === entry.url)) {
      entries[cursor] = entry;
    } else {
      entries.splice(cursor + 1, entries.length, entry);
      cursor = entries.length - 1;
    }
    this.entries.set(entries);
    this.cursor.set(cursor);
  }

  clear() { this.entries.set([]); this.cursor.set(-1); }
  back() { if (this.backEntries().length) this.location.back(); }
  forward() { if (this.forwardEntries().length) this.location.forward(); }
}
