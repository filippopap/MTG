import { Component, inject, signal, WritableSignal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { VERSION } from '@core/config/version';
import { LIFE_CONTEXT, LifeContext } from '@core/services/life-context';
import { NativeStudio, serverOrigin } from '@core/services/native-studio';
import { LifeCounter } from '@features/life-counter/life-counter.component';

const SERVER_KEY = 'mtg-android-server-v1';
function savedServer() {
  try { return localStorage.getItem(SERVER_KEY) || ''; } catch { return ''; }
}

@Component({
  selector: 'studio-android-home',
  standalone: true,
  imports: [FormsModule, LifeCounter],
  templateUrl: './android-home.component.html',
  styleUrl: './android-home.component.css',
  providers: [{provide: LIFE_CONTEXT, useFactory: () => {
    const localLife = signal(false);
    return {
      localOnly:true, localLife, nativeAndroid:true, offlineReady:signal('ready'), auth:signal(false),
      expanded:signal(true), prepareOffline:async()=>{},
      api:async()=>{throw Error('Disponibile solo con il server connesso.');},
      navigate:async()=>{localLife.set(false);}
    };
  }}]
})
export class AndroidHome {
  readonly version = VERSION;
  readonly context = injectAndroidContext();
  server = savedServer();
  message = '';
  busy = false;

  life() { this.context.expanded.set(true); this.context.localLife.set(true); }
  async connect() {
    if (this.busy) return;
    this.message = '';
    this.busy = true;
    try {
      const url = serverOrigin(this.server);
      await NativeStudio.openServer({url});
      this.server = url;
      try { localStorage.setItem(SERVER_KEY,url); } catch { /* Still usable this session. */ }
    } catch (error) {
      this.message = error instanceof Error ? error.message : 'Impossibile aprire il server.';
    } finally { this.busy = false; }
  }
}

function injectAndroidContext() {
  return inject(LIFE_CONTEXT) as LifeContext & {localLife:WritableSignal<boolean>};
}
