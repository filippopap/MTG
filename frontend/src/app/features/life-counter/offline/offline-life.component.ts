import { Component, signal } from '@angular/core';
import { LIFE_CONTEXT } from '@core/services/life-context';
import { VERSION } from '@core/config/version';
import { LifeCounter } from '../life-counter.component';

@Component({
  selector: 'studio-offline-life',
  standalone: true,
  imports: [LifeCounter],
  templateUrl: './offline-life.component.html',
  providers: [{provide: LIFE_CONTEXT, useFactory: () => ({
    localOnly: true, offlineReady:signal('ready'), prepareOffline:async()=>{}, auth: signal(false), expanded: signal(true),
    api: async () => { throw Error('Disponibile solo con il server connesso.'); },
    navigate: async () => { window.location.assign('/'); }
  })}]
})
export class OfflineLife { readonly version=VERSION; }
