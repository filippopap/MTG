import { InjectionToken, Signal, WritableSignal, inject } from '@angular/core';
import { PwaService } from '@core/services/pwa.service';
import { Studio } from '@core/services/studio.service';

/** Same LifeCounter view in authenticated studio and the local-only bootstrap. */
export interface LifeContext {
  readonly localOnly: boolean;
  readonly nativeAndroid?: boolean;
  readonly auth: Signal<boolean>;
  readonly offlineReady: Signal<'pending'|'ready'|'unavailable'>;
  prepareOffline(): Promise<void>;
  readonly expanded: WritableSignal<boolean>;
  api(path: string, method?: string, data?: any, background?: boolean): Promise<any>;
  navigate(page: string): Promise<unknown>;
}
export const LIFE_CONTEXT = new InjectionToken<LifeContext>('Life counter context', {
  providedIn: 'root',
  factory: () => {
    const studio = inject(Studio), pwa = inject(PwaService);
    return {localOnly: false, auth: studio.auth, expanded: studio.expanded, offlineReady: pwa.lifeOffline, prepareOffline: pwa.prepareLife.bind(pwa),
      api: studio.api.bind(studio), navigate: studio.navigate.bind(studio)};
  }
});
